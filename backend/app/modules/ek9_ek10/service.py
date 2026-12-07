"""Servicio principal de EK9 - EK10: sesión XLSX/Drive, estados, Reporte de Insumos y exportación."""
from datetime import date, datetime
import io
import json
import os
from pathlib import Path
import re
import threading
import time
import unicodedata
from typing import Any

from fastapi import HTTPException
import httpx
import openpyxl
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side

from app.modules.ek9_ek10 import drive_service
from app.modules.ek9_ek10.puffy_service import PuffyService
from app.modules.proyectos.router import REPORTE_INSUMO_URL

_BACKEND_DIR = Path(__file__).resolve().parents[3]
_SESSION_PATH = _BACKEND_DIR / "data" / "ek9_ek10_session.json"
_lock = threading.RLock()

_REPORTE_CACHE: dict[tuple[str, str], tuple[float, dict[str, Any]]] = {}
_REPORTE_CACHE_TTL_S = 300.0


def estado_vacio() -> dict[str, Any]:
    return {
        "cargado": False,
        "archivo_nombre": "",
        "hojas": [],
        "ordenes": [],
        "detalle": [],
        "drive_file_id": "",
        "drive_url": "",
        "drive_auto_sync": False,
        "drive_ultimo_sync": "",
        "drive_ultimo_error": "",
    }


def cargar_sesion() -> dict[str, Any]:
    with _lock:
        if not _SESSION_PATH.exists():
            return estado_vacio()
        try:
            data = json.loads(_SESSION_PATH.read_text(encoding="utf-8"))
            if not isinstance(data, dict):
                return estado_vacio()
            return {
                "cargado": bool(data.get("cargado", False)),
                "archivo_nombre": data.get("archivo_nombre", ""),
                "hojas": data.get("hojas", []),
                "ordenes": data.get("ordenes", []),
                "detalle": data.get("detalle", []),
                "drive_file_id": data.get("drive_file_id", ""),
                "drive_url": data.get("drive_url", ""),
                "drive_auto_sync": bool(data.get("drive_auto_sync", False)),
                "drive_ultimo_sync": data.get("drive_ultimo_sync", ""),
                "drive_ultimo_error": data.get("drive_ultimo_error", ""),
            }
        except Exception:
            return estado_vacio()


def guardar_sesion(data: dict[str, Any]) -> None:
    with _lock:
        _SESSION_PATH.parent.mkdir(parents=True, exist_ok=True)
        tmp = _SESSION_PATH.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(tmp, _SESSION_PATH)


def _normalizar_clave(texto: Any) -> str:
    if texto is None:
        return ""
    s = str(texto).strip()
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode("ascii")
    return re.sub(r"[^A-Za-z0-9]+", "_", s).strip("_").upper()


def _a_numero(val: Any, default: float | None = 0.0) -> float | None:
    if val is None or val == "":
        return default
    if isinstance(val, (int, float)):
        return float(val)
    s = str(val).strip().replace("$", "").replace(",", "")
    if not s:
        return default
    try:
        return float(s)
    except ValueError:
        return default


def _a_entero(val: Any, default: int = 0) -> int:
    num = _a_numero(val, None)
    return default if num is None else int(round(num))


def _a_texto(val: Any) -> str:
    if val is None:
        return ""
    if isinstance(val, (datetime, date)):
        return val.strftime("%Y-%m-%d")
    if isinstance(val, float) and val.is_integer():
        return str(int(val))
    s = str(val).strip()
    if re.fullmatch(r"\d+\.0+", s):
        return s.split(".", 1)[0]
    return s


def _a_bool(val: Any) -> bool:
    if isinstance(val, bool):
        return val
    if val is None:
        return False
    return str(val).strip().upper() in ("1", "TRUE", "SI", "SÍ", "YES", "X", "YA")


def _leer_hoja_como_dicts(ws: Any) -> list[dict[str, Any]]:
    rows = list(ws.iter_rows(values_only=True))
    if not rows:
        return []

    header_idx = 0
    for idx, row in enumerate(rows[:15]):
        non_empty = sum(1 for c in row if c is not None and str(c).strip() != "")
        if non_empty >= 2:
            header_idx = idx
            break

    headers = [_normalizar_clave(h) for h in rows[header_idx]]
    if not any(headers):
        return []

    registros: list[dict[str, Any]] = []
    for row in rows[header_idx + 1 :]:
        if not row or all(c is None or str(c).strip() == "" for c in row):
            continue
        item: dict[str, Any] = {}
        for col_idx, key in enumerate(headers):
            if not key:
                continue
            item[key] = row[col_idx] if col_idx < len(row) else None
        if item:
            registros.append(item)
    return registros


def _mapear_orden(raw: dict[str, Any], idx: int) -> dict[str, Any]:
    numero = _a_entero(
        raw.get("NUMERO") or raw.get("NO_ORDEN") or raw.get("ORDEN") or raw.get("NUM"),
        idx + 1,
    )
    estado = _a_texto(raw.get("ESTADO") or raw.get("ESTATUS")).upper() or "SIN REQUISICION"
    return {
        "CC": _a_texto(raw.get("CC") or raw.get("CENTRO_COSTOS") or raw.get("OBRA") or "EY0"),
        "NUMERO": numero,
        "NOMBRE": _a_texto(raw.get("NOMBRE") or raw.get("PROVEEDOR") or raw.get("RAZON_SOCIAL") or f"Orden #{numero}"),
        "CLAVE_PROVEEDOR": _a_texto(raw.get("CLAVE_PROVEEDOR") or raw.get("CLAVE_PROV") or raw.get("ID_PROVEEDOR")),
        "SUB_TOTAL": _a_numero(raw.get("SUB_TOTAL") if "SUB_TOTAL" in raw else raw.get("SUBTOTAL"), 0.0) or 0.0,
        "IVA": _a_numero(raw.get("IVA"), 0.0) or 0.0,
        "TOTAL": _a_numero(raw.get("TOTAL") if "TOTAL" in raw else raw.get("IMPORTE_TOTAL"), 0.0) or 0.0,
        "REQUISICION_EK10": _a_texto(raw.get("REQUISICION_EK10") or raw.get("REQUISICION")),
        "COMPLEMENTO": _a_texto(raw.get("COMPLEMENTO") or raw.get("SEGUNDA_REQUI")),
        "ORDEN_COMPRA_EK10": _a_texto(
            raw.get("ORDEN_COMPRA_EK10") or raw.get("ORDEN_DE_COMPRA_EK10") or raw.get("OC_EK10")
        ),
        "ESTADO": estado,
        "VERIFICADO_ARYVE": _a_texto(raw.get("VERIFICADO_ARYVE")),
        "ORIGEN_REQUISICION": _a_texto(raw.get("ORIGEN_REQUISICION") or "XLSX"),
        "marcado_listo": _a_bool(raw.get("MARCADO_LISTO")),
        "notas_usuario": _a_texto(raw.get("NOTAS_USUARIO")),
    }


def _mapear_detalle(raw: dict[str, Any], idx: int) -> dict[str, Any]:
    numero = _a_entero(
        raw.get("NUMERO") or raw.get("NO_ORDEN") or raw.get("ORDEN") or raw.get("NUM"),
        0,
    )
    precio_ek10_raw = raw.get("PRECIO_EK10")
    precio_ek10 = _a_numero(precio_ek10_raw, None) if precio_ek10_raw not in (None, "") else None
    return {
        "id": _a_entero(raw.get("ID"), idx + 1) or (idx + 1),
        "CC": _a_texto(raw.get("CC") or raw.get("CENTRO_COSTOS") or "EY0"),
        "NUMERO": numero,
        "INSUMO": _a_texto(raw.get("INSUMO") or raw.get("CLAVE") or raw.get("CODIGO")),
        "DESCRIPCION": _a_texto(raw.get("DESCRIPCION") or raw.get("CONCEPTO") or raw.get("MATERIAL")),
        "FECHA_ENTREGA": _a_texto(raw.get("FECHA_ENTREGA")),
        "CANTIDAD": _a_numero(raw.get("CANTIDAD"), 0.0) or 0.0,
        "DISPONIBLE_NIVELES": _a_numero(raw.get("DISPONIBLE_NIVELES"), 0.0) or 0.0,
        "ADITIVA": _a_numero(raw.get("ADITIVA"), 0.0) or 0.0,
        "PRECIO_EK9": _a_numero(raw.get("PRECIO_EK9") if "PRECIO_EK9" in raw else raw.get("PRECIO"), 0.0) or 0.0,
        "PRECIO_EK10": precio_ek10,
        "IMPORTE": _a_numero(raw.get("IMPORTE") if "IMPORTE" in raw else raw.get("TOTAL"), 0.0) or 0.0,
        "REQUISICION_EK10": _a_texto(raw.get("REQUISICION_EK10") or raw.get("REQUISICION")),
        "COMPLEMENTO": _a_texto(raw.get("COMPLEMENTO")),
        "ORDEN_COMPRA_EK10": _a_texto(
            raw.get("ORDEN_COMPRA_EK10") or raw.get("ORDEN_DE_COMPRA_EK10") or raw.get("OC_EK10")
        ),
        "ESTADO": _a_texto(raw.get("ESTADO") or raw.get("ESTATUS")).upper() or "SIN REQUISICION",
        "VERIFICADO_ARYVE": _a_texto(raw.get("VERIFICADO_ARYVE")),
        "ORIGEN_REQUISICION": _a_texto(raw.get("ORIGEN_REQUISICION") or "XLSX"),
        "EN_ARYVE": _a_numero(raw.get("EN_ARYVE"), 0.0) or 0.0,
        "FALTA_EN_ARYVE": _a_numero(raw.get("FALTA_EN_ARYVE"), 0.0) or 0.0,
        "ESTATUS_FALTANTE": _a_texto(raw.get("ESTATUS_FALTANTE")),
        "marcado_listo": _a_bool(raw.get("MARCADO_LISTO")),
        "notas_usuario": _a_texto(raw.get("NOTAS_USUARIO")),
        "partida_seleccionada": _a_texto(raw.get("PARTIDA_SELECCIONADA")),
        "partida_seleccionada_nombre": _a_texto(raw.get("PARTIDA_SELECCIONADA_NOMBRE")),
        "partida_seleccionada_por_req": _a_numero(raw.get("PARTIDA_SELECCIONADA_POR_REQ"), None),
    }


def recalcular_estado_orden(o: dict[str, Any]) -> bool:
    req = str(o.get("REQUISICION_EK10") or "").strip()
    oc = str(o.get("ORDEN_COMPRA_EK10") or "").strip()
    estado_actual = str(o.get("ESTADO") or "").strip().upper()
    nuevo_estado = estado_actual

    if req and oc:
        nuevo_estado = "COMPLETA"
    elif req and not oc and estado_actual in ("", "SIN REQUISICION"):
        nuevo_estado = "SIN ORDEN DE COMPRA"

    if nuevo_estado != estado_actual:
        o["ESTADO"] = nuevo_estado
        if nuevo_estado == "COMPLETA" and not str(o.get("VERIFICADO_ARYVE") or "").startswith("COMPLETA"):
            o["VERIFICADO_ARYVE"] = "COMPLETA · COMPRADA"
        return True
    return False


def aplicar_folios_y_estados(ordenes: list[dict[str, Any]], detalle: list[dict[str, Any]] | None = None) -> int:
    if not ordenes:
        return 0
    folios_fijos = PuffyService.cargar_folios_fijos()
    actualizadas = 0
    mapa_ordenes: dict[int, dict[str, Any]] = {}

    for o in ordenes:
        key_folio = f"{str(o.get('CC') or 'EY0').strip().upper()}_{int(o.get('NUMERO', 0))}"
        fijo = folios_fijos.get(key_folio)
        if fijo:
            if fijo.get("folio") and o.get("REQUISICION_EK10") != fijo["folio"]:
                o["REQUISICION_EK10"] = fijo["folio"]
                actualizadas += 1
            if fijo.get("requi_fija") and not o.get("requi_fija_puffy"):
                o["requi_fija_puffy"] = True
                actualizadas += 1
            if fijo.get("oc") and o.get("ORDEN_COMPRA_EK10") != fijo["oc"]:
                o["ORDEN_COMPRA_EK10"] = fijo["oc"]
                actualizadas += 1

        if recalcular_estado_orden(o):
            actualizadas += 1
        mapa_ordenes[int(o.get("NUMERO", -1))] = o

    if detalle:
        for d in detalle:
            o = mapa_ordenes.get(int(d.get("NUMERO", -1)))
            if o:
                for k in ("ESTADO", "REQUISICION_EK10", "ORDEN_COMPRA_EK10", "VERIFICADO_ARYVE"):
                    if o.get(k) is not None and d.get(k) != o.get(k):
                        d[k] = o[k]
                        actualizadas += 1

    return actualizadas


def procesar_bytes_xlsx(
    nombre: str,
    contenido: bytes,
    drive_file_id: str = "",
    drive_url: str = "",
) -> dict[str, Any]:
    try:
        wb = openpyxl.load_workbook(io.BytesIO(contenido), data_only=True)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"No se pudo leer el archivo Excel: {exc}")

    hojas = wb.sheetnames
    if not hojas:
        raise HTTPException(status_code=400, detail="El archivo Excel no contiene hojas.")

    hoja_ordenes = None
    hoja_detalle = None
    for h in hojas:
        norm = _normalizar_clave(h)
        if hoja_ordenes is None and any(k in norm for k in ("ORDEN", "EY0", "RESUMEN", "CABECERA")):
            hoja_ordenes = h
        elif hoja_detalle is None and any(k in norm for k in ("DETALLE", "PARTIDA", "INSUMO", "MATERIAL")):
            hoja_detalle = h

    if hoja_ordenes is None:
        hoja_ordenes = hojas[0]
    if hoja_detalle is None and len(hojas) > 1:
        hoja_detalle = next((h for h in hojas if h != hoja_ordenes), None)

    raw_ordenes = _leer_hoja_como_dicts(wb[hoja_ordenes]) if hoja_ordenes else []
    raw_detalle = _leer_hoja_como_dicts(wb[hoja_detalle]) if hoja_detalle else []

    if not raw_detalle and raw_ordenes and any("INSUMO" in r for r in raw_ordenes[:5]):
        raw_detalle = raw_ordenes
        agrupadas: dict[int, dict[str, Any]] = {}
        for idx, r in enumerate(raw_detalle):
            num = _a_entero(r.get("NUMERO") or r.get("ORDEN"), idx + 1)
            if num not in agrupadas:
                agrupadas[num] = {
                    "CC": r.get("CC") or "EY0",
                    "NUMERO": num,
                    "NOMBRE": r.get("NOMBRE") or r.get("PROVEEDOR") or f"Orden #{num}",
                    "SUB_TOTAL": 0.0,
                    "IVA": 0.0,
                    "TOTAL": 0.0,
                    "REQUISICION_EK10": r.get("REQUISICION_EK10"),
                    "COMPLEMENTO": r.get("COMPLEMENTO"),
                    "ORDEN_COMPRA_EK10": r.get("ORDEN_COMPRA_EK10"),
                    "ESTADO": r.get("ESTADO") or "SIN REQUISICION",
                }
            imp = _a_numero(r.get("IMPORTE"), 0.0) or 0.0
            agrupadas[num]["SUB_TOTAL"] += imp
            agrupadas[num]["TOTAL"] += imp
        raw_ordenes = list(agrupadas.values())

    ordenes = [_mapear_orden(r, i) for i, r in enumerate(raw_ordenes)]
    detalle = [_mapear_detalle(r, i) for i, r in enumerate(raw_detalle)]

    vistas_num: set[int] = set()
    ordenes_unicas: list[dict[str, Any]] = []
    for o in ordenes:
        if o["NUMERO"] not in vistas_num:
            vistas_num.add(o["NUMERO"])
            ordenes_unicas.append(o)

    aplicar_folios_y_estados(ordenes_unicas, detalle)
    oauth_ok = drive_service.obtener_estado_oauth().get("autenticado", False)

    sesion = {
        "cargado": True,
        "archivo_nombre": nombre,
        "hojas": hojas,
        "ordenes": ordenes_unicas,
        "detalle": detalle,
        "drive_file_id": drive_file_id,
        "drive_url": drive_url,
        "drive_auto_sync": bool(drive_file_id and oauth_ok),
        "drive_ultimo_sync": datetime.now().strftime("%H:%M:%S") if drive_file_id else "",
        "drive_ultimo_error": "",
    }
    guardar_sesion(sesion)
    return {"ok": True, **sesion}


async def consultar_presupuesto_insumo(
    obra: str,
    insumo: str,
    cantidad: float = 0.0,
    forzar: bool = False,
) -> dict[str, Any]:
    """Consulta el Reporte de Insumos para encontrar partidas disponibles y ordenar la mejor opción."""
    obra_clean = str(obra or "").strip().upper()
    insumo_clean = _a_texto(insumo).upper()
    if not obra_clean or not insumo_clean:
        raise HTTPException(status_code=400, detail="Se requiere obra e insumo para consultar.")

    cache_key = (obra_clean, insumo_clean)
    ahora = time.monotonic()
    hit = _REPORTE_CACHE.get(cache_key)

    if not forzar and hit and (ahora - hit[0]) < _REPORTE_CACHE_TTL_S:
        reporte = hit[1]
    else:
        try:
            async with httpx.AsyncClient(timeout=45.0, verify=True) as client:
                resp = await client.get(
                    REPORTE_INSUMO_URL,
                    params={"obra": obra_clean, "insumo": insumo_clean},
                    headers={"Accept": "application/json"},
                )
            reporte = resp.json()
        except httpx.TimeoutException as exc:
            raise HTTPException(status_code=504, detail="La API de Reporte de Insumos tardó demasiado en responder.") from exc
        except Exception as exc:
            raise HTTPException(status_code=502, detail=f"Error consultando Reporte de Insumos: {exc}") from exc

        if resp.status_code >= 400 or (isinstance(reporte, dict) and reporte.get("ok") is False):
            detail = reporte.get("error") or reporte.get("detail") if isinstance(reporte, dict) else "Error en Reporte de Insumos"
            raise HTTPException(status_code=400, detail=str(detail))
        if isinstance(reporte, dict):
            _REPORTE_CACHE[cache_key] = (ahora, reporte)

    partidas_raw = reporte.get("partidas", []) or []
    coincidencias: list[dict[str, Any]] = []

    for p in partidas_raw:
        fr = p.get("frente") or {}
        p_codigo = _a_texto(p.get("codigo"))
        p_nombre = _a_texto(p.get("nombre"))
        p_nivel = _a_texto(p.get("nivel"))
        f_codigo = _a_texto(fr.get("codigo"))
        f_nombre = _a_texto(fr.get("nombre"))

        for ins in p.get("insumos", []) or []:
            clave = _a_texto(ins.get("clave")).upper()
            if clave != insumo_clean:
                continue

            ppto_real = float(ins.get("presupuesto_real") or 0.0)
            requisitado = float(ins.get("requisitado") or 0.0)
            comprado = float(ins.get("comprado") or 0.0)
            por_req = float(ins.get("por_requisitar") or 0.0)
            por_comp = float(ins.get("por_comprar") or 0.0)
            cubre = por_req >= cantidad if cantidad > 0 else por_req > 0

            coincidencias.append(
                {
                    "frente_codigo": f_codigo,
                    "frente_nombre": f_nombre,
                    "partida_codigo": p_codigo,
                    "partida_nombre": p_nombre,
                    "nivel": p_nivel,
                    "insumo_clave": clave,
                    "insumo_nombre": _a_texto(ins.get("nombre")),
                    "unidad": _a_texto(ins.get("unidad")),
                    "presupuesto_real": round(ppto_real, 4),
                    "requisitado": round(requisitado, 4),
                    "comprado": round(comprado, 4),
                    "por_requisitar": round(por_req, 4),
                    "por_comprar": round(por_comp, 4),
                    "situacion": _a_texto(ins.get("situacion")),
                    "cubre": cubre,
                    "diferencia": round(por_req - cantidad, 4),
                    "es_recomendado": False,
                }
            )

    def _orden_clave(item: dict[str, Any]) -> tuple[int, float, float]:
        por_req = item["por_requisitar"]
        if item["cubre"]:
            return (0, round(por_req - cantidad, 6), -por_req)
        if por_req > 0:
            return (1, round(cantidad - por_req, 6), -por_req)
        return (2, -por_req, 0.0)

    coincidencias.sort(key=_orden_clave)
    if coincidencias:
        coincidencias[0]["es_recomendado"] = True

    return {
        "ok": True,
        "obra": obra_clean,
        "insumo": insumo_clean,
        "cantidad": cantidad,
        "total_encontrados": len(coincidencias),
        "recomendado": coincidencias[0] if coincidencias else None,
        "partidas": coincidencias,
    }


def generar_xlsx_bytes() -> tuple[bytes, str]:
    with _lock:
        data = cargar_sesion()
        if not data.get("cargado") or not data.get("ordenes"):
            raise HTTPException(status_code=400, detail="No hay archivo cargado para exportar.")
        aplicar_folios_y_estados(data["ordenes"], data.get("detalle"))
        ordenes = data.get("ordenes", [])
        detalle = data.get("detalle", [])
        nombre_orig = data.get("archivo_nombre") or "EK9_EK10.xlsx"

    cc_principal = str(ordenes[0].get("CC") or "EY0").strip().upper() if ordenes else "EY0"
    wb = openpyxl.Workbook()
    ws_ord = wb.active
    ws_ord.title = f"Ordenes {cc_principal}"[:31]
    ws_det = wb.create_sheet("Detalle")

    header_fill = PatternFill(start_color="1E293B", end_color="1E293B", fill_type="solid")
    header_font = Font(bold=True, color="FFFFFF", size=10)
    fill_completa = PatternFill(start_color="C6EFCE", end_color="C6EFCE", fill_type="solid")
    font_completa = Font(bold=True, color="006100", size=10)
    fill_sin_req = PatternFill(start_color="FFC7CE", end_color="FFC7CE", fill_type="solid")
    font_sin_req = Font(bold=True, color="9C0006", size=10)
    fill_pendiente = PatternFill(start_color="FFEB9C", end_color="FFEB9C", fill_type="solid")
    font_pendiente = Font(bold=True, color="9C6500", size=10)
    thin_border = Border(
        left=Side(style="thin", color="E2E8F0"),
        right=Side(style="thin", color="E2E8F0"),
        top=Side(style="thin", color="E2E8F0"),
        bottom=Side(style="thin", color="E2E8F0"),
    )

    def _estilar_estado(cell: Any, estado_val: str) -> None:
        est = str(estado_val or "").strip().upper()
        if est == "COMPLETA":
            cell.fill = fill_completa
            cell.font = font_completa
        elif est == "SIN REQUISICION":
            cell.fill = fill_sin_req
            cell.font = font_sin_req
        else:
            cell.fill = fill_pendiente
            cell.font = font_pendiente

    cols_ord = [
        "CC", "NUMERO", "NOMBRE", "CLAVE_PROVEEDOR", "SUB_TOTAL", "IVA", "TOTAL",
        "REQUISICION_EK10", "COMPLEMENTO", "ORDEN_COMPRA_EK10", "ESTADO",
        "VERIFICADO_ARYVE", "ORIGEN_REQUISICION", "NOTAS_USUARIO",
    ]
    ws_ord.append(cols_ord)
    for col_idx in range(1, len(cols_ord) + 1):
        c = ws_ord.cell(row=1, column=col_idx)
        c.fill = header_fill
        c.font = header_font
        c.alignment = Alignment(horizontal="center", vertical="center")

    for r_idx, o in enumerate(ordenes, start=2):
        ws_ord.append([
            o.get("CC", ""), o.get("NUMERO", ""), o.get("NOMBRE", ""), o.get("CLAVE_PROVEEDOR", ""),
            float(o.get("SUB_TOTAL") or 0), float(o.get("IVA") or 0), float(o.get("TOTAL") or 0),
            o.get("REQUISICION_EK10", ""), o.get("COMPLEMENTO", ""), o.get("ORDEN_COMPRA_EK10", ""),
            o.get("ESTADO", ""), o.get("VERIFICADO_ARYVE", ""), o.get("ORIGEN_REQUISICION", ""),
            o.get("notas_usuario", ""),
        ])
        for c_idx in range(1, len(cols_ord) + 1):
            cell = ws_ord.cell(row=r_idx, column=c_idx)
            cell.border = thin_border
            if c_idx in (5, 6, 7):
                cell.number_format = "#,##0.00"
        _estilar_estado(ws_ord.cell(row=r_idx, column=11), o.get("ESTADO", ""))

    ws_ord.freeze_panes = "A2"
    ws_ord.auto_filter.ref = f"A1:N{max(1, len(ordenes) + 1)}"

    cols_det = [
        "CC", "NUMERO", "INSUMO", "DESCRIPCION", "FECHA_ENTREGA", "CANTIDAD",
        "DISPONIBLE_NIVELES", "ADITIVA", "PRECIO_EK9", "PRECIO_EK10", "IMPORTE",
        "REQUISICION_EK10", "COMPLEMENTO", "ORDEN_COMPRA_EK10", "ESTADO",
        "VERIFICADO_ARYVE", "ORIGEN_REQUISICION", "EN_ARYVE", "FALTA_EN_ARYVE",
        "ESTATUS_FALTANTE", "PARTIDA_SELECCIONADA",
    ]
    ws_det.append(cols_det)
    for col_idx in range(1, len(cols_det) + 1):
        c = ws_det.cell(row=1, column=col_idx)
        c.fill = header_fill
        c.font = header_font
        c.alignment = Alignment(horizontal="center", vertical="center")

    for r_idx, d in enumerate(detalle, start=2):
        ws_det.append([
            d.get("CC", ""), d.get("NUMERO", ""), _a_texto(d.get("INSUMO")), d.get("DESCRIPCION", ""),
            d.get("FECHA_ENTREGA", ""), float(d.get("CANTIDAD") or 0),
            float(d.get("DISPONIBLE_NIVELES") or 0), float(d.get("ADITIVA") or 0),
            float(d.get("PRECIO_EK9") or 0),
            d.get("PRECIO_EK10") if d.get("PRECIO_EK10") not in (None, "") else "",
            float(d.get("IMPORTE") or 0), d.get("REQUISICION_EK10", ""), d.get("COMPLEMENTO", ""),
            d.get("ORDEN_COMPRA_EK10", ""), d.get("ESTADO", ""), d.get("VERIFICADO_ARYVE", ""),
            d.get("ORIGEN_REQUISICION", ""), float(d.get("EN_ARYVE") or 0),
            float(d.get("FALTA_EN_ARYVE") or 0), d.get("ESTATUS_FALTANTE", ""),
            d.get("partida_seleccionada", ""),
        ])
        for c_idx in range(1, len(cols_det) + 1):
            cell = ws_det.cell(row=r_idx, column=c_idx)
            cell.border = thin_border
            if c_idx in (9, 10, 11) and cell.value != "":
                cell.number_format = "#,##0.00"
        _estilar_estado(ws_det.cell(row=r_idx, column=15), d.get("ESTADO", ""))

    ws_det.freeze_panes = "A2"
    ws_det.auto_filter.ref = f"A1:U{max(1, len(detalle) + 1)}"

    for ws in (ws_ord, ws_det):
        for col in ws.columns:
            max_len = max((len(str(cell.value or "")) for cell in col[:200]), default=8)
            ws.column_dimensions[col[0].column_letter].width = min(max(max_len + 3, 10), 42)

    buf = io.BytesIO()
    wb.save(buf)
    base_name = os.path.splitext(nombre_orig)[0]
    return buf.getvalue(), f"{base_name}_Actualizado.xlsx"
