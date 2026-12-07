"""Servicio de Escalatoria de Precios & Obras (Enkontrol / Aryve SOC) para EK10."""
from collections import defaultdict
from datetime import date
import os
from pathlib import Path
import re
import sqlite3
import threading
import time
from typing import Any

import httpx

from app.core.aryve_client import get_aryve_credentials

_BACKEND_DIR = Path(__file__).resolve().parents[3]
_DB_PATH = _BACKEND_DIR / "data" / "escalatorias.db"
_ARYVE_BASE = "https://suite.ekloud.net:1445/Aryve"

_lock_sync = threading.Lock()
_sincronizando_ahora = False

_MESES_ES = (
    "",
    "Enero",
    "Febrero",
    "Marzo",
    "Abril",
    "Mayo",
    "Junio",
    "Julio",
    "Agosto",
    "Septiembre",
    "Octubre",
    "Noviembre",
    "Diciembre",
)


def _get_connection() -> sqlite3.Connection:
    os.makedirs(_DB_PATH.parent, exist_ok=True)
    conn = sqlite3.connect(str(_DB_PATH))
    conn.row_factory = sqlite3.Row
    _ensure_schema(conn)
    return conn


def _ensure_schema(conn: sqlite3.Connection) -> None:
    cur = conn.cursor()
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS escalatorias (
            id INTEGER PRIMARY KEY,
            clave TEXT NOT NULL,
            nombre TEXT,
            estatus TEXT,
            estatus_desc TEXT,
            creado TEXT,
            creado_por TEXT,
            modificado TEXT,
            modificado_por TEXT,
            fecha_autorizacion TEXT,
            numero_insumos INTEGER DEFAULT 0,
            cc_codigo TEXT,
            cc_nombre TEXT,
            plantilla TEXT,
            raw_json TEXT
        )
        """
    )
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS escalatoria_obras (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            id_escalatoria INTEGER,
            proyecto TEXT,
            centro_costo TEXT,
            obra TEXT,
            id_obra INTEGER
        )
        """
    )
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS escalatoria_insumos (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            id_escalatoria INTEGER,
            escalatoria_clave TEXT,
            id_insumo INTEGER,
            clave TEXT,
            nombre TEXT,
            precio REAL DEFAULT 0,
            precio_ppto REAL DEFAULT 0,
            precio_anterior REAL,
            moneda TEXT,
            id_obra INTEGER,
            obra_clave TEXT,
            obra_nombre TEXT,
            centro_costo TEXT,
            proyecto TEXT
        )
        """
    )
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS escalatoria_meta (
            clave TEXT PRIMARY KEY,
            valor TEXT,
            fecha TEXT
        )
        """
    )
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS escalatoria_peticiones_oc (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            orden_compra TEXT NOT NULL,
            cc_obra TEXT NOT NULL,
            insumo_codigo TEXT NOT NULL,
            material_nombre TEXT NOT NULL,
            precio_actual REAL DEFAULT 0.0,
            precio_solicitado REAL DEFAULT 0.0,
            precio_escalatoria_2 REAL,
            unidad_medida TEXT DEFAULT 'PZA',
            iva REAL DEFAULT 16.0,
            id_escalatoria INTEGER,
            clave_escalatoria TEXT,
            fecha TEXT,
            UNIQUE(orden_compra, insumo_codigo, id_escalatoria)
        )
        """
    )
    conn.commit()


def _calcular_vigencia_mes(item: dict[str, Any]) -> dict[str, Any]:
    """Determina si una escalatoria supera 1 mes de antigüedad o pertenece a un mes cerrado."""
    fecha_raw = item.get("fecha_autorizacion") or item.get("creado") or ""
    hoy = date.today()

    es_mes_cerrado = False
    motivo_cierre = "Vigente (Mes en curso)"
    mes_nombre = ""
    dias_antiguedad = 0

    if fecha_raw:
        try:
            f_str = str(fecha_raw).split("T")[0].split(" ")[0].strip()
            partes = f_str.split("-")
            if len(partes) == 3:
                y, m, d = int(partes[0]), int(partes[1]), int(partes[2])
                fecha_obj = date(y, m, d)
                dias_antiguedad = (hoy - fecha_obj).days
                mes_nombre = f"{_MESES_ES[m]} {y}" if 1 <= m <= 12 else f"{m}/{y}"
                if y < hoy.year or (y == hoy.year and m < hoy.month) or dias_antiguedad > 31:
                    es_mes_cerrado = True
                    motivo_cierre = f"Mes cerrado ({mes_nombre})"
                else:
                    motivo_cierre = f"Vigente ({mes_nombre})"
        except Exception:
            pass

    item["es_mes_cerrado"] = es_mes_cerrado
    item["motivo_cierre"] = motivo_cierre
    item["mes_nombre"] = mes_nombre
    item["dias_antiguedad"] = max(0, dias_antiguedad)
    return item


def _login_aryve_sync(aryve_user: str = "", aryve_pass: str = "") -> httpx.Client | None:
    if not aryve_user or not aryve_pass:
        aryve_user, aryve_pass = get_aryve_credentials()
    if not aryve_user or not aryve_pass:
        return None
    headers = {"User-Agent": "Mozilla/5.0", "Referer": f"{_ARYVE_BASE}/"}
    client = httpx.Client(verify=False, timeout=20.0, follow_redirects=True)
    try:
        res = client.post(
            f"{_ARYVE_BASE}/kontrol/login/validate",
            data={"username": aryve_user, "password": aryve_pass, "returnUrl": "", "msj": ""},
            headers=headers,
        )
        if res.status_code == 200 and ".AspNet.ApplicationCookie" in client.cookies:
            return client
    except Exception:
        pass
    client.close()
    return None


def _cargar_insumos_detallados_sync(
    id_escalatoria: int,
    conn: sqlite3.Connection,
    aryve_user: str = "",
    aryve_pass: str = "",
) -> None:
    client = _login_aryve_sync(aryve_user, aryve_pass)
    if not client:
        return
    headers = {"User-Agent": "Mozilla/5.0", "Referer": f"{_ARYVE_BASE}/"}
    url = f"{_ARYVE_BASE}/base/soc/SOCEscalatoriaPrecios/Get/GetInsumosEscalatoria/?id={id_escalatoria}"
    try:
        res = client.get(url, headers=headers)
        if res.status_code != 200:
            return
        data = res.json()
        if not isinstance(data, list) or not data:
            return
        cur = conn.cursor()
        cur.execute("SELECT clave FROM escalatorias WHERE id = ?", (id_escalatoria,))
        row_esc = cur.fetchone()
        esc_clave = row_esc[0] if row_esc else f"ESC-{id_escalatoria}"

        for it in data:
            esc_id_item = it.get("IdEscalatoria")
            if esc_id_item is not None and esc_id_item != id_escalatoria:
                continue
            ins_obj = it.get("Insumo") or {}
            clave = str(ins_obj.get("Clave") or it.get("Clave") or "").strip()
            nombre = str(ins_obj.get("Nombre") or it.get("Nombre") or "").strip()
            id_insumo = it.get("IdInsumo") or ins_obj.get("ID")
            precio = float(it.get("PrecioMoneda") or it.get("Precio") or 0.0)
            precio_ppto = float(it.get("PrecioPresupuesto") or 0.0)
            precio_ant = float(it["PrecioAnterior"]) if it.get("PrecioAnterior") is not None else None
            moneda_obj = it.get("Moneda") or {}
            moneda = moneda_obj.get("MoneySymbol") or moneda_obj.get("Clave") or "MXN"
            obr_obj = it.get("Obra") or {}
            id_obra = it.get("IdObra") or obr_obj.get("ID")
            obr_cve = str(obr_obj.get("Clave") or "")
            obr_nom = str(obr_obj.get("Nombre") or "")
            cc_obj = it.get("CentroCostos") or {}
            cc_nom = str(cc_obj.get("Nombre") or cc_obj.get("Clave") or "")
            proy_obj = it.get("Proyecto") or {}
            proy_nom = str(proy_obj.get("Nombre") or proy_obj.get("Clave") or "")

            cur.execute(
                """
                INSERT INTO escalatoria_insumos (
                    id_escalatoria, escalatoria_clave, id_insumo, clave, nombre,
                    precio, precio_ppto, precio_anterior, moneda,
                    id_obra, obra_clave, obra_nombre, centro_costo, proyecto
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    id_escalatoria,
                    esc_clave,
                    id_insumo,
                    clave,
                    nombre,
                    precio,
                    precio_ppto,
                    precio_ant,
                    moneda,
                    id_obra,
                    obr_cve,
                    obr_nom,
                    cc_nom,
                    proy_nom,
                ),
            )
        conn.commit()
    except Exception:
        pass
    finally:
        client.close()


def obtener_resumen_sync() -> dict[str, Any]:
    conn = _get_connection()
    try:
        cur = conn.cursor()
        cur.execute("SELECT COUNT(*) FROM escalatorias")
        total = cur.fetchone()[0]
        cur.execute(
            "SELECT COUNT(*) FROM escalatorias WHERE UPPER(estatus) = 'AUT' OR UPPER(estatus_desc) LIKE '%AUTORIZAD%'"
        )
        autorizadas = cur.fetchone()[0]
        cur.execute("SELECT COUNT(DISTINCT obra) FROM escalatoria_obras WHERE obra IS NOT NULL AND obra != ''")
        obras_vinculadas = cur.fetchone()[0]
        cur.execute("SELECT valor, fecha FROM escalatoria_meta WHERE clave = 'ultima_sincronizacion'")
        row_meta = cur.fetchone()
        return {
            "total_escalatorias": total,
            "autorizadas": autorizadas,
            "obras_vinculadas": obras_vinculadas,
            "ultima_sincronizacion": row_meta["fecha"] if row_meta else None,
            "sincronizando": _sincronizando_ahora,
        }
    finally:
        conn.close()


def consultar_tabla_insumos_sync(
    obra: str = "",
    folio_oc: str = "",
    ver_todo: bool = False,
    limite: int = 100,
    aryve_user: str = "",
    aryve_pass: str = "",
) -> dict[str, Any]:
    """Consulta escalatorias agrupadas por Folio OC / Obra (sin filtro de insumo)."""
    obra_candidata = (obra or "").strip().upper()
    folio_term = (folio_oc or "").strip().upper()

    m_oc = None
    folio_num = ""
    if folio_term:
        m_oc = re.match(r"^([A-Z0-9]+(?:[\s\-_]+[A-Z0-9]+)?)[\s\-_/#]+0*(\d+)$", folio_term)
        if m_oc:
            pre_obra = m_oc.group(1).strip()
            folio_num = m_oc.group(2)
            if pre_obra not in ("OC", "ORDEN", "FOLIO", "COMPRA", "ORDENDECOMPRA") and not obra_candidata:
                obra_candidata = pre_obra

    conn = _get_connection()
    try:
        cur = conn.cursor()
        pet_where: list[str] = []
        pet_params: list[Any] = []

        if folio_term:
            if m_oc and obra_candidata:
                pet_where.append("(orden_compra LIKE ? OR (orden_compra LIKE ? AND cc_obra LIKE ?))")
                pet_params.extend([f"%{folio_term}%", f"%{folio_num}", f"%{obra_candidata}%"])
            else:
                m_num = re.search(r"(\d+)$", folio_term)
                f_num = m_num.group(1).lstrip("0") if m_num else ""
                if f_num and len(folio_term) <= 5:
                    pet_where.append("(orden_compra LIKE ? OR orden_compra LIKE ?)")
                    pet_params.extend([f"%{folio_term}%", f"%{f_num}"])
                else:
                    pet_where.append("orden_compra LIKE ?")
                    pet_params.append(f"%{folio_term}%")
        elif obra_candidata:
            pet_where.append("(cc_obra LIKE ? OR orden_compra LIKE ?)")
            pet_params.extend([f"%{obra_candidata}%", f"%{obra_candidata}%"])

        where_sql = ("WHERE " + " AND ".join(pet_where)) if pet_where else ""
        cur.execute(
            f"""
            SELECT id, orden_compra, cc_obra, insumo_codigo, material_nombre,
                   precio_actual, precio_solicitado, precio_escalatoria_2,
                   unidad_medida, iva, id_escalatoria, clave_escalatoria, fecha
            FROM escalatoria_peticiones_oc
            {where_sql}
            ORDER BY orden_compra ASC, id ASC
            """,
            pet_params,
        )
        peticiones_db = [dict(r) for r in cur.fetchall()]

        grupos_oc: list[dict[str, Any]] = []
        total_insumos = 0

        if peticiones_db:
            oc_dict: dict[str, list[dict[str, Any]]] = defaultdict(list)
            for p in peticiones_db:
                oc_dict[p["orden_compra"]].append(p)

            for oc_folio, p_list in oc_dict.items():
                first = p_list[0]
                temp_esc = _calcular_vigencia_mes({"fecha_autorizacion": first.get("fecha") or ""})
                insumos_list = []
                for idx, item in enumerate(p_list, 1):
                    insumos_list.append(
                        {
                            "id": f"{oc_folio}_{item['insumo_codigo']}_{idx}",
                            "codigo": item["insumo_codigo"],
                            "nombre": item["material_nombre"],
                            "original": float(item.get("precio_actual") or 0.0),
                            "escalatoria_1": float(item.get("precio_solicitado") or 0.0),
                            "escalatoria_2": (
                                float(item["precio_escalatoria_2"])
                                if item.get("precio_escalatoria_2") is not None
                                else None
                            ),
                            "moneda": "MXN",
                        }
                    )
                total_insumos += len(insumos_list)
                grupos_oc.append(
                    {
                        "orden_compra": oc_folio,
                        "obra": first.get("cc_obra") or obra_candidata or "General",
                        "clave_escalatoria": first.get("clave_escalatoria") or oc_folio,
                        "id_escalatoria": first.get("id_escalatoria") or 0,
                        "es_mes_cerrado": temp_esc.get("es_mes_cerrado", False),
                        "motivo_cierre": temp_esc.get("motivo_cierre", ""),
                        "fecha_autorizacion": first.get("fecha"),
                        "insumos": insumos_list,
                    }
                )

        if not grupos_oc:
            where_esc: list[str] = []
            params_esc: list[Any] = []

            if obra_candidata:
                o_term = f"%{obra_candidata}%"
                where_esc.append(
                    """
                    (
                        e.clave LIKE ?
                        OR e.id IN (
                            SELECT DISTINCT id_escalatoria FROM escalatoria_obras
                            WHERE obra LIKE ? OR centro_costo LIKE ? OR proyecto LIKE ?
                        )
                        OR e.id IN (
                            SELECT DISTINCT id_escalatoria FROM escalatoria_insumos
                            WHERE obra_clave LIKE ? OR centro_costo LIKE ?
                        )
                    )
                    """
                )
                params_esc.extend([o_term, o_term, o_term, o_term, o_term, o_term])

            if folio_term and not m_oc:
                f_like = f"%{folio_term}%"
                where_esc.append("(e.clave LIKE ? OR e.nombre LIKE ?)")
                params_esc.extend([f_like, f_like])

            where_esc_sql = ("WHERE " + " AND ".join(where_esc)) if where_esc else ""
            cur.execute(
                f"""
                SELECT DISTINCT e.id, e.clave, e.nombre, e.estatus, e.estatus_desc, e.fecha_autorizacion
                FROM escalatorias e
                {where_esc_sql}
                ORDER BY e.fecha_autorizacion DESC, e.id DESC
                LIMIT ?
                """,
                [*params_esc, max(1, min(limite, 100))],
            )
            escalatorias = [dict(r) for r in cur.fetchall()]
            a_procesar = escalatorias if ver_todo else escalatorias[:1]

            for esc in a_procesar:
                _calcular_vigencia_mes(esc)
                esc_id = esc["id"]
                ins_where = ["id_escalatoria = ?"]
                ins_params: list[Any] = [esc_id]
                if obra_candidata:
                    ins_where.append("(obra_clave LIKE ? OR centro_costo LIKE ?)")
                    ins_params.extend([f"%{obra_candidata}%", f"%{obra_candidata}%"])

                cur.execute(
                    f"""
                    SELECT clave as codigo, nombre, precio, precio_ppto, precio_anterior, moneda, obra_clave, centro_costo
                    FROM escalatoria_insumos
                    WHERE {" AND ".join(ins_where)}
                    ORDER BY precio DESC, clave ASC
                    """,
                    ins_params,
                )
                insumos_esc = [dict(r) for r in cur.fetchall()]
                if not insumos_esc:
                    _cargar_insumos_detallados_sync(esc_id, conn, aryve_user, aryve_pass)
                    cur.execute(
                        f"""
                        SELECT clave as codigo, nombre, precio, precio_ppto, precio_anterior, moneda, obra_clave, centro_costo
                        FROM escalatoria_insumos
                        WHERE {" AND ".join(ins_where)}
                        ORDER BY precio DESC, clave ASC
                        """,
                        ins_params,
                    )
                    insumos_esc = [dict(r) for r in cur.fetchall()]

                insumos_unicos: dict[str, dict[str, Any]] = {}
                for item in insumos_esc:
                    cod = str(item.get("codigo") or "").strip()
                    if not cod:
                        continue
                    if cod not in insumos_unicos:
                        insumos_unicos[cod] = item
                    elif float(item.get("precio_ppto") or 0) > float(insumos_unicos[cod].get("precio_ppto") or 0):
                        insumos_unicos[cod]["precio_ppto"] = item["precio_ppto"]

                insumos_card: list[dict[str, Any]] = []
                for cod, item in insumos_unicos.items():
                    hist_where = ["i.clave = ?"]
                    hist_params: list[Any] = [cod]
                    if obra_candidata:
                        hist_where.append("(i.obra_clave LIKE ? OR i.centro_costo LIKE ?)")
                        hist_params.extend([f"%{obra_candidata}%", f"%{obra_candidata}%"])

                    cur.execute(
                        f"""
                        SELECT i.precio, i.precio_ppto
                        FROM escalatoria_insumos i
                        JOIN escalatorias e ON i.id_escalatoria = e.id
                        WHERE {" AND ".join(hist_where)}
                        ORDER BY e.fecha_autorizacion ASC, e.id ASC
                        """,
                        hist_params,
                    )
                    historial = [dict(h) for h in cur.fetchall()]
                    precios_unicos: list[float] = []
                    ppto_max = float(item.get("precio_ppto") or 0.0)
                    for h in historial:
                        p = float(h.get("precio") or 0.0)
                        if p > 0 and p not in precios_unicos:
                            precios_unicos.append(p)
                        ppto_max = max(ppto_max, float(h.get("precio_ppto") or 0.0))

                    precio_ppto_item = float(item.get("precio_ppto") or 0.0)
                    precio_ant_item = float(item.get("precio_anterior") or 0.0) if item.get("precio_anterior") else 0.0
                    precio_vigente = float(item.get("precio") or 0.0)

                    if len(precios_unicos) >= 2:
                        original = ppto_max if ppto_max > 0 else None
                        esc_1 = precios_unicos[0]
                        esc_2: float | None = precios_unicos[-1]
                    else:
                        if precio_ppto_item > 0 and precio_ppto_item < precio_vigente:
                            original = precio_ppto_item
                        elif precio_ant_item > 0 and precio_ant_item < precio_vigente:
                            original = precio_ant_item
                        else:
                            original = ppto_max if ppto_max > 0 else None
                        esc_1 = precio_vigente
                        esc_2 = None

                    insumos_card.append(
                        {
                            "id": f"{esc_id}_{cod}",
                            "codigo": cod,
                            "nombre": str(item.get("nombre") or ""),
                            "original": original,
                            "escalatoria_1": esc_1,
                            "escalatoria_2": esc_2,
                            "moneda": item.get("moneda") or "MXN",
                        }
                    )

                if insumos_card:
                    total_insumos += len(insumos_card)
                    primera_obra = next(
                        (str(x.get("obra_clave") or "") for x in insumos_esc if x.get("obra_clave")), ""
                    )
                    grupos_oc.append(
                        {
                            "orden_compra": folio_term or esc["clave"],
                            "obra": obra_candidata or primera_obra or "General",
                            "clave_escalatoria": esc["clave"],
                            "id_escalatoria": esc_id,
                            "es_mes_cerrado": esc.get("es_mes_cerrado", False),
                            "motivo_cierre": esc.get("motivo_cierre", ""),
                            "fecha_autorizacion": esc.get("fecha_autorizacion"),
                            "insumos": insumos_card,
                        }
                    )

        return {
            "total": total_insumos,
            "grupos_oc": grupos_oc,
        }
    finally:
        conn.close()


def obtener_detalle_sync(
    id_escalatoria: int,
    aryve_user: str = "",
    aryve_pass: str = "",
) -> dict[str, Any] | None:
    conn = _get_connection()
    try:
        cur = conn.cursor()
        cur.execute("SELECT * FROM escalatorias WHERE id = ?", (id_escalatoria,))
        row = cur.fetchone()
        if not row:
            return None

        resultado = dict(row)
        cur.execute(
            """
            SELECT proyecto, centro_costo, obra, id_obra
            FROM escalatoria_obras
            WHERE id_escalatoria = ?
            ORDER BY obra ASC
            """,
            (id_escalatoria,),
        )
        resultado["obras"] = [dict(o) for o in cur.fetchall()]

        cur.execute(
            """
            SELECT id_insumo, clave, nombre, precio, precio_ppto, precio_anterior, moneda
            FROM escalatoria_insumos
            WHERE id_escalatoria = ?
            ORDER BY precio DESC, id ASC
            """,
            (id_escalatoria,),
        )
        insumos = [dict(i) for i in cur.fetchall()]
        if not insumos:
            _cargar_insumos_detallados_sync(id_escalatoria, conn, aryve_user, aryve_pass)
            cur.execute(
                """
                SELECT id_insumo, clave, nombre, precio, precio_ppto, precio_anterior, moneda
                FROM escalatoria_insumos
                WHERE id_escalatoria = ?
                ORDER BY precio DESC, id ASC
                """,
                (id_escalatoria,),
            )
            insumos = [dict(i) for i in cur.fetchall()]

        resultado["insumos"] = insumos
        return _calcular_vigencia_mes(resultado)
    finally:
        conn.close()


def sincronizar_enkontrol_sync(aryve_user: str = "", aryve_pass: str = "") -> dict[str, Any]:
    global _sincronizando_ahora
    with _lock_sync:
        if _sincronizando_ahora:
            return {"ok": False, "mensaje": "Ya hay una sincronización en curso."}
        _sincronizando_ahora = True

    try:
        client = _login_aryve_sync(aryve_user, aryve_pass)
        if not client:
            return {"ok": False, "mensaje": "No se pudo iniciar sesión en Aryve / Enkontrol."}
        try:
            headers = {"User-Agent": "Mozilla/5.0", "Referer": f"{_ARYVE_BASE}/"}
            res = client.post(
                f"{_ARYVE_BASE}/base/soc/SOCEscalatoriaPrecios/GetBP/GetAll/",
                json={"parametros": {}},
                headers=headers,
            )
            if res.status_code != 200:
                return {"ok": False, "mensaje": f"Error Enkontrol Cloud (HTTP {res.status_code})."}
            lista = res.json()
            if not isinstance(lista, list):
                return {"ok": False, "mensaje": "Respuesta inválida de Enkontrol Cloud."}
        finally:
            client.close()

        conn = _get_connection()
        try:
            cur = conn.cursor()
            ahora_str = time.strftime("%Y-%m-%d %H:%M:%S")
            total = 0
            for item in lista:
                esc_id = item.get("ID")
                if not esc_id:
                    continue
                clave = str(item.get("Clave") or "").strip()
                nombre = str(item.get("Nombre") or "").strip()
                creado = str(item.get("Creado") or "")
                creado_obj = item.get("CreadoPor") or {}
                creado_por = str(creado_obj.get("NombreCompleto") or creado_obj.get("Nombre") or "")
                modificado = str(item.get("Modificado") or "")
                mod_obj = item.get("ModificadoPor") or {}
                modificado_por = str(mod_obj.get("NombreCompleto") or mod_obj.get("Nombre") or "")
                fecha_aut = str(item.get("FechaAutorizacion") or "")
                estatus_obj = item.get("Estatus") or {}
                estatus = str(item.get("EstatusAutorizacion") or estatus_obj.get("Clave") or "")
                estatus_desc = str(estatus_obj.get("Nombre") or "")
                num_insumos = int(item.get("NumeroInsumos") or 0)
                cc_obj = item.get("CCA") or item.get("CentroCosto") or {}
                cc_codigo = str(cc_obj.get("Clave") or item.get("CC") or "")
                cc_nombre = str(cc_obj.get("Nombre") or "")
                plantilla_obj = item.get("Plantilla") or {}
                plantilla = str(plantilla_obj.get("Nombre") or "")

                cur.execute(
                    """
                    INSERT INTO escalatorias (
                        id, clave, nombre, estatus, estatus_desc, creado, creado_por,
                        modificado, modificado_por, fecha_autorizacion, numero_insumos,
                        cc_codigo, cc_nombre, plantilla
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(id) DO UPDATE SET
                        clave=excluded.clave,
                        nombre=excluded.nombre,
                        estatus=excluded.estatus,
                        estatus_desc=excluded.estatus_desc,
                        modificado=excluded.modificado,
                        modificado_por=excluded.modificado_por,
                        fecha_autorizacion=excluded.fecha_autorizacion,
                        numero_insumos=excluded.numero_insumos,
                        cc_codigo=excluded.cc_codigo,
                        cc_nombre=excluded.cc_nombre,
                        plantilla=excluded.plantilla
                    """,
                    (
                        esc_id,
                        clave,
                        nombre,
                        estatus,
                        estatus_desc,
                        creado,
                        creado_por,
                        modificado,
                        modificado_por,
                        fecha_aut,
                        num_insumos,
                        cc_codigo,
                        cc_nombre,
                        plantilla,
                    ),
                )
                total += 1

            cur.execute(
                """
                INSERT INTO escalatoria_meta (clave, valor, fecha)
                VALUES ('ultima_sincronizacion', ?, ?)
                ON CONFLICT(clave) DO UPDATE SET valor=excluded.valor, fecha=excluded.fecha
                """,
                (str(total), ahora_str),
            )
            conn.commit()
            return {"ok": True, "total_sincronizadas": total, "fecha": ahora_str}
        finally:
            conn.close()
    finally:
        _sincronizando_ahora = False
