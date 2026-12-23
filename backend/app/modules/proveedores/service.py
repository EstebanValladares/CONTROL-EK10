"""Servicios de consulta de OC en EK10 (Aryve) y buscador de proveedores en EK9 (Sybase)."""
from __future__ import annotations

import asyncio
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import socket
import sqlite3
from typing import Any

from app.core.sqlite_store import get_sqlite_conn
from app.modules.orden_compra.service import buscar_centros_costo
from app.modules.usuarios.automation.aryve_http import AryveHttpSession, _BASE_URL

_BACKEND_DIR = Path(__file__).resolve().parents[3]
_EK9_CACHE_DB = _BACKEND_DIR / "data" / "ek9_proveedores.db"

_SYBASE_CONFIGS: dict[str, dict[str, Any]] = {
    "01": {
        "clave": "01",
        "nombre": "CONSTRUCCIONES ARYVE S.A. DE C.V.",
        "host": "10.10.202.244",
        "port": 2544,
        "conn_str": (
            "Driver={SQL Anywhere 11};"
            "EngineName=especial_v9;"
            "DatabaseName=EK_ADM01_11;"
            "CommLinks=tcpip(host=10.10.202.244:2544);"
            "UID=user_write;"
            "PWD=writaryb0904##;"
        ),
    },
    "14": {
        "clave": "14",
        "nombre": "GRUPO VELAS DIVISION CONSTRUCCION SA DE CV",
        "host": "10.10.202.244",
        "port": 2546,
        "conn_str": (
            "Driver={SQL Anywhere 11};"
            "EngineName=servicio_v9;"
            "DatabaseName=EK_ADM14_11;"
            "CommLinks=tcpip(host=10.10.202.244:2546);"
            "UID=user_write;"
            "PWD=writaryb0904##;"
        ),
    },
}


def _limpiar_texto(val: Any) -> str:
    if val is None:
        return ""
    return str(val).strip().replace("\ufffd", "Ñ")


def _sybase_alcanzable(host: str, port: int, timeout: float = 1.5) -> bool:
    try:
        sock = socket.create_connection((host, port), timeout=timeout)
        sock.close()
        return True
    except OSError:
        return False


def _serializar_oc_ek10(item: dict[str, Any]) -> dict[str, Any]:
    cc = item.get("CentroCosto") or {}
    comp = item.get("Compania") or {}
    prov = item.get("Proveedor") or {}
    tipo_doc = item.get("TipoDocumento") or item.get("TipoProceso") or {}
    estatus = item.get("Estatus") or {}
    moneda = item.get("Moneda") or item.get("MonedaBase") or {}
    solicitante = item.get("Solicitante") or {}
    comprador = item.get("Comprador") or {}

    comp_clave = _limpiar_texto(comp.get("Clave"))
    empresa_ek9 = "14" if comp_clave == "14" else ("01" if comp_clave == "01" else "")

    return {
        "id_oc": item.get("ID"),
        "folio": _limpiar_texto(item.get("Folio")),
        "fecha": _limpiar_texto(item.get("Fecha")),
        "tipo_documento": {
            "clave": _limpiar_texto(tipo_doc.get("Clave")),
            "nombre": _limpiar_texto(tipo_doc.get("Nombre")),
        },
        "estatus": {
            "clave": _limpiar_texto(estatus.get("Clave")),
            "nombre": _limpiar_texto(estatus.get("Nombre")),
        },
        "total": float(item.get("Total") or 0),
        "subtotal": float(item.get("SubTotal") or 0),
        "moneda": _limpiar_texto(moneda.get("Clave") or moneda.get("Nombre")),
        "centro_costo": {
            "id": cc.get("ID"),
            "clave": _limpiar_texto(cc.get("Clave")),
            "nombre": _limpiar_texto(cc.get("Nombre")),
        },
        "compania": {
            "id": comp.get("ID"),
            "clave": comp_clave,
            "nombre": _limpiar_texto(comp.get("Nombre")),
            "rfc": _limpiar_texto(comp.get("Rfc") or comp.get("RFC")),
        },
        "empresa_ek9_sugerida": empresa_ek9,
        "proveedor": {
            "id": prov.get("ID"),
            "clave": _limpiar_texto(prov.get("Clave")),
            "nombre": _limpiar_texto(prov.get("Nombre")),
            "nombre_completo": _limpiar_texto(prov.get("NombreCompleto") or prov.get("Nombre")),
            "rfc": _limpiar_texto(prov.get("RFC") or prov.get("Rfc")),
            "curp": _limpiar_texto(prov.get("CURP")),
            "domicilio": _limpiar_texto(prov.get("Domicilio")),
            "clave_ek9": _limpiar_texto(prov.get("ClaveEK9")),
            "email": _limpiar_texto(prov.get("EmailPrincipal")),
            "telefono": _limpiar_texto(prov.get("TelefonoPrincipal")),
        },
        "solicitante": _limpiar_texto(solicitante.get("NombreCompleto") or solicitante.get("Nombre")),
        "comprador": _limpiar_texto(comprador.get("NombreCompleto") or comprador.get("Nombre")),
    }


def _score_oc(item: dict[str, Any], oc_q: str) -> int:
    folio = _limpiar_texto(item.get("Folio")).upper()
    q = oc_q.strip().upper()
    if not q:
        return 1
    if folio == q:
        return 100
    # Quitar ceros a la izquierda tras guion (ej. EDA-00000001 vs EDA-1 o 1)
    folio_sin_ceros = folio.split("-")[-1].lstrip("0") or "0"
    q_sin_ceros = q.split("-")[-1].lstrip("0") or "0"
    if folio.endswith(f"-{q}") or folio_sin_ceros == q_sin_ceros:
        return 80
    if q in folio:
        return 50
    return 0


async def consultar_oc_ek10(
    aryve_user: str,
    aryve_pass: str,
    obra: str = "",
    oc: str = "",
    id_centro_costo: int | None = None,
) -> dict[str, Any]:
    """Consulta OCs de una obra en EK10 (Aryve) y filtra por número/folio de OC sin traer insumos."""
    obra_q = obra.strip()
    oc_q = oc.strip()
    if not id_centro_costo and not obra_q:
        raise ValueError("Debes indicar la Obra (Centro de Costo).")

    cc_seleccionado: dict[str, Any] | None = None
    if not id_centro_costo:
        ccs = await buscar_centros_costo(aryve_user, aryve_pass, obra_q)
        if not ccs:
            return {
                "ok": False,
                "mensaje": f"No se encontró ninguna obra que coincida con '{obra_q}'.",
                "oc": None,
                "coincidencias": [],
            }
        obra_upper = obra_q.upper()
        exacto = next((c for c in ccs if _limpiar_texto(c.get("Clave")).upper() == obra_upper), None)
        cc_seleccionado = exacto or ccs[0]
        id_centro_costo = int(cc_seleccionado["ID"])

    async with AryveHttpSession(aryve_user, aryve_pass) as api:
        raw = await api.post_json(
            "base/soc/OrdenesDeCompra/GetBP/GetAll/",
            {"parametros": {"IdCentroCosto": id_centro_costo}},
        )

    items = raw if isinstance(raw, list) else (raw.get("Data") if isinstance(raw, dict) else [])
    if not isinstance(items, list):
        items = []

    if oc_q:
        puntuados = []
        for it in items:
            sc = _score_oc(it, oc_q)
            if sc > 0:
                puntuados.append((sc, it))
        puntuados.sort(key=lambda x: (-x[0], -int(x[1].get("ID") or 0)))
        coincidencias = [_serializar_oc_ek10(it) for _, it in puntuados[:25]]
    else:
        ordenados = sorted(items, key=lambda x: -int(x.get("ID") or 0))
        coincidencias = [_serializar_oc_ek10(it) for it in ordenados[:25]]

    if not coincidencias:
        cc_label = _limpiar_texto(cc_seleccionado.get("Clave")) if cc_seleccionado else str(id_centro_costo)
        return {
            "ok": False,
            "mensaje": f"No se encontró la OC '{oc_q}' en la obra {cc_label}.",
            "oc": None,
            "coincidencias": [],
            "total_en_obra": len(items),
        }

    return {
        "ok": True,
        "mensaje": f"Se encontraron {len(coincidencias)} coincidencia(s).",
        "oc": coincidencias[0],
        "coincidencias": coincidencias,
        "total_en_obra": len(items),
    }


def _consultar_ek9_cache_sync(empresa_clave: str, query: str, limit: int) -> dict[str, Any]:
    if not _EK9_CACHE_DB.exists():
        return {
            "ok": False,
            "empresa": empresa_clave,
            "error": "Red Sybase EK9 no accesible y no existe caché local (ek9_proveedores.db).",
            "items": [],
        }

    q = query.strip()
    raw_tokens = [t.upper() for t in re.split(r"[\s,.;:/\-]+", q) if t.strip()]
    stop_words = {"SA", "CV", "S", "A", "C", "V", "DE", "Y", "RL", "SC", "AC"}
    tokens = [t for t in raw_tokens if len(t) >= 2 and t not in stop_words]
    if not tokens:
        tokens = [t for t in raw_tokens if t]
    top_n = max(1, min(int(limit), 100))

    where_clauses: list[str] = ["empresa = ?"]
    params: list[Any] = [empresa_clave]
    for tok in tokens:
        like_tok = f"%{tok}%"
        where_clauses.append(
            "(UPPER(nombre) LIKE ? OR UPPER(nomcorto) LIKE ? OR UPPER(rfc) LIKE ? OR numpro LIKE ?)"
        )
        params.extend([like_tok, like_tok, like_tok, like_tok])

    sql = f"""
        SELECT empresa, empresa_nombre, numpro, nombre, nomcorto, rfc, curp,
               direccion, ciudad, cp, estatus, estatus_raw, email, telefono,
               persona_fisica, id_ek10
        FROM ek9_proveedores_cache
        WHERE {' AND '.join(where_clauses)}
        ORDER BY CASE WHEN estatus_raw = 'A' THEN 0 ELSE 1 END, CAST(numpro AS INTEGER) ASC
        LIMIT ?
    """
    params.append(top_n)

    conn = sqlite3.connect(str(_EK9_CACHE_DB), timeout=10.0)
    conn.row_factory = sqlite3.Row
    try:
        rows = conn.execute(sql, tuple(params)).fetchall()
        items = [
            {
                "empresa": r["empresa"],
                "empresa_nombre": r["empresa_nombre"],
                "numpro": r["numpro"],
                "nombre": r["nombre"],
                "nomcorto": r["nomcorto"],
                "rfc": r["rfc"],
                "curp": r["curp"],
                "direccion": r["direccion"],
                "ciudad": r["ciudad"],
                "cp": r["cp"],
                "estatus": r["estatus"],
                "estatus_raw": r["estatus_raw"],
                "email": r["email"],
                "telefono": r["telefono"],
                "persona_fisica": bool(r["persona_fisica"]),
                "id_ek10": r["id_ek10"],
                "fuente": "cache",
            }
            for r in rows
        ]
        return {"ok": True, "empresa": empresa_clave, "error": "", "items": items}
    finally:
        conn.close()


def sincronizar_proveedores_ek9_cache() -> dict[str, Any]:
    """Sincroniza DBA.sp_proveedores de Sybase (01 y 14) a SQLite ek9_proveedores.db."""
    import pyodbc

    _EK9_CACHE_DB.parent.mkdir(parents=True, exist_ok=True)
    conn_sql = sqlite3.connect(str(_EK9_CACHE_DB), timeout=20.0)
    try:
        conn_sql.execute("PRAGMA journal_mode=WAL")
        conn_sql.execute(
            """
            CREATE TABLE IF NOT EXISTS ek9_proveedores_cache (
                empresa TEXT NOT NULL,
                empresa_nombre TEXT NOT NULL DEFAULT '',
                numpro TEXT NOT NULL,
                nombre TEXT NOT NULL DEFAULT '',
                nomcorto TEXT NOT NULL DEFAULT '',
                rfc TEXT NOT NULL DEFAULT '',
                curp TEXT NOT NULL DEFAULT '',
                direccion TEXT NOT NULL DEFAULT '',
                ciudad TEXT NOT NULL DEFAULT '',
                cp TEXT NOT NULL DEFAULT '',
                estatus TEXT NOT NULL DEFAULT '',
                estatus_raw TEXT NOT NULL DEFAULT '',
                email TEXT NOT NULL DEFAULT '',
                telefono TEXT NOT NULL DEFAULT '',
                persona_fisica INTEGER NOT NULL DEFAULT 0,
                id_ek10 TEXT NOT NULL DEFAULT '',
                PRIMARY KEY (empresa, numpro)
            )
            """
        )
        conn_sql.execute("CREATE INDEX IF NOT EXISTS idx_ek9_prov_nombre ON ek9_proveedores_cache(empresa, nombre)")
        conn_sql.execute("CREATE INDEX IF NOT EXISTS idx_ek9_prov_rfc ON ek9_proveedores_cache(empresa, rfc)")

        totales: dict[str, int] = {}
        for emp_clave, cfg in _SYBASE_CONFIGS.items():
            if not _sybase_alcanzable(cfg["host"], cfg["port"]):
                continue
            conn_ek = pyodbc.connect(cfg["conn_str"], timeout=15, readonly=True)
            try:
                rows = conn_ek.cursor().execute(
                    """
                    SELECT
                        CAST(numpro AS VARCHAR(30)) AS numpro,
                        COALESCE(nombre, '') AS nombre,
                        COALESCE(nomcorto, '') AS nomcorto,
                        COALESCE(rfc, '') AS rfc,
                        COALESCE(curp, '') AS curp,
                        COALESCE(direccion, '') AS direccion,
                        COALESCE(ciudad, '') AS ciudad,
                        COALESCE(cp, '') AS cp,
                        COALESCE(cancelado, '') AS cancelado,
                        COALESCE(email, '') AS email,
                        COALESCE(telefono1, '') AS telefono,
                        COALESCE(persona_fisica, '') AS persona_fisica,
                        COALESCE(CAST(Id_ek10 AS VARCHAR(30)), '') AS id_ek10
                    FROM DBA.sp_proveedores
                    """
                ).fetchall()
            finally:
                conn_ek.close()

            conn_sql.execute("DELETE FROM ek9_proveedores_cache WHERE empresa = ?", (emp_clave,))
            batch = []
            for r in rows:
                est_raw = _limpiar_texto(r[8]).upper()
                est_lbl = "Vigente" if est_raw == "A" else ("Cancelado" if est_raw == "C" else est_raw or "N/D")
                batch.append(
                    (
                        emp_clave,
                        cfg["nombre"],
                        _limpiar_texto(r[0]),
                        _limpiar_texto(r[1]),
                        _limpiar_texto(r[2]),
                        _limpiar_texto(r[3]),
                        _limpiar_texto(r[4]),
                        _limpiar_texto(r[5]),
                        _limpiar_texto(r[6]),
                        _limpiar_texto(r[7]),
                        est_lbl,
                        est_raw,
                        _limpiar_texto(r[9]),
                        _limpiar_texto(r[10]),
                        1 if _limpiar_texto(r[11]).upper() == "S" else 0,
                        _limpiar_texto(r[12]),
                    )
                )
            conn_sql.executemany(
                """
                INSERT OR REPLACE INTO ek9_proveedores_cache (
                    empresa, empresa_nombre, numpro, nombre, nomcorto, rfc, curp,
                    direccion, ciudad, cp, estatus, estatus_raw, email, telefono,
                    persona_fisica, id_ek10
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                batch,
            )
            totales[emp_clave] = len(batch)
        conn_sql.commit()
        return {"ok": True, "totales": totales}
    finally:
        conn_sql.close()


def _consultar_ek9_sybase_sync(empresa_clave: str, query: str, limit: int) -> dict[str, Any]:
    cfg = _SYBASE_CONFIGS.get(empresa_clave)
    if not cfg:
        return {"ok": False, "empresa": empresa_clave, "error": f"Empresa EK9 '{empresa_clave}' no soportada.", "items": []}

    if not _sybase_alcanzable(cfg["host"], cfg["port"]):
        return _consultar_ek9_cache_sync(empresa_clave, query, limit)

    import pyodbc

    q = query.strip()
    raw_tokens = [t.upper() for t in re.split(r"[\s,.;:/\-]+", q) if t.strip()]
    stop_words = {"SA", "CV", "S", "A", "C", "V", "DE", "Y", "RL", "SC", "AC"}
    tokens = [t for t in raw_tokens if len(t) >= 2 and t not in stop_words]
    if not tokens:
        tokens = [t for t in raw_tokens if t]
    top_n = max(1, min(int(limit), 100))

    where_clauses: list[str] = []
    params: list[Any] = []
    for tok in tokens:
        like_tok = f"%{tok}%"
        where_clauses.append(
            "(UPPER(COALESCE(nombre, '')) LIKE ? "
            "OR UPPER(COALESCE(nomcorto, '')) LIKE ? "
            "OR UPPER(COALESCE(rfc, '')) LIKE ? "
            "OR CAST(numpro AS VARCHAR(30)) LIKE ?)"
        )
        params.extend([like_tok, like_tok, like_tok, like_tok])

    where_sql = f"WHERE {' AND '.join(where_clauses)}" if where_clauses else ""
    sql = f"""
        SELECT TOP {top_n}
            CAST(numpro AS VARCHAR(30)) AS numpro,
            COALESCE(nombre, '') AS nombre,
            COALESCE(nomcorto, '') AS nomcorto,
            COALESCE(rfc, '') AS rfc,
            COALESCE(curp, '') AS curp,
            COALESCE(direccion, '') AS direccion,
            COALESCE(ciudad, '') AS ciudad,
            COALESCE(cp, '') AS cp,
            COALESCE(cancelado, '') AS cancelado,
            COALESCE(email, '') AS email,
            COALESCE(telefono1, '') AS telefono,
            COALESCE(persona_fisica, '') AS persona_fisica,
            COALESCE(CAST(Id_ek10 AS VARCHAR(30)), '') AS id_ek10
        FROM DBA.sp_proveedores
        {where_sql}
        ORDER BY
            CASE WHEN COALESCE(cancelado, '') = 'A' THEN 0 ELSE 1 END,
            numpro ASC
    """

    conn = pyodbc.connect(cfg["conn_str"], timeout=8, readonly=True)
    try:
        cur = conn.cursor()
        rows = cur.execute(sql, tuple(params)).fetchall()
        items: list[dict[str, Any]] = []
        for r in rows:
            est_raw = _limpiar_texto(r[8]).upper()
            estatus_label = "Vigente" if est_raw == "A" else ("Cancelado" if est_raw == "C" else est_raw or "N/D")
            items.append(
                {
                    "empresa": empresa_clave,
                    "empresa_nombre": cfg["nombre"],
                    "numpro": _limpiar_texto(r[0]),
                    "nombre": _limpiar_texto(r[1]),
                    "nomcorto": _limpiar_texto(r[2]),
                    "rfc": _limpiar_texto(r[3]),
                    "curp": _limpiar_texto(r[4]),
                    "direccion": _limpiar_texto(r[5]),
                    "ciudad": _limpiar_texto(r[6]),
                    "cp": _limpiar_texto(r[7]),
                    "estatus": estatus_label,
                    "estatus_raw": est_raw,
                    "email": _limpiar_texto(r[9]),
                    "telefono": _limpiar_texto(r[10]),
                    "persona_fisica": _limpiar_texto(r[11]).upper() == "S",
                    "id_ek10": _limpiar_texto(r[12]),
                }
            )
        return {"ok": True, "empresa": empresa_clave, "error": "", "items": items}
    finally:
        conn.close()


async def buscar_proveedores_ek9(
    empresa: str = "01",
    query: str = "",
    limit: int = 50,
) -> dict[str, Any]:
    """Busca proveedores en DBA.sp_proveedores de EK9 (01 Aryve, 14 Velas o AMBAS)."""
    emp = empresa.strip().upper()
    empresas = ["01", "14"] if emp == "AMBAS" else ([emp] if emp in _SYBASE_CONFIGS else ["01"])

    resultados = await asyncio.gather(
        *[asyncio.to_thread(_consultar_ek9_sybase_sync, e, query, limit) for e in empresas]
    )

    items: list[dict[str, Any]] = []
    errores: list[str] = []
    for res in resultados:
        if res["ok"]:
            items.extend(res["items"])
        elif res["error"]:
            errores.append(res["error"])

    return {
        "ok": len(items) > 0 or len(errores) == 0,
        "total": len(items),
        "items": items[:limit],
        "errores": errores,
    }


def _ensure_mapeos_table() -> None:
    with get_sqlite_conn() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS mapeos_oc_ek9 (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                obra_clave TEXT NOT NULL,
                folio_oc TEXT NOT NULL,
                compania_clave TEXT NOT NULL DEFAULT '',
                compania_nombre TEXT NOT NULL DEFAULT '',
                ek10_prov_clave TEXT NOT NULL DEFAULT '',
                ek10_prov_nombre TEXT NOT NULL DEFAULT '',
                ek10_prov_rfc TEXT NOT NULL DEFAULT '',
                ek9_empresa TEXT NOT NULL DEFAULT '',
                ek9_numpro TEXT NOT NULL,
                ek9_nombre TEXT NOT NULL DEFAULT '',
                ek9_rfc TEXT NOT NULL DEFAULT '',
                creado_por TEXT NOT NULL DEFAULT '',
                actualizado_en TEXT NOT NULL,
                UNIQUE(obra_clave, folio_oc, ek9_empresa, ek9_numpro)
            )
            """
        )
        conn.commit()


def _guardar_mapeo_sync(payload: dict[str, Any], uid: str) -> dict[str, Any]:
    _ensure_mapeos_table()
    ahora = datetime.now(timezone.utc).isoformat()
    with get_sqlite_conn() as conn:
        conn.execute(
            """
            INSERT INTO mapeos_oc_ek9 (
                obra_clave, folio_oc, compania_clave, compania_nombre,
                ek10_prov_clave, ek10_prov_nombre, ek10_prov_rfc,
                ek9_empresa, ek9_numpro, ek9_nombre, ek9_rfc,
                creado_por, actualizado_en
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(obra_clave, folio_oc, ek9_empresa, ek9_numpro)
            DO UPDATE SET
                compania_clave = excluded.compania_clave,
                compania_nombre = excluded.compania_nombre,
                ek10_prov_clave = excluded.ek10_prov_clave,
                ek10_prov_nombre = excluded.ek10_prov_nombre,
                ek10_prov_rfc = excluded.ek10_prov_rfc,
                ek9_nombre = excluded.ek9_nombre,
                ek9_rfc = excluded.ek9_rfc,
                creado_por = excluded.creado_por,
                actualizado_en = excluded.actualizado_en
            """,
            (
                _limpiar_texto(payload.get("obra_clave")),
                _limpiar_texto(payload.get("folio_oc")),
                _limpiar_texto(payload.get("compania_clave")),
                _limpiar_texto(payload.get("compania_nombre")),
                _limpiar_texto(payload.get("ek10_prov_clave")),
                _limpiar_texto(payload.get("ek10_prov_nombre")),
                _limpiar_texto(payload.get("ek10_prov_rfc")),
                _limpiar_texto(payload.get("ek9_empresa")),
                _limpiar_texto(payload.get("ek9_numpro")),
                _limpiar_texto(payload.get("ek9_nombre")),
                _limpiar_texto(payload.get("ek9_rfc")),
                uid,
                ahora,
            ),
        )
        conn.commit()
    return {
        "ok": True,
        "mensaje": f"Mapeado {payload.get('ek10_prov_clave') or payload.get('folio_oc')} → EK9 #{payload.get('ek9_numpro')}",
        "actualizado_en": ahora,
    }


async def mapear_en_aryve(
    aryve_user: str,
    aryve_pass: str,
    prov_clave: str,
    ek9_numpro: str,
    ek9_nombre: str = "",
    prov_id: int | None = None,
) -> dict[str, Any]:
    """Busca el proveedor en InterfaceConversionCatalogos (IdEntidad=21) y guarda idENK en Aryve."""
    clave_q = _limpiar_texto(prov_clave).upper()
    numpro_clean = _limpiar_texto(ek9_numpro)
    if not numpro_clean:
        raise ValueError("Falta el número de proveedor EK9 (numpro).")
    if not clave_q and not prov_id:
        raise ValueError("Falta la clave o ID del proveedor EK10.")

    async with AryveHttpSession(aryve_user, aryve_pass) as api:
        assert api.client is not None
        headers = {
            **api._headers,
            "x-ek-page-id": "InterfaceConversionCatalogos",
            "content-type": "text/plain;charset=UTF-8",
        }
        url_get = f"{_BASE_URL}/base/Kontrol/InterfaceConversionCatalogos/GetBP/GetConversionCatalogos"
        res_get = await api.client.put(
            url_get,
            content=json.dumps({"parametros": {"IdEntidad": 21}}),
            headers=headers,
        )
        if api._requiere_relogin(res_get):
            await api._login_fresco()
            headers = {
                **api._headers,
                "x-ek-page-id": "InterfaceConversionCatalogos",
                "content-type": "text/plain;charset=UTF-8",
            }
            res_get = await api.client.put(
                url_get,
                content=json.dumps({"parametros": {"IdEntidad": 21}}),
                headers=headers,
            )
        res_get.raise_for_status()
        rows = res_get.json()
        if not isinstance(rows, list):
            raise RuntimeError("Respuesta inesperada al consultar InterfaceConversionCatalogos.")

        target = None
        if prov_id:
            target = next((r for r in rows if r.get("IdEK10") == prov_id), None)
        if target is None and clave_q:
            target = next(
                (r for r in rows if _limpiar_texto(r.get("ClaveEK10")).upper() == clave_q),
                None,
            )
        if target is None:
            raise LookupError(
                f"No se encontró el proveedor '{prov_clave or prov_id}' en Mapeo Catálogos de EK10."
            )

        target["idENK"] = numpro_clean
        if ek9_nombre and not _limpiar_texto(target.get("NombreENK")):
            target["NombreENK"] = ek9_nombre.strip()
        target["Estado"] = 3

        url_save = f"{_BASE_URL}/base/kontrol/InterfaceConversionCatalogos/GetBP/SaveCatalogos/"
        res_save = await api.client.post(
            url_save,
            content=json.dumps({"items": [target]}, ensure_ascii=False),
            headers=headers,
        )
        if api._requiere_relogin(res_save):
            await api._login_fresco()
            headers = {
                **api._headers,
                "x-ek-page-id": "InterfaceConversionCatalogos",
                "content-type": "text/plain;charset=UTF-8",
            }
            res_save = await api.client.post(
                url_save,
                content=json.dumps({"items": [target]}, ensure_ascii=False),
                headers=headers,
            )
        res_save.raise_for_status()
        saved = res_save.json()
        saved_item = saved[0] if isinstance(saved, list) and saved else target

    return {
        "ok": True,
        "id_enk": _limpiar_texto(saved_item.get("idENK")) or numpro_clean,
        "clave_ek10": _limpiar_texto(saved_item.get("ClaveEK10")) or prov_clave,
        "id_mapeo": saved_item.get("ID"),
    }


async def guardar_mapeo_oc_ek9(payload: dict[str, Any], uid: str) -> dict[str, Any]:
    if not _limpiar_texto(payload.get("ek9_numpro")):
        raise ValueError("Selecciona un proveedor de EK9 (numpro) para mapear.")
    if not _limpiar_texto(payload.get("folio_oc")):
        raise ValueError("Consulta primero una OC de EK10 para mapear.")
    return await asyncio.to_thread(_guardar_mapeo_sync, payload, uid)


def _listar_mapeos_sync(limit: int = 20) -> list[dict[str, Any]]:
    _ensure_mapeos_table()
    with get_sqlite_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM mapeos_oc_ek9 ORDER BY id DESC LIMIT ?",
            (limit,),
        ).fetchall()
        return [dict(r) for r in rows]


async def listar_mapeos_oc_ek9(limit: int = 20) -> list[dict[str, Any]]:
    return await asyncio.to_thread(_listar_mapeos_sync, limit)
