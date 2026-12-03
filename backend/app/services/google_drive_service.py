import io
import os
import re
from typing import Any
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from googleapiclient.http import MediaIoBaseDownload, MediaIoBaseUpload

from app.core.config import get_settings

SCOPES = [
    "https://www.googleapis.com/auth/drive",
    "https://www.googleapis.com/auth/spreadsheets",
]

GOOGLE_SHEET_MIME = "application/vnd.google-apps.spreadsheet"
XLSX_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def extraer_file_id(url_o_id: str) -> str:
    """Extrae el fileId de una URL de Google Drive / Sheets o devuelve el ID si ya lo es."""
    raw = (url_o_id or "").strip()
    if not raw:
        raise ValueError("Ingresa un enlace o ID válido de Google Drive / Sheets.")

    patrones = [
        r"/spreadsheets/d/([a-zA-Z0-9_-]+)",
        r"/file/d/([a-zA-Z0-9_-]+)",
        r"[?&]id=([a-zA-Z0-9_-]+)",
        r"^([a-zA-Z0-9_-]{20,})$",
    ]
    for pat in patrones:
        match = re.search(pat, raw)
        if match:
            return match.group(1)

    raise ValueError("No se pudo extraer el ID del archivo desde ese enlace.")


def _cargar_creds_existentes() -> Credentials | None:
    token_file = get_settings().google_token_path
    if not token_file or not os.path.exists(token_file):
        return None
    try:
        creds = Credentials.from_authorized_user_file(token_file, SCOPES)
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
            with open(token_file, "w", encoding="utf-8") as f:
                f.write(creds.to_json())
        return creds
    except Exception:
        return None


def obtener_estado_oauth() -> dict[str, bool]:
    client_file = get_settings().google_oauth_client_path
    client_ok = bool(client_file and os.path.exists(client_file))
    creds = _cargar_creds_existentes() if client_ok else None
    return {
        "client_configurado": client_ok,
        "autenticado": bool(creds and creds.valid),
    }


def conectar_oauth(forzar: bool = False) -> dict[str, bool]:
    """Obtiene o renueva el token OAuth 2.0 para Google Drive / Sheets."""
    settings = get_settings()
    if not os.path.exists(settings.google_oauth_client_path):
        raise FileNotFoundError(
            f"No existe '{settings.google_oauth_client_path}'."
        )

    if not forzar:
        creds = _cargar_creds_existentes()
        if creds and creds.valid:
            return {"ok": True, "autenticado": True}

    flow = InstalledAppFlow.from_client_secrets_file(settings.google_oauth_client_path, SCOPES)
    creds = flow.run_local_server(port=0)
    with open(settings.google_token_path, "w", encoding="utf-8") as f:
        f.write(creds.to_json())
    return {"ok": True, "autenticado": True}


def _obtener_creds_validas() -> Credentials:
    settings = get_settings()
    if not os.path.exists(settings.google_oauth_client_path):
        raise RuntimeError(f"Falta '{settings.google_oauth_client_path}'.")
    creds = _cargar_creds_existentes()
    if not creds or not creds.valid:
        raise RuntimeError("Sesión de Google Drive no autorizada aún.")
    return creds


def descargar_excel_drive_bytes(url_o_id: str) -> bytes:
    """Descarga un .xlsx o exporta un Google Sheet a bytes .xlsx para leerlo con Polars."""
    file_id = extraer_file_id(url_o_id)
    creds = _obtener_creds_validas()
    service = build("drive", "v3", credentials=creds, cache_discovery=False)

    meta: dict[str, Any] = service.files().get(fileId=file_id, fields="id,name,mimeType").execute()
    mime = meta.get("mimeType", "")

    if mime == GOOGLE_SHEET_MIME:
        request = service.files().export_media(fileId=file_id, mimeType=XLSX_MIME)
    else:
        request = service.files().get_media(fileId=file_id)

    buffer = io.BytesIO()
    downloader = MediaIoBaseDownload(buffer, request)
    done = False
    while not done:
        _, done = downloader.next_chunk()
    return buffer.getvalue()


def subir_excel_drive_bytes(file_id: str, xlsx_bytes: bytes) -> dict[str, Any]:
    """Actualiza un archivo Excel existente en Google Drive desde memoria."""
    creds = _obtener_creds_validas()
    service = build("drive", "v3", credentials=creds, cache_discovery=False)
    media = MediaIoBaseUpload(io.BytesIO(xlsx_bytes), mimetype=XLSX_MIME, resumable=True)
    return service.files().update(fileId=file_id, media_body=media).execute()
