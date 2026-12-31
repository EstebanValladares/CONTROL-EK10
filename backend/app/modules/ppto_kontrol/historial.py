"""Historial de auditoría PptoKontrol en Firestore (resúmenes livianos, no el árbol completo).

Estructura:
- auditoria_pk/{CLAVE}                      -> resumen vigente + detalle de negativos (se sobrescribe)
- auditoria_pk/{CLAVE}/dias/{YYYY-MM-DD}    -> 1 resumen por día (se sobrescribe si se escanea varias veces)
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

from app.core.firebase_client import FirebaseClient, sanitizar_doc_id

COLECCION = "auditoria_pk"
MAX_TARJETAS_DETALLE = 300  # protege el límite de 1 MiB por documento
MAX_CORREGIDOS = 300
MAX_KEYS = 5000


def _hoy_local() -> str:
    # Fecha de México (UTC-6, sin horario de verano)
    return (datetime.now(timezone.utc) - timedelta(hours=6)).strftime("%Y-%m-%d")


def _claves_negativos(tarjetas: list[dict[str, Any]]) -> set[str]:
    keys: set[str] = set()
    for t in tarjetas:
        for f in t.get("filas", []):
            for s in f.get("suministros_negativos", []) or []:
                keys.add(f"{t['id_wbs']}|{f.get('id_asignacion')}|{s.get('id')}|{s.get('clave')}")
    return keys


def _detalle_negativos(tarjetas: list[dict[str, Any]]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for t in tarjetas:
        if not t.get("tiene_anomalia"):
            continue
        negs = []
        for f in t.get("filas", []):
            for s in f.get("suministros_negativos", []) or []:
                negs.append({
                    "fila": f.get("fila"),
                    "id_asignacion": f.get("id_asignacion"),
                    "id_tabulador": f.get("id_tabulador"),
                    "tipo_kontrol": f.get("tipo_kontrol"),
                    "id": s.get("id"),
                    "clave": s.get("clave"),
                    "nombre": s.get("nombre"),
                    "cantidad": s.get("cantidad"),
                    "importe": s.get("importe"),
                })
        out.append({
            "id_wbs": t["id_wbs"],
            "codigo": t.get("codigo"),
            "nombre": t.get("nombre"),
            "negativos": negs,
        })
        if len(out) >= MAX_TARJETAS_DETALLE:
            break
    return out


def registrar_escaneo(resultado: dict[str, Any]) -> dict[str, Any] | None:
    """Guarda el resumen del escaneo. Nunca lanza: si Firestore falla, solo se omite."""
    try:
        db = FirebaseClient.get_db()
        if db is None or FirebaseClient.is_quota_exceeded():
            return None

        obra = resultado.get("obra") or {}
        clave = sanitizar_doc_id(str(obra.get("clave") or "")).upper()
        if not clave or clave == "SIN_NOMBRE":
            return None

        tarjetas = resultado.get("tarjetas") or []
        res = resultado.get("resumen") or {}
        es_incremental = bool(resultado.get("es_incremental"))
        fecha = _hoy_local()

        detalle_nuevo = _detalle_negativos(tarjetas)
        wbs_escaneados = {t.get("id_wbs") for t in tarjetas if t.get("id_wbs") is not None}

        ref = db.collection(COLECCION).document(clave)
        previo = ref.get()
        keys_previas: set[str] = set()
        prev_detalle: list[dict[str, Any]] = []
        prev_corregidos: list[dict[str, Any]] = []
        if previo.exists:
            prev_data = previo.to_dict() or {}
            keys_previas = set(prev_data.get("keys_negativos") or [])
            prev_detalle = prev_data.get("detalle") or []
            prev_corregidos = prev_data.get("corregidos") or []

        if es_incremental and prev_detalle:
            # Conservar tarjetas previas que no se re-escanearon en este lote incremental
            detalle_map: dict[Any, dict[str, Any]] = {
                td.get("id_wbs"): td
                for td in prev_detalle
                if td.get("id_wbs") not in wbs_escaneados
            }
            for td in detalle_nuevo:
                detalle_map[td.get("id_wbs")] = td
            detalle_actual = list(detalle_map.values())[:MAX_TARJETAS_DETALLE]
        else:
            detalle_actual = detalle_nuevo

        keys_nuevas: set[str] = set()
        for td in detalle_actual:
            for n in td.get("negativos") or []:
                keys_nuevas.add(f"{td.get('id_wbs')}|{n.get('id_asignacion')}|{n.get('id')}|{n.get('clave')}")

        nuevos = len(keys_nuevas - keys_previas) if previo.exists else len(keys_nuevas)
        resueltos = len(keys_previas - keys_nuevas) if previo.exists else 0
        # Conjunto actual de (id_wbs, clave) para detectar insumos que antes estaban en negativo y ya no
        actuales_par: set[tuple[Any, str]] = set()
        for td in detalle_actual:
            for n in td.get("negativos") or []:
                actuales_par.add((td.get("id_wbs"), str(n.get("clave") or "")))

        corregidos_map: dict[tuple[Any, str], dict[str, Any]] = {}
        # Conservar corregidos previos que sigan limpios (no reaparecieron en negativo)
        for c in prev_corregidos:
            par = (c.get("id_wbs"), str(c.get("clave") or ""))
            if par not in actuales_par:
                corregidos_map[par] = c

        # Agregar los que estaban en el detalle previo y ya no están en negativo
        if previo.exists:
            for td in prev_detalle:
                wbs_id = td.get("id_wbs")
                for n in td.get("negativos") or []:
                    clave_ins = str(n.get("clave") or "")
                    par = (wbs_id, clave_ins)
                    if par not in actuales_par and par not in corregidos_map:
                        corregidos_map[par] = {
                            "id_wbs": wbs_id,
                            "codigo": td.get("codigo") or "",
                            "tarjeta_nombre": td.get("nombre") or "",
                            "clave": clave_ins,
                            "nombre": n.get("nombre") or "",
                            "fecha": fecha,
                        }

        corregidos = list(corregidos_map.values())[:MAX_CORREGIDOS]

        resumen = {
            "clave": clave,
            "nombre": obra.get("nombre", ""),
            "id_obra": obra.get("id_obra"),
            "id_tabulador": resultado.get("id_tabulador"),
            "fecha": fecha,
            "fecha_escaneo": resultado.get("fecha_escaneo"),
            "duracion_segundos": resultado.get("duracion_segundos"),
            "total_tarjetas": res.get("total_tarjetas_wbs", 0),
            "total_fraccionadas": res.get("total_fraccionadas", 0),
            "tarjetas_con_negativos": res.get("total_anomalias", 0),
            "total_suministros_negativos": res.get("total_suministros_negativos", 0),
            "total_corregidos": len(corregidos),
            "nuevos": nuevos,
            "resueltos": resueltos,
        }

        ref.set({
            **resumen,
            "keys_negativos": sorted(keys_nuevas)[:MAX_KEYS],
            "detalle": detalle_actual,
            "corregidos": corregidos,
        })
        ref.collection("dias").document(fecha).set(resumen)
        return resumen
    except Exception as exc:  # noqa: BLE001
        FirebaseClient.mark_quota_exceeded(exc)
        print(f"[ppto_kontrol.historial] No se pudo registrar escaneo: {exc}")
        return None


def listar_cartera() -> list[dict[str, Any]]:
    """Último resumen por obra (1 lectura por obra, sin el detalle)."""
    db = FirebaseClient.get_db()
    if db is None:
        return []
    out = []
    for doc in db.collection(COLECCION).stream():
        d = doc.to_dict() or {}
        d.pop("keys_negativos", None)
        d.pop("detalle", None)
        d.pop("corregidos", None)
        out.append(d)
    out.sort(key=lambda x: x.get("total_suministros_negativos", 0), reverse=True)
    return out


def historial_obra(clave: str, dias: int = 30) -> list[dict[str, Any]]:
    db = FirebaseClient.get_db()
    if db is None:
        return []
    desde = (datetime.now(timezone.utc) - timedelta(hours=6, days=max(1, dias))).strftime("%Y-%m-%d")
    col = db.collection(COLECCION).document(sanitizar_doc_id(clave).upper()).collection("dias")
    docs = col.where("fecha", ">=", desde).order_by("fecha").stream()
    return [d.to_dict() for d in docs]


def detalle_obra(clave: str) -> dict[str, Any] | None:
    db = FirebaseClient.get_db()
    if db is None:
        return None
    doc = db.collection(COLECCION).document(sanitizar_doc_id(clave).upper()).get()
    if not doc.exists:
        return None
    d = doc.to_dict() or {}
    d.pop("keys_negativos", None)
    return d
