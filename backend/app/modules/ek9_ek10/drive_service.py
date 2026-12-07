"""Descarga y sincronización de Excel desde Google Drive / Google Sheets para EK9 - EK10.

Soporta dos modos de forma transparente:
1. OAuth 2.0 local (`google_oauth_client.json` + `google_token.json`) para archivos privados y auto-sync de escritura.
2. Descarga HTTPS directa sin OAuth para enlaces compartidos de Google Sheets / Drive.
"""
import io
import os
from pathlib import Path
import re
import threading
import unicodedata
from typing import Any

import httpx
import openpyxl

try:
    from google.auth.transport.requests import Request
    from google.oauth2 import service_account
    from google.oauth2.credentials import Credentials
    from google_auth_oauthlib.flow import InstalledAppFlow
    from googleapiclient.discovery import build
    from googleapiclient.errors import HttpError
    from googleapiclient.http import MediaIoBaseDownload, MediaIoBaseUpload

    GOOGLE_OAUTH_DEPS = True
except ImportError:
    Request = None
    service_account = None
    Credentials = None
    InstalledAppFlow = None
    build = None
    HttpError = None
    MediaIoBaseDownload = None
    MediaIoBaseUpload = None
    GOOGLE_OAUTH_DEPS = False

SCOPES = [
    "https://www.googleapis.com/auth/drive",
    "https://www.googleapis.com/auth/spreadsheets",
]

_BACKEND_DIR = Path(__file__).resolve().parents[3]
_CLIENT_FILE = _BACKEND_DIR / "google_oauth_client.json"
_TOKEN_FILE = _BACKEND_DIR / "google_token.json"
_SERVICE_ACCOUNT_FILE = _BACKEND_DIR / "firebase_credentials.json"

GOOGLE_SHEET_MIME = "application/vnd.google-apps.spreadsheet"
XLSX_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"

CAMPOS_SYNC_ORDEN = (
    "REQUISICION_EK10",
    "COMPLEMENTO",
    "ORDEN_COMPRA_EK10",
    "ESTADO",
    "VERIFICADO_ARYVE",
    "ORIGEN_REQUISICION",
)

_drive_lock = threading.Lock()


def _norm_header(val: Any) -> str:
    if val is None:
        return ""
    txt = str(val).strip().upper()
    txt = "".join(c for c in unicodedata.normalize("NFD", txt) if unicodedata.category(c) != "Mn")
    return re.sub(r"[^A-Z0-9]+", "_", txt).strip("_")


def extraer_file_id(url_o_id: str) -> tuple[str, bool]:
    """Devuelve (file_id, es_google_sheet) a partir de una URL o ID de Google Drive/Sheets."""
    raw = (url_o_id or "").strip()
    if not raw:
        raise ValueError("Ingresa un enlace o ID válido de Google Drive o Google Sheets.")

    es_sheet = "/spreadsheets/" in raw.lower()
    patrones = (
        r"/spreadsheets/d/([a-zA-Z0-9_-]+)",
        r"/file/d/([a-zA-Z0-9_-]+)",
        r"[?&]id=([a-zA-Z0-9_-]+)",
        r"^([a-zA-Z0-9_-]{20,})$",
    )
    for pat in patrones:
        m = re.search(pat, raw)
        if m:
            return m.group(1), es_sheet

    raise ValueError("No se pudo extraer el ID del archivo desde ese enlace.")


def _cargar_creds_existentes() -> Any:
    if not GOOGLE_OAUTH_DEPS or not _TOKEN_FILE.exists():
        return None
    try:
        creds = Credentials.from_authorized_user_file(str(_TOKEN_FILE), SCOPES)
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
            _TOKEN_FILE.write_text(creds.to_json(), encoding="utf-8")
        return creds
    except Exception:
        return None


def _get_service_account_email() -> str:
    if not _SERVICE_ACCOUNT_FILE.exists():
        return ""
    try:
        import json

        data = json.loads(_SERVICE_ACCOUNT_FILE.read_text(encoding="utf-8"))
        return str(data.get("client_email") or "").strip()
    except Exception:
        return ""


def _cargar_creds_service_account() -> Any:
    if not GOOGLE_OAUTH_DEPS or service_account is None or not _SERVICE_ACCOUNT_FILE.exists():
        return None
    try:
        return service_account.Credentials.from_service_account_file(
            str(_SERVICE_ACCOUNT_FILE),
            scopes=SCOPES,
        )
    except Exception:
        return None


def obtener_estado_oauth() -> dict[str, Any]:
    client_ok = _CLIENT_FILE.exists() and GOOGLE_OAUTH_DEPS
    creds = _cargar_creds_existentes() if client_ok else None
    oauth_ok = bool(creds and creds.valid)
    sa_email = _get_service_account_email() if GOOGLE_OAUTH_DEPS else ""
    return {
        "client_configurado": client_ok,
        "oauth_autenticado": oauth_ok,
        "autenticado": bool(oauth_ok or sa_email),
        "service_account_email": sa_email,
    }


def conectar_oauth(forzar: bool = False) -> dict[str, Any]:
    if not GOOGLE_OAUTH_DEPS:
        raise RuntimeError("Faltan dependencias google-auth / google-api-python-client.")
    if not _CLIENT_FILE.exists():
        raise FileNotFoundError("No existe 'google_oauth_client.json' en backend/.")

    if not forzar:
        creds = _cargar_creds_existentes()
        if creds and creds.valid:
            return {"ok": True, "autenticado": True}

    flow = InstalledAppFlow.from_client_secrets_file(str(_CLIENT_FILE), SCOPES)
    creds = flow.run_local_server(port=0)
    _TOKEN_FILE.write_text(creds.to_json(), encoding="utf-8")
    return {"ok": True, "autenticado": True}


def _obtener_creds_opcionales() -> Any:
    if GOOGLE_OAUTH_DEPS and _CLIENT_FILE.exists():
        creds = _cargar_creds_existentes()
        if creds and creds.valid:
            return creds
    return _cargar_creds_service_account()


def _descargar_directo_publico(file_id: str, es_sheet: bool) -> dict[str, Any]:
    """Descarga un Google Sheet o archivo .xlsx compartido por enlace sin requerir OAuth."""
    candidatas: list[tuple[str, str]] = []
    if es_sheet:
        candidatas.append(
            (f"https://docs.google.com/spreadsheets/d/{file_id}/export?format=xlsx", f"sheet_{file_id[:8]}.xlsx")
        )
    else:
        candidatas.append((f"https://drive.google.com/uc?export=download&id={file_id}", f"drive_{file_id[:8]}.xlsx"))
        candidatas.append(
            (f"https://docs.google.com/spreadsheets/d/{file_id}/export?format=xlsx", f"sheet_{file_id[:8]}.xlsx")
        )

    headers = {"User-Agent": "Mozilla/5.0 EK10-Sync/1.0"}
    with httpx.Client(timeout=30.0, follow_redirects=True) as client:
        for url, default_name in candidatas:
            try:
                res = client.get(url, headers=headers)
            except httpx.HTTPError:
                continue
            if res.status_code != 200:
                continue
            contenido = res.content
            # Archivos .xlsx son ZIP (comienzan con 'PK')
            if len(contenido) < 100 or not contenido[:2] == b"PK":
                continue

            cd = res.headers.get("content-disposition") or ""
            m_name = re.search(r"filename\*?=(?:UTF-8'')?\"?([^\";\r\n]+)", cd, re.IGNORECASE)
            nombre = m_name.group(1).strip() if m_name else default_name
            if not nombre.lower().endswith((".xlsx", ".xlsm")):
                nombre = f"{nombre}.xlsx"
            return {
                "file_id": file_id,
                "nombre": nombre,
                "mime_type": GOOGLE_SHEET_MIME if "spreadsheets" in url else XLSX_MIME,
                "can_edit": False,
                "contenido": contenido,
                "modo": "enlace_directo",
            }

    raise RuntimeError(
        "No se pudo descargar el Excel desde ese enlace. Asegúrate de que el archivo esté compartido "
        "como 'Cualquier persona con el enlace' (o conecta Google OAuth si es privado)."
    )


def descargar_xlsx_desde_drive(url_o_id: str) -> dict[str, Any]:
    """Descarga un .xlsx desde Drive / Google Sheets usando OAuth, Service Account o enlace público."""
    file_id, es_sheet = extraer_file_id(url_o_id)
    creds = _obtener_creds_opcionales()
    sa_email = _get_service_account_email()

    if creds is not None:
        try:
            with _drive_lock:
                drive = build("drive", "v3", credentials=creds)
                meta = (
                    drive.files()
                    .get(
                        fileId=file_id,
                        fields="id,name,mimeType,capabilities(canEdit)",
                        supportsAllDrives=True,
                    )
                    .execute()
                )
                mime = meta.get("mimeType", "")
                nombre = meta.get("name", f"drive_{file_id}.xlsx")
                can_edit = bool(meta.get("capabilities", {}).get("canEdit", False))

                if mime == GOOGLE_SHEET_MIME:
                    req = drive.files().export_media(fileId=file_id, mimeType=XLSX_MIME)
                    if not nombre.lower().endswith(".xlsx"):
                        nombre = f"{nombre}.xlsx"
                else:
                    req = drive.files().get_media(fileId=file_id, supportsAllDrives=True)

                buf = io.BytesIO()
                downloader = MediaIoBaseDownload(buf, req)
                done = False
                while not done:
                    _, done = downloader.next_chunk()

            return {
                "file_id": file_id,
                "nombre": nombre,
                "mime_type": mime,
                "can_edit": can_edit,
                "contenido": buf.getvalue(),
                "modo": "drive_api",
            }
        except Exception as api_exc:
            # Si falló por falta de permiso o API no habilitada, intentar descarga pública antes de reportar
            try:
                return _descargar_directo_publico(file_id, es_sheet)
            except Exception:
                msg = str(api_exc)
                if "accessNotConfigured" in msg or "has not been used in project" in msg:
                    raise RuntimeError(
                        "Falta habilitar Google Drive API / Google Sheets API en el proyecto db-velas "
                        "en Google Cloud Console."
                    ) from api_exc
                if sa_email and ("404" in msg or "403" in msg or "notFound" in msg or "insufficient" in msg.lower()):
                    raise RuntimeError(
                        f"El archivo es privado. Compártelo como Editor con {sa_email} "
                        "para leerlo y guardar cambios automáticamente."
                    ) from api_exc
                raise RuntimeError(f"Error accediendo a Drive: {msg}") from api_exc

    return _descargar_directo_publico(file_id, es_sheet)


def _col_letter(idx_1_based: int) -> str:
    res = ""
    n = idx_1_based
    while n > 0:
        n, rem = divmod(n - 1, 26)
        res = chr(65 + rem) + res
    return res


def _detectar_hojas(nombres: list[str]) -> tuple[str | None, str | None]:
    hoja_ordenes = None
    hoja_detalle = None
    for h in nombres:
        norm = _norm_header(h)
        if hoja_ordenes is None and any(k in norm for k in ("ORDEN", "EY0", "RESUMEN", "CABECERA")):
            hoja_ordenes = h
        elif hoja_detalle is None and any(k in norm for k in ("DETALLE", "PARTIDA", "INSUMO", "MATERIAL")):
            hoja_detalle = h
    if hoja_ordenes is None and nombres:
        hoja_ordenes = nombres[0]
    if hoja_detalle is None and len(nombres) > 1:
        hoja_detalle = next((h for h in nombres if h != hoja_ordenes), None)
    return hoja_ordenes, hoja_detalle


def _to_int_num(val: Any) -> int | None:
    if val is None or val == "":
        return None
    try:
        return int(float(str(val).strip()))
    except Exception:
        return None


def _resolver_col_campo(headers: dict[str, int], campo: str) -> int | None:
    if campo in headers:
        return headers[campo]
    if campo == "VERIFICADO_ARYVE":
        for alias in ("VERIFICADO", "VERIFICADO_EN_ARYVE", "FALTANTE"):
            if alias in headers:
                return headers[alias]
    return None


def _actualizar_hoja_openpyxl(ws: Any, numero_target: int, valores_por_campo: dict[str, Any]) -> int:
    headers: dict[str, int] = {}
    for col_idx in range(1, ws.max_column + 1):
        h = _norm_header(ws.cell(row=1, column=col_idx).value)
        if h and h not in headers:
            headers[h] = col_idx

    col_num = headers.get("NUMERO") or headers.get("ORDEN")
    if not col_num:
        return 0

    filas_actualizadas = 0
    for row_idx in range(2, ws.max_row + 1):
        if _to_int_num(ws.cell(row=row_idx, column=col_num).value) == numero_target:
            for campo, val in valores_por_campo.items():
                col_idx = _resolver_col_campo(headers, campo)
                if col_idx:
                    ws.cell(row=row_idx, column=col_idx, value=val if val not in ("", None) else None)
            filas_actualizadas += 1
    return filas_actualizadas


def _sincronizar_google_sheet_nativo(
    creds: Any,
    file_id: str,
    numero_target: int,
    valores_por_campo: dict[str, Any],
) -> dict[str, Any]:
    sheets = build("sheets", "v4", credentials=creds)
    ss = sheets.spreadsheets().get(spreadsheetId=file_id).execute()
    nombres = [s["properties"]["title"] for s in ss.get("sheets", [])]
    hoja_ordenes, hoja_detalle = _detectar_hojas(nombres)

    data_updates: list[dict[str, Any]] = []
    filas_ordenes = 0
    filas_detalle = 0

    for idx_hoja, nombre_hoja in enumerate([hoja_ordenes, hoja_detalle]):
        if not nombre_hoja:
            continue
        res = sheets.spreadsheets().values().get(
            spreadsheetId=file_id,
            range=f"'{nombre_hoja}'!A1:Z",
        ).execute()
        rows = res.get("values", [])
        if not rows:
            continue

        headers = {_norm_header(h): c_idx + 1 for c_idx, h in enumerate(rows[0]) if _norm_header(h)}
        col_num = headers.get("NUMERO") or headers.get("ORDEN")
        if not col_num:
            continue

        for r_idx in range(1, len(rows)):
            row = rows[r_idx]
            raw_num = row[col_num - 1] if col_num - 1 < len(row) else None
            if _to_int_num(raw_num) == numero_target:
                for campo, val in valores_por_campo.items():
                    c_idx = _resolver_col_campo(headers, campo)
                    if c_idx:
                        data_updates.append(
                            {
                                "range": f"'{nombre_hoja}'!{_col_letter(c_idx)}{r_idx + 1}",
                                "values": [["" if val is None else val]],
                            }
                        )
                if idx_hoja == 0:
                    filas_ordenes += 1
                else:
                    filas_detalle += 1

    if data_updates:
        sheets.spreadsheets().values().batchUpdate(
            spreadsheetId=file_id,
            body={"valueInputOption": "USER_ENTERED", "data": data_updates},
        ).execute()

    return {"ok": True, "filas_ordenes": filas_ordenes, "filas_detalle": filas_detalle}


def sincronizar_orden_en_drive(file_id: str, orden: dict[str, Any]) -> dict[str, Any]:
    """Sincroniza una orden editada hacia Google Drive si hay sesión OAuth configurada."""
    creds = _obtener_creds_opcionales()
    if creds is None:
        return {"ok": False, "detail": "Cargado por enlace público (sin OAuth de escritura)."}

    numero_target = _to_int_num(orden.get("NUMERO"))
    if numero_target is None:
        return {"ok": False, "detail": "NUMERO inválido"}

    valores_por_campo = {k: orden.get(k) for k in CAMPOS_SYNC_ORDEN if k in orden}
    if not valores_por_campo:
        return {"ok": True, "filas_ordenes": 0, "filas_detalle": 0}

    with _drive_lock:
        drive = build("drive", "v3", credentials=creds)
        meta = (
            drive.files()
            .get(
                fileId=file_id,
                fields="id,name,mimeType,capabilities(canEdit)",
                supportsAllDrives=True,
            )
            .execute()
        )
        if not meta.get("capabilities", {}).get("canEdit", False):
            raise PermissionError("Tu cuenta no tiene permiso de Editor en ese archivo de Drive.")

        mime = meta.get("mimeType", "")
        if mime == GOOGLE_SHEET_MIME:
            return _sincronizar_google_sheet_nativo(creds, file_id, numero_target, valores_por_campo)

        req = drive.files().get_media(fileId=file_id, supportsAllDrives=True)
        buf_in = io.BytesIO()
        downloader = MediaIoBaseDownload(buf_in, req)
        done = False
        while not done:
            _, done = downloader.next_chunk()
        buf_in.seek(0)

        wb = openpyxl.load_workbook(buf_in)
        hoja_ordenes, hoja_detalle = _detectar_hojas(wb.sheetnames)
        filas_ordenes = _actualizar_hoja_openpyxl(wb[hoja_ordenes], numero_target, valores_por_campo) if hoja_ordenes else 0
        filas_detalle = _actualizar_hoja_openpyxl(wb[hoja_detalle], numero_target, valores_por_campo) if hoja_detalle else 0

        if filas_ordenes == 0 and filas_detalle == 0:
            return {"ok": True, "filas_ordenes": 0, "filas_detalle": 0}

        buf_out = io.BytesIO()
        wb.save(buf_out)
        buf_out.seek(0)
        media = MediaIoBaseUpload(buf_out, mimetype=XLSX_MIME, resumable=False)
        drive.files().update(fileId=file_id, media_body=media, supportsAllDrives=True).execute()

    return {"ok": True, "filas_ordenes": filas_ordenes, "filas_detalle": filas_detalle}
