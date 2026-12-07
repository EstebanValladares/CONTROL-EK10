"""Servicio de Mapeo de Lotes & Homologación EK09 vs EK10 (Sybase + Aryve HTTP)."""
import asyncio
import os
from pathlib import Path
import re
import socket
import sqlite3
import threading
import time
from typing import Any

from app.modules.usuarios.automation.aryve_http import AryveHttpSession

_BACKEND_DIR = Path(__file__).resolve().parents[3]
_DB_PATH = _BACKEND_DIR / "data" / "mapeo_lotes.db"

_SYBASE_HOST = "10.10.202.244"
_SYBASE_PORT = 2544
_SYBASE_CONN_STR = (
    "Driver={SQL Anywhere 11};"
    "EngineName=especial_v9;"
    "DatabaseName=EK_ADM01_11;"
    f"CommLinks=tcpip(host={_SYBASE_HOST}:{_SYBASE_PORT});"
    "UID=user_write;"
    "PWD=writaryb0904##;"
)

_COMPANIAS_EK10: tuple[dict[str, Any], ...] = (
    {"id_api": 1, "clave": "01", "nombre": "CONSTRUCCIONES ARYVE S.A. DE C.V."},
    {"id_api": 9, "clave": "09", "nombre": "PROMOTORA TURISTICA PUNTA BETE"},
    {"id_api": 2, "clave": "14", "nombre": "GRUPO VELAS DIVISION CONSTRUCCION SA DE CV"},
    {"id_api": 3, "clave": "19", "nombre": "VELAHOGARES SA DE CV"},
    {"id_api": 7, "clave": "20", "nombre": "CONSOLIDADORA"},
    {"id_api": 8, "clave": "30", "nombre": "PEDRO PERALES CASTILLO"},
)

_regex_ek10_clave = re.compile(r"^(?:[A-Z0-9]+)-M([A-Z0-9]+)-L([A-Z0-9]+)-N([A-Z0-9]+)", re.IGNORECASE)

# Caché O(1) en memoria para cruce instantáneo EK09 <-> EK10
_cache_lock = threading.Lock()
_cache_iniciado = False
_cache_total_ek10 = 0
_cache_by_id_enk: dict[str, dict[str, Any]] = {}
_cache_by_clave: dict[str, dict[str, Any]] = {}
_cache_by_id_ek10: dict[str, dict[str, Any]] = {}
_cache_by_cc_mza_lote_int: dict[tuple[str, str, str, str], dict[str, Any]] = {}
_cache_by_cc_mza_lote: dict[tuple[str, str, str], dict[str, Any]] = {}

_hilo_daemon: threading.Thread | None = None
_detener_daemon = False


def _sybase_disponible(timeout: float = 0.35) -> bool:
    try:
        with socket.create_connection((_SYBASE_HOST, _SYBASE_PORT), timeout=timeout):
            return True
    except Exception:
        return False


def _init_ek10_cache(forzar: bool = False) -> None:
    global _cache_iniciado, _cache_total_ek10
    if _cache_iniciado and not forzar:
        return
    with _cache_lock:
        if _cache_iniciado and not forzar:
            return

        _cache_by_id_enk.clear()
        _cache_by_clave.clear()
        _cache_by_id_ek10.clear()
        _cache_by_cc_mza_lote_int.clear()
        _cache_by_cc_mza_lote.clear()
        _cache_total_ek10 = 0

        if not _DB_PATH.exists():
            _cache_iniciado = True
            return

        try:
            conn = sqlite3.connect(str(_DB_PATH))
            conn.row_factory = sqlite3.Row
            has_table = conn.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='homologacion_ubicaciones'"
            ).fetchone()
            if not has_table:
                conn.close()
                _cache_iniciado = True
                return

            rows = conn.execute(
                """
                SELECT id_mapeo, compania_clave, compania_nombre, id_ek10, clave_ek10, nombre_ek10, id_enk, informacion_enk
                FROM homologacion_ubicaciones
                """
            ).fetchall()
            _cache_total_ek10 = len(rows)

            for r in rows:
                id_enk_str = str(r["id_enk"] or "").strip()
                id_ek10_str = str(r["id_ek10"] or "").strip()
                clave_raw = str(r["clave_ek10"] or "").strip().upper()

                m = _regex_ek10_clave.search(clave_raw)
                if m:
                    mza_val = m.group(1).lstrip("0") or "0"
                    lote_val = m.group(2).lstrip("0") or "0"
                    noint_val = m.group(3).lstrip("0") or "0"
                else:
                    mza_val = ""
                    lote_val = ""
                    noint_val = ""

                item = {
                    "id_mapeo": r["id_mapeo"],
                    "cia_cve": r["compania_clave"] or "",
                    "cia_nom": r["compania_nombre"] or "",
                    "id_ek10": r["id_ek10"],
                    "clave_ek10": clave_raw,
                    "manzana": mza_val,
                    "lote": lote_val,
                    "no_int": noint_val,
                    "nombre_ek10": r["nombre_ek10"] or "",
                    "id_enk": id_enk_str,
                    "informacion_enk": r["informacion_enk"] or "",
                }
                if id_enk_str:
                    _cache_by_id_enk[id_enk_str] = item
                if id_ek10_str:
                    _cache_by_id_ek10[id_ek10_str] = item
                if clave_raw:
                    _cache_by_clave[clave_raw] = item
                    if clave_raw.startswith("C") and len(clave_raw) > 1:
                        _cache_by_clave[clave_raw[1:]] = item

                if m:
                    cc_raw = clave_raw.split("-")[0]
                    cc_clean = cc_raw[1:] if cc_raw.startswith("C") and len(cc_raw) > 1 else cc_raw
                    for cc_k in {cc_clean, cc_raw}:
                        k_int = (cc_k, mza_val, lote_val, noint_val)
                        k_lot = (cc_k, mza_val, lote_val)
                        if k_int not in _cache_by_cc_mza_lote_int or (
                            id_enk_str and not _cache_by_cc_mza_lote_int[k_int].get("id_enk")
                        ):
                            _cache_by_cc_mza_lote_int[k_int] = item
                        if k_lot not in _cache_by_cc_mza_lote or (
                            id_enk_str and not _cache_by_cc_mza_lote[k_lot].get("id_enk")
                        ):
                            _cache_by_cc_mza_lote[k_lot] = item

            conn.close()
        except Exception as exc:
            print(f"[Mapeo] Error cargando caché EK10: {exc}")
        finally:
            _cache_iniciado = True


def generar_clave_lote(cc: Any, manzana: Any, lote: Any, no_int: Any) -> str:
    cc_str = str(cc or "").strip().upper() or "000"
    mza_raw = str(manzana or "").strip()
    if mza_raw.upper().startswith("M"):
        mza_raw = mza_raw[1:].strip()
    mza_fmt = f"M{int(mza_raw):03d}" if mza_raw.isdigit() else (f"M{mza_raw.zfill(3)}" if mza_raw else "M000")

    lote_raw = str(lote or "").strip()
    if lote_raw.upper().startswith("L"):
        lote_raw = lote_raw[1:].strip()
    lote_fmt = f"L{int(lote_raw):04d}" if lote_raw.isdigit() else (f"L{lote_raw.zfill(4)}" if lote_raw else "L0000")

    int_raw = str(no_int or "").strip()
    if int_raw.upper().startswith("N"):
        int_raw = int_raw[1:].strip()
    int_fmt = f"N{int_raw.zfill(7)}" if (int_raw and int_raw not in ("0", "-", "000", "0000")) else "N0000000"

    return f"{cc_str}-{mza_fmt}-{lote_fmt}-{int_fmt}"


def _get_connection() -> sqlite3.Connection:
    os.makedirs(_DB_PATH.parent, exist_ok=True)
    conn = sqlite3.connect(str(_DB_PATH))
    conn.row_factory = sqlite3.Row
    return conn


def obtener_resumen_sync() -> dict[str, Any]:
    _init_ek10_cache()
    if not _DB_PATH.exists():
        return {
            "ok": True,
            "total_lotes": 0,
            "total_ccs": 0,
            "total_ek10": _cache_total_ek10,
            "catalogo_ccs": [],
            "fecha_sincronizacion": "-",
            "fecha_sincronizacion_ek10": "-",
            "ek09_red_disponible": _sybase_disponible(),
        }

    conn = _get_connection()
    try:
        cur = conn.cursor()
        tot_lotes = 0
        tot_ccs = 0
        lista_ccs: list[str] = []
        fecha_sync = "-"
        fecha_sync_ek10 = "-"

        has_lotes = cur.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='lotes_mapeo'"
        ).fetchone()
        if has_lotes:
            tot_lotes, tot_ccs = cur.execute("SELECT COUNT(*), COUNT(DISTINCT cc) FROM lotes_mapeo").fetchone()
            lista_ccs = [
                r[0] for r in cur.execute("SELECT DISTINCT cc FROM lotes_mapeo WHERE cc != '' ORDER BY cc ASC").fetchall()
            ]

        has_meta = cur.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='meta'").fetchone()
        if has_meta:
            r1 = cur.execute("SELECT valor FROM meta WHERE clave = 'fecha_sincronizacion'").fetchone()
            if r1:
                fecha_sync = r1[0]
            r2 = cur.execute("SELECT valor FROM meta WHERE clave = 'fecha_sincronizacion_ek10'").fetchone()
            if r2:
                fecha_sync_ek10 = r2[0]

        return {
            "ok": True,
            "total_lotes": tot_lotes or 0,
            "total_ccs": tot_ccs or 0,
            "total_ek10": _cache_total_ek10,
            "catalogo_ccs": lista_ccs,
            "fecha_sincronizacion": fecha_sync,
            "fecha_sincronizacion_ek10": fecha_sync_ek10,
            "ek09_red_disponible": _sybase_disponible(),
        }
    finally:
        conn.close()


def consultar_lotes_sync(
    cc: str = "",
    manzana: str = "",
    lote: str = "",
    no_int: str = "",
    id_lote_ek: str = "",
    busqueda: str = "",
    limite: int = 50,
    offset: int = 0,
) -> dict[str, Any]:
    _init_ek10_cache()
    if not _DB_PATH.exists():
        return {"ok": True, "total": 0, "registros": []}

    conn = _get_connection()
    try:
        cur = conn.cursor()
        has_lotes = cur.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='lotes_mapeo'"
        ).fetchone()
        if not has_lotes:
            return {"ok": True, "total": 0, "registros": []}

        clauses: list[str] = []
        params: list[Any] = []

        if cc.strip() and cc.strip().upper() != "TODOS":
            clauses.append("cc = ?")
            params.append(cc.strip().upper())
        if manzana.strip():
            clauses.append("manzana = ?")
            params.append(manzana.strip())
        if lote.strip():
            clauses.append("lote = ?")
            params.append(lote.strip())
        if no_int.strip():
            clauses.append("no_int = ?")
            params.append(no_int.strip())

        if id_lote_ek.strip():
            val_id = id_lote_ek.strip()
            id_sub = ["CAST(id_lote_ek AS TEXT) LIKE ?"]
            id_params: list[Any] = [f"%{val_id}%"]
            if val_id in _cache_by_id_ek10:
                matched = _cache_by_id_ek10[val_id]
                if matched.get("id_enk"):
                    id_sub.append("CAST(id_lote_ek AS TEXT) = ?")
                    id_params.append(matched["id_enk"])
                if matched.get("clave_ek10"):
                    id_sub.append("clave_lote LIKE ?")
                    id_params.append(f"%{matched['clave_ek10']}%")
                    if matched["clave_ek10"].startswith("C"):
                        id_sub.append("clave_lote LIKE ?")
                        id_params.append(f"%{matched['clave_ek10'][1:]}%")
            clauses.append(f"({' OR '.join(id_sub)})")
            params.extend(id_params)

        if busqueda.strip():
            q_raw = busqueda.strip()
            q = f"%{q_raw}%"
            sub_b = [
                "cc LIKE ?",
                "clave_lote LIKE ?",
                "CAST(id_lote_ek AS TEXT) LIKE ?",
                "lote LIKE ?",
                "manzana LIKE ?",
                "no_int LIKE ?",
                "calle LIKE ?",
                "fraccionamiento LIKE ?",
                "modelo_vivienda LIKE ?",
            ]
            b_params: list[Any] = [q] * len(sub_b)
            q_up = q_raw.upper()
            ids_match: list[str] = []
            for cve, it in _cache_by_clave.items():
                if (
                    q_up in cve
                    or q_up in it.get("nombre_ek10", "").upper()
                    or q_up in it.get("informacion_enk", "").upper()
                ):
                    if it.get("id_enk"):
                        ids_match.append(it["id_enk"])
                    if len(ids_match) >= 100:
                        break
            if ids_match:
                ph = ",".join(["?"] * len(ids_match))
                sub_b.append(f"CAST(id_lote_ek AS TEXT) IN ({ph})")
                b_params.extend(ids_match)

            clauses.append(f"({' OR '.join(sub_b)})")
            params.extend(b_params)

        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        total_filtrados = cur.execute(f"SELECT COUNT(*) FROM lotes_mapeo {where_sql}", params).fetchone()[0]

        query_sql = f"""
            SELECT cc, id_lote_ek, id_lote, no_int, lote, manzana,
                   calle, cve_fracc, fraccionamiento, modelo_vivienda, estatus, clave_lote
            FROM lotes_mapeo
            {where_sql}
            ORDER BY (CASE WHEN cc IS NULL OR TRIM(cc) = '' THEN 1 ELSE 0 END) ASC,
                     cc ASC, CAST(manzana AS INTEGER) ASC, manzana ASC, CAST(lote AS INTEGER) ASC, lote ASC
            LIMIT ? OFFSET ?
        """
        rows = cur.execute(query_sql, [*params, max(1, min(limite, 500)), max(offset, 0)]).fetchall()

        resultado: list[dict[str, Any]] = []
        for r in rows:
            id_ek_str = str(r["id_lote_ek"] or "").strip()
            cve_lote = r["clave_lote"] or generar_clave_lote(r["cc"], r["manzana"], r["lote"], r["no_int"])
            cve_upper = cve_lote.strip().upper()
            cc_clean = str(r["cc"] or "").strip().upper()
            mza_clean = str(r["manzana"] or "").strip().lstrip("0") or "0"
            lote_clean = str(r["lote"] or "").strip().lstrip("0") or "0"
            noint_clean = str(r["no_int"] or "").strip().lstrip("0") or "0"

            ek10 = (
                _cache_by_id_enk.get(id_ek_str)
                or _cache_by_clave.get(cve_upper)
                or _cache_by_clave.get(f"C{cve_upper}")
                or _cache_by_cc_mza_lote_int.get((cc_clean, mza_clean, lote_clean, noint_clean))
                or _cache_by_cc_mza_lote.get((cc_clean, mza_clean, lote_clean))
            )
            homologado = bool(ek10)
            coincide_id = bool(ek10 and ek10.get("id_enk") and str(ek10["id_enk"]).strip() == id_ek_str)

            resultado.append(
                {
                    "cc": r["cc"] or "",
                    "manzana": r["manzana"] or "",
                    "lote": r["lote"] or "",
                    "no_int": r["no_int"] or "",
                    "id_lote_ek": r["id_lote_ek"],
                    "clave_lote": cve_lote,
                    "calle": r["calle"] or "",
                    "fraccionamiento": r["fraccionamiento"] or "",
                    "modelo": r["modelo_vivienda"] or "",
                    "estatus": r["estatus"] or "",
                    "ek10_id": ek10["id_ek10"] if ek10 else None,
                    "ek10_id_enk": ek10.get("id_enk", "") if ek10 else "",
                    "ek10_clave": ek10["clave_ek10"] if ek10 else "",
                    "ek10_manzana": ek10["manzana"] if ek10 else "",
                    "ek10_lote": ek10["lote"] if ek10 else "",
                    "ek10_no_int": ek10["no_int"] if ek10 else "",
                    "ek10_info_enk": ek10["informacion_enk"] if ek10 else "",
                    "ek10_homologado": homologado,
                    "ek10_coincide_id": coincide_id,
                }
            )

        return {
            "ok": True,
            "total": total_filtrados,
            "limite": limite,
            "offset": offset,
            "registros": resultado,
        }
    finally:
        conn.close()


def _sincronizar_ek09_sybase_sync(solo_si_cambia: bool = False) -> dict[str, Any]:
    """Sincroniza la fuente EK09 (Sybase SQL Anywhere 10.10.202.244:2544) si es accesible en red."""
    if not _sybase_disponible():
        return {"ok": False, "omitido": True, "mensaje": "Red Sybase EK09 no accesible desde este entorno."}
    try:
        import pyodbc

        conn_ek = pyodbc.connect(_SYBASE_CONN_STR, timeout=10, readonly=True)
        cur_ek = conn_ek.cursor()
        if solo_si_cambia and _DB_PATH.exists():
            remoto = cur_ek.execute(
                """
                SELECT
                    (SELECT COUNT(*) FROM DBA.sm_fraccionamiento_lote) +
                    (SELECT COUNT(*) FROM DBA.su_lotes su LEFT JOIN DBA.sm_fraccionamiento_lote sm ON su.lote_id = sm.lote_id WHERE sm.lote_id IS NULL)
                """
            ).fetchone()[0]
            conn_loc_chk = _get_connection()
            local = conn_loc_chk.execute("SELECT COUNT(*) FROM lotes_mapeo").fetchone()[0]
            conn_loc_chk.close()
            if remoto == local:
                conn_ek.close()
                return {"ok": True, "sin_cambios": True, "total_lotes": local}

        rows = cur_ek.execute(
            """
            SELECT
                l.obra AS cc,
                CAST(l.lote_id AS BIGINT) AS id_lote_ek,
                COALESCE(l.lote_id_sun, 0) AS id_lote,
                COALESCE(l.id_num_interior, '') AS no_int,
                COALESCE(l.id_num_lote, '') AS lote,
                COALESCE(l.id_num_mza, '') AS manzana,
                COALESCE(l.dir_casa, '') AS calle,
                COALESCE(f.id_cve_fracc, '') AS cve_fracc,
                COALESCE(f.nom_fracc, '') AS fraccionamiento,
                COALESCE(p.nom_tipocasa, '') AS modelo_vivienda,
                COALESCE(l.cant_superficie, 0) AS mts_terreno,
                COALESCE(l.cant_mts_excedente, 0) AS mts_exced,
                COALESCE(l.status_lote, '') AS estatus
            FROM DBA.sm_fraccionamiento_lote l
            LEFT JOIN DBA.sm_fraccionamiento f ON l.id_cve_fracc = f.id_cve_fracc
            LEFT JOIN DBA.sm_prototipo p ON l.id_num_tipocasa = p.id_num_tipocasa
            UNION ALL
            SELECT
                su.obra AS cc,
                CAST(su.lote_id AS BIGINT) AS id_lote_ek,
                0 AS id_lote,
                COALESCE(su.interior, '') AS no_int,
                CAST(su.lote AS VARCHAR) AS lote,
                CAST(su.manzana AS VARCHAR) AS manzana,
                '' AS calle,
                '' AS cve_fracc,
                'OBRA / SUBCONTRATO' AS fraccionamiento,
                COALESCE(p.nom_tipocasa, '') AS modelo_vivienda,
                0.0 AS mts_terreno,
                0.0 AS mts_exced,
                'Obra' AS estatus
            FROM DBA.su_lotes su
            LEFT JOIN DBA.sm_fraccionamiento_lote sm ON su.lote_id = sm.lote_id
            LEFT JOIN DBA.sm_prototipo p ON su.id_num_tipocasa_smc = p.id_num_tipocasa
            WHERE sm.lote_id IS NULL
            ORDER BY 1 ASC, 6 ASC, 5 ASC
            """
        ).fetchall()
        conn_ek.close()

        conn_local = _get_connection()
        cur_local = conn_local.cursor()
        cur_local.execute("DROP TABLE IF EXISTS lotes_mapeo")
        cur_local.execute(
            """
            CREATE TABLE lotes_mapeo (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                cc TEXT NOT NULL,
                id_lote_ek INTEGER NOT NULL,
                id_lote INTEGER,
                no_int TEXT,
                lote TEXT,
                manzana TEXT,
                calle TEXT,
                cve_fracc TEXT,
                fraccionamiento TEXT,
                modelo_vivienda TEXT,
                mts_terreno REAL,
                mts_exced REAL,
                estatus TEXT,
                clave_lote TEXT
            )
            """
        )
        cur_local.execute("CREATE INDEX IF NOT EXISTS idx_mapeo_cc ON lotes_mapeo(cc)")
        cur_local.execute("CREATE INDEX IF NOT EXISTS idx_mapeo_ek ON lotes_mapeo(id_lote_ek)")
        cur_local.execute("CREATE INDEX IF NOT EXISTS idx_mapeo_mza_lote ON lotes_mapeo(cc, manzana, lote)")
        cur_local.execute("CREATE INDEX IF NOT EXISTS idx_mapeo_clave_lote ON lotes_mapeo(clave_lote)")

        insert_data = [
            (
                str(r[0] or "").strip().upper(),
                int(r[1] or 0),
                int(r[2] or 0),
                str(r[3] or "").strip(),
                str(r[4] or "").strip(),
                str(r[5] or "").strip(),
                str(r[6] or "").strip(),
                str(r[7] or "").strip(),
                str(r[8] or "").strip(),
                str(r[9] or "").strip(),
                float(r[10] or 0),
                float(r[11] or 0),
                str(r[12] or "").strip(),
                generar_clave_lote(r[0], r[5], r[4], r[3]),
            )
            for r in rows
        ]
        cur_local.executemany(
            """
            INSERT INTO lotes_mapeo (
                cc, id_lote_ek, id_lote, no_int, lote, manzana, calle,
                cve_fracc, fraccionamiento, modelo_vivienda, mts_terreno, mts_exced, estatus, clave_lote
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            insert_data,
        )
        fecha_now = time.strftime("%Y-%m-%d %H:%M:%S")
        cur_local.execute("CREATE TABLE IF NOT EXISTS meta (clave TEXT PRIMARY KEY, valor TEXT)")
        cur_local.execute("INSERT OR REPLACE INTO meta VALUES ('total_lotes', ?)", (str(len(rows)),))
        cur_local.execute("INSERT OR REPLACE INTO meta VALUES ('fecha_sincronizacion', ?)", (fecha_now,))
        conn_local.commit()
        conn_local.close()
        return {"ok": True, "total_lotes": len(rows), "fecha": fecha_now}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


async def sincronizar_ek10_http(
    aryve_user: str = "",
    aryve_pass: str = "",
    solo_si_cambia: bool = False,
) -> dict[str, Any]:
    """Sincroniza la fuente EK10 Cloud (homologacion_ubicaciones) 100% vía HTTP sin navegador."""
    enk_info_prev: dict[str, str] = {}
    if _DB_PATH.exists():
        try:
            conn_prev = _get_connection()
            has_t = conn_prev.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='homologacion_ubicaciones'"
            ).fetchone()
            if has_t:
                for r in conn_prev.execute(
                    "SELECT id_enk, informacion_enk FROM homologacion_ubicaciones WHERE id_enk IS NOT NULL AND informacion_enk != ''"
                ).fetchall():
                    enk_info_prev[str(r[0]).strip()] = str(r[1])
            conn_prev.close()
        except Exception:
            pass

    # Si Sybase está accesible, complementar WBS desde kv10Sync_ubicaciones
    if _sybase_disponible():
        try:
            import pyodbc

            conn_ek = pyodbc.connect(_SYBASE_CONN_STR, timeout=8, readonly=True)
            for r in conn_ek.execute("SELECT ENKid, ENKclave FROM DBA.kv10Sync_ubicaciones").fetchall():
                if r[0] is not None and r[1]:
                    enk_info_prev[str(r[0]).strip()] = str(r[1])
            conn_ek.close()
        except Exception:
            pass

    registros: list[tuple[Any, ...]] = []
    async with AryveHttpSession(aryve_user, aryve_pass) as api:
        tareas = [
            api.put_json(
                "base/Kontrol/InterfaceConversionCatalogos/GetBP/GetConversionCatalogos",
                {"parametros": {"IdEntidad": 4, "IdCompania": cia["id_api"]}},
            )
            for cia in _COMPANIAS_EK10
        ]
        respuestas = await asyncio.gather(*tareas, return_exceptions=True)

    for cia, resp in zip(_COMPANIAS_EK10, respuestas):
        if isinstance(resp, Exception) or not isinstance(resp, list):
            continue
        for item in resp:
            id_enk_raw = item.get("idENK")
            id_enk = (
                str(id_enk_raw).strip()
                if id_enk_raw is not None and str(id_enk_raw).strip() not in ("", "None", "0")
                else None
            )
            info_enk = ""
            if id_enk:
                info_enk = (
                    enk_info_prev.get(id_enk)
                    or str(item.get("NombreENK") or item.get("ClaveENK") or "")
                )
            registros.append(
                (
                    item.get("ID"),
                    cia["clave"],
                    cia["nombre"],
                    item.get("IdEK10"),
                    str(item.get("ClaveEK10") or "").strip(),
                    str(item.get("NombreEK10") or "").strip(),
                    id_enk,
                    info_enk,
                    str(item.get("Version") or ""),
                )
            )

    if not registros:
        return {"ok": False, "error": "No se recibieron registros de ubicaciones EK10 desde Aryve."}

    if solo_si_cambia and _cache_total_ek10 == len(registros):
        return {"ok": True, "sin_cambios": True, "total_ek10": len(registros)}

    conn = _get_connection()
    try:
        cur = conn.cursor()
        cur.execute("DROP TABLE IF EXISTS homologacion_ubicaciones")
        cur.execute(
            """
            CREATE TABLE homologacion_ubicaciones (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                id_mapeo INTEGER,
                compania_clave TEXT,
                compania_nombre TEXT,
                id_ek10 INTEGER,
                clave_ek10 TEXT,
                nombre_ek10 TEXT,
                id_enk TEXT,
                informacion_enk TEXT,
                version TEXT
            )
            """
        )
        cur.execute("CREATE INDEX IF NOT EXISTS idx_id_ek10 ON homologacion_ubicaciones(id_ek10)")
        cur.execute("CREATE INDEX IF NOT EXISTS idx_clave_ek10 ON homologacion_ubicaciones(clave_ek10)")
        cur.execute("CREATE INDEX IF NOT EXISTS idx_id_enk ON homologacion_ubicaciones(id_enk)")
        cur.executemany(
            """
            INSERT INTO homologacion_ubicaciones (
                id_mapeo, compania_clave, compania_nombre, id_ek10, clave_ek10, nombre_ek10, id_enk, informacion_enk, version
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            registros,
        )
        fecha_now = time.strftime("%Y-%m-%d %H:%M:%S")
        cur.execute("CREATE TABLE IF NOT EXISTS meta (clave TEXT PRIMARY KEY, valor TEXT)")
        cur.execute("INSERT OR REPLACE INTO meta VALUES ('fecha_sincronizacion_ek10', ?)", (fecha_now,))
        conn.commit()
    finally:
        conn.close()

    _init_ek10_cache(forzar=True)
    return {"ok": True, "total_ek10": len(registros), "fecha": fecha_now}


async def sincronizar_ambas_fuentes(
    aryve_user: str = "",
    aryve_pass: str = "",
    solo_si_cambia: bool = False,
) -> dict[str, Any]:
    """Sincroniza EK10 Cloud (HTTP) y EK09 Sybase (si hay acceso a red interna)."""
    res_ek10, res_ek09 = await asyncio.gather(
        sincronizar_ek10_http(aryve_user, aryve_pass, solo_si_cambia=solo_si_cambia),
        asyncio.to_thread(_sincronizar_ek09_sybase_sync, solo_si_cambia),
        return_exceptions=True,
    )
    if isinstance(res_ek10, Exception):
        res_ek10 = {"ok": False, "error": str(res_ek10)}
    if isinstance(res_ek09, Exception):
        res_ek09 = {"ok": False, "error": str(res_ek09)}

    partes: list[str] = []
    if res_ek10.get("ok"):
        partes.append(f"EK10: {res_ek10.get('total_ek10', 0):,} claves")
    if res_ek09.get("ok"):
        partes.append(f"EK09: {res_ek09.get('total_lotes', 0):,} lotes")
    elif res_ek09.get("omitido"):
        partes.append("EK09: usando caché local (Sybase fuera de red)")

    ok_general = bool(res_ek10.get("ok") or res_ek09.get("ok"))
    return {
        "ok": ok_general,
        "mensaje": " · ".join(partes) if partes else "No se pudo sincronizar ninguna fuente.",
        "ek10": res_ek10,
        "ek09": res_ek09,
    }


def iniciar_demonio_mapeo(intervalo_minutos: int = 30) -> None:
    """Revisa periódicamente cambios en EK09 (Sybase) y EK10 (HTTP) sin bloquear la API."""
    global _hilo_daemon, _detener_daemon
    if _hilo_daemon is not None and _hilo_daemon.is_alive():
        return

    def _bucle() -> None:
        while not _detener_daemon:
            time.sleep(intervalo_minutos * 60)
            if _detener_daemon:
                break
            try:
                asyncio.run(sincronizar_ambas_fuentes(solo_si_cambia=True))
            except Exception as exc:
                print(f"[DaemonMapeo] Aviso: {exc}")

    _detener_daemon = False
    _hilo_daemon = threading.Thread(target=_bucle, name="DemonioMapeoEK10", daemon=True)
    _hilo_daemon.start()
