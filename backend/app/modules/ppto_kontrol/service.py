"""Servicio de auditoría en vivo para Presupuesto Kontrol (Aryve EK10)."""
from __future__ import annotations

import base64
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
import json
import threading
import time
from typing import Any, Callable
import urllib.parse

import requests
from requests.adapters import HTTPAdapter
import urllib3

from app.core.aryve_client import get_aryve_credentials
from app.modules.ppto_kontrol.kontrol_api import (
    DEFAULT_FECHA_INICIO,
    obtener_tarjetas_nuevas_obra,
)
from app.modules.ppto_kontrol.telemetria import (
    TELEMETRIA,
    CircuitoAbiertoError,
    LoteAbortadoError,
)

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

ARYVE_BASE = "https://suite.ekloud.net:1445/Aryve"
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)

_SESSION_LOCK = threading.Lock()
_SESSION_CACHE: dict[str, tuple[requests.Session, float]] = {}
_OBRAS_CACHE: tuple[list[dict[str, Any]], float] = ([], 0.0)
_SCAN_GLOBAL_LOCK = threading.Lock()
_SCAN_CACHE: dict[int, tuple[dict[str, Any], float]] = {}
SCAN_CACHE_TTL_SECONDS = 300  # Caché de 5 min para evitar re-escaneos seguidos
SCAN_WORKERS = 1  # Modo seguro secuencial para no saturar Aryve
CLEAN_WORKERS = 1  # Modo seguro secuencial para escrituras SaveSuministros
SCAN_DELAY_SECONDS = 0.15  # Pausa entre tarjetas para cuidar la red/BD de Aryve


def _encode_param(obj: dict[str, Any]) -> str:
    raw = json.dumps(obj, separators=(",", ":"))
    return base64.b64encode(urllib.parse.quote(raw).encode("utf-8")).decode("ascii")


def _base_headers(extra: dict[str, str] | None = None) -> dict[str, str]:
    headers = {
        "User-Agent": USER_AGENT,
        "Referer": f"{ARYVE_BASE}/",
        "Accept": "application/json, text/plain, */*",
        "X-Requested-With": "XMLHttpRequest",
    }
    if extra:
        headers.update(extra)
    return headers


def _get_aryve_session(aryve_user: str = "", aryve_pass: str = "") -> requests.Session:
    user = (aryve_user or "").strip()
    pwd = (aryve_pass or "").strip()
    if not user or not pwd:
        user, pwd = get_aryve_credentials()
    if not user or not pwd:
        raise RuntimeError("No hay credenciales de Aryve configuradas en sesión ni en .env.")

    now = time.time()
    with _SESSION_LOCK:
        cached = _SESSION_CACHE.get(user)
        if cached and (now - cached[1]) < 1500:
            return cached[0]

        session = requests.Session()
        session.verify = False
        adapter = HTTPAdapter(pool_connections=3, pool_maxsize=3)
        session.mount("https://", adapter)
        session.mount("http://", adapter)
        r_login = session.post(
            f"{ARYVE_BASE}/kontrol/login/validate",
            data={"username": user, "password": pwd, "returnUrl": "", "msj": ""},
            headers=_base_headers(),
            timeout=20,
        )
        if r_login.status_code != 200 or ".AspNet.ApplicationCookie" not in session.cookies:
            raise RuntimeError(f"Error autenticando en Aryve (HTTP {r_login.status_code}).")

        _SESSION_CACHE[user] = (session, now)
        return session


def listar_obras_vigentes_sync(
    aryve_user: str = "",
    aryve_pass: str = "",
    forzar: bool = False,
) -> dict[str, Any]:
    """Devuelve el catálogo de obras activas en Aryve para consulta."""
    global _OBRAS_CACHE
    now = time.time()
    if not forzar and _OBRAS_CACHE[0] and (now - _OBRAS_CACHE[1]) < 600:
        return {"ok": True, "obras": _OBRAS_CACHE[0], "total": len(_OBRAS_CACHE[0])}

    session = _get_aryve_session(aryve_user, aryve_pass)
    r = session.post(
        f"{ARYVE_BASE}/base/scco/PresupuestosBase/GetBP/GetObras/",
        json={"parametros": {}},
        headers=_base_headers(),
        timeout=25,
    )
    if r.status_code != 200:
        raise RuntimeError(f"Error consultando obras en Aryve (HTTP {r.status_code}).")

    raw_obras = r.json() or []
    obras: list[dict[str, Any]] = []
    for o in raw_obras:
        id_obra = o.get("IdObra")
        clave = str(o.get("Clave") or "").strip()
        nombre = str(o.get("Nombre") or "").strip()
        if id_obra and clave:
            obras.append({
                "id_obra": int(id_obra),
                "clave": clave,
                "nombre": nombre,
                "id_tipo_wbs": o.get("IdTipoWBS"),
            })

    obras.sort(key=lambda x: x["clave"])
    _OBRAS_CACHE = (obras, now)
    return {"ok": True, "obras": obras, "total": len(obras)}


def _resolver_obra(
    session: requests.Session,
    clave_obra: str,
    id_obra: int | None,
    aryve_user: str,
    aryve_pass: str,
) -> dict[str, Any]:
    catalogo = listar_obras_vigentes_sync(aryve_user, aryve_pass)["obras"]
    if id_obra:
        for o in catalogo:
            if o["id_obra"] == int(id_obra):
                return o
        return {"id_obra": int(id_obra), "clave": clave_obra or str(id_obra), "nombre": ""}

    objetivo = clave_obra.strip().upper()
    if not objetivo:
        raise ValueError("Debes indicar clave_obra o id_obra.")

    exact = [o for o in catalogo if o["clave"].upper() == objetivo]
    if exact:
        return exact[0]

    partial = [o for o in catalogo if objetivo in o["clave"].upper() or objetivo in o["nombre"].upper()]
    if partial:
        return partial[0]

    raise LookupError(f"No se encontró la obra '{clave_obra}' en el catálogo vigente.")


def _extraer_tarjetas_con_jerarquia(wbs_data: Any) -> list[dict[str, Any]]:
    tarjetas: list[dict[str, Any]] = []
    frentes_map: dict[str, str] = {}
    partidas_map: dict[str, str] = {}

    def walk(node: Any, frente_actual: str = "", partida_actual: str = "") -> None:
        if isinstance(node, list):
            for item in node:
                walk(item, frente_actual, partida_actual)
            return
        if not isinstance(node, dict):
            return

        codigo = str(node.get("Codigo") or "").strip()
        nombre = str(node.get("Nombre") or "").strip()
        partes = [p for p in codigo.split(".") if p]

        nuevo_frente = frente_actual
        nueva_partida = partida_actual

        if len(partes) == 2:
            nuevo_frente = f"{codigo} {nombre}".strip()
            frentes_map[codigo] = nuevo_frente
        elif len(partes) == 3:
            nueva_partida = f"{codigo} {nombre}".strip()
            partidas_map[codigo] = nueva_partida

        es_tarjeta = bool(
            node.get("IdTarjeta")
            or node.get("IdTipoNivelPresupuesto") == 3
            or len(partes) == 4
        )
        if es_tarjeta and (node.get("ID") or node.get("Id")):
            cod_frente = ".".join(partes[:2]) if len(partes) >= 2 else ""
            cod_partida = ".".join(partes[:3]) if len(partes) >= 3 else ""
            tarjetas.append({
                "id_wbs": int(node.get("ID") or node.get("Id")),
                "id_tarjeta": int(node["IdTarjeta"]) if node.get("IdTarjeta") is not None else None,
                "codigo": codigo,
                "clave": str(node.get("Clave") or "").strip(),
                "nombre": nombre,
                "frente": nuevo_frente or frentes_map.get(cod_frente, cod_frente),
                "partida": nueva_partida or partidas_map.get(cod_partida, cod_partida),
                "importe_ppto_base": float(node.get("ImportePptoBase") or 0.0),
                "total_ppto_kontrol": float(node.get("TotalptoKontrol") or 0.0),
            })

        children = node.get("Children") or node.get("children") or []
        if children:
            walk(children, nuevo_frente, nueva_partida)

    walk(wbs_data)
    return tarjetas


def _es_suministro_negativo(s: dict[str, Any]) -> bool:
    sid = s.get("ID")
    scant = float(s.get("Cantidad") or 0.0)
    simp = float(s.get("Importe") or s.get("ImporteMoneda") or 0.0)
    return (sid is not None and int(sid) < 0) or scant < 0 or simp < 0


def _tipo_insumo_suministro(s: dict[str, Any]) -> int:
    """Detecta el tipo de insumo (1=Materiales, 2=MO, 3=Indirectos, 4=Subcontratos, 5=Otros)."""
    ins = s.get("Insumo") if isinstance(s.get("Insumo"), dict) else {}
    for raw_tipo in (
        s.get("IdTipoInsumo"),
        ins.get("IdTipoInsumo"),
        (ins.get("TipoInsumo") or {}).get("ID") if isinstance(ins.get("TipoInsumo"), dict) else None,
        (ins.get("TipoInsumo") or {}).get("Clave") if isinstance(ins.get("TipoInsumo"), dict) else None,
        (s.get("TipoInsumo") or {}).get("ID") if isinstance(s.get("TipoInsumo"), dict) else None,
        (s.get("TipoInsumo") or {}).get("Clave") if isinstance(s.get("TipoInsumo"), dict) else None,
    ):
        if raw_tipo is not None and str(raw_tipo).strip().isdigit():
            val = int(str(raw_tipo).strip())
            if val > 0:
                return val

    clave = str(ins.get("Clave") or s.get("Clave") or "").strip()
    if clave and clave[0].isdigit():
        return int(clave[0])
    return 0


def _es_insumo_tipo_1(s: dict[str, Any]) -> bool:
    return _tipo_insumo_suministro(s) == 1


def _evaluar_tarjeta(
    session: requests.Session,
    tarjeta: dict[str, Any],
    id_tabulador: int,
    registros_filtro_ids: set[int] | None = None,
) -> dict[str, Any] | None:
    id_wbs = tarjeta["id_wbs"]
    ref_tarjeta = str(tarjeta.get("codigo") or id_wbs)
    TELEMETRIA.esperar_permiso_peticion()
    r_all = None
    for intento in range(2):
        t_req = time.perf_counter()
        try:
            r_all = session.post(
                f"{ARYVE_BASE}/base/scco/PresupuestoKontroTarjetasAsignacion/GetBP/GetAll",
                json={"parametros": {"IdWBSTarjeta": id_wbs}},
                headers=_base_headers({"x-ek-page-id": "PptoKontrol"}),
                timeout=(10, 20),
            )
            TELEMETRIA.registrar_peticion(
                metodo="POST",
                endpoint="GetAll",
                latencia_ms=(time.perf_counter() - t_req) * 1000.0,
                status_http=r_all.status_code,
                referencia=ref_tarjeta,
            )
            break
        except requests.Timeout as exc:
            TELEMETRIA.registrar_peticion(
                metodo="POST",
                endpoint="GetAll",
                latencia_ms=(time.perf_counter() - t_req) * 1000.0,
                referencia=ref_tarjeta,
                es_timeout=True,
                error_msg=str(exc),
            )
            if intento == 1:
                return None
            time.sleep(0.3)
        except requests.RequestException as exc:
            TELEMETRIA.registrar_peticion(
                metodo="POST",
                endpoint="GetAll",
                latencia_ms=(time.perf_counter() - t_req) * 1000.0,
                referencia=ref_tarjeta,
                error_msg=str(exc),
            )
            if intento == 1:
                return None
            time.sleep(0.3)
    if r_all is None or r_all.status_code != 200:
        return None

    try:
        rows = r_all.json() or []
    except ValueError:
        return None
    if not rows:
        return None
    if registros_filtro_ids is not None and not any(
        row.get("ID") is not None and int(row["ID"]) in registros_filtro_ids for row in rows
    ):
        return None

    fraccionada = len(rows) > 1
    filas_detalle: list[dict[str, Any]] = []
    motivos: list[str] = []
    total_suministros_negativos = 0
    total_suministros_negativos_tipo1 = 0

    for idx, row in enumerate(rows, start=1):
        cantidad = float(row.get("Cantidad") or 0.0)
        precio_unitario = float(row.get("PrecioMB") or 0.0)
        suministro_unit = float(row.get("PrecioSuministro") or 0.0)
        importe_tope = float(row.get("ImporteTope") or 0.0)
        costo_asignado = float(row.get("CostoAsignado") or 0.0)
        costo_por_asignar = float(row.get("CostoPorAsignar") or 0.0)
        tipo_kontrol = str((row.get("TipoKontrol") or {}).get("Nombre") or "").strip()
        id_tipo_kontrol = int(row.get("IdTipoKontrol") or 1)
        id_asignacion = row.get("ID")
        origen = str((row.get("Origen") or {}).get("Nombre") or "").strip()

        suministros_negativos: list[dict[str, Any]] = []
        total_suministros_fila = 0

        if id_asignacion is not None and (
            registros_filtro_ids is None or int(id_asignacion) in registros_filtro_ids
        ):
            TELEMETRIA.esperar_permiso_peticion()
            sum_param = _encode_param({
                "param0": id_asignacion,
                "param1": id_tipo_kontrol,
                "param2": True,
                "param3": id_wbs,
                "param4": id_tabulador,
                "param6": 1,
            })
            r_sum = None
            for intento in range(2):
                t_req = time.perf_counter()
                try:
                    r_sum = session.get(
                        f"{ARYVE_BASE}/base/scco/PresupuestoKontroTarjetasAsignacion/Get/GetSuministros/{sum_param}",
                        headers=_base_headers({
                            "x-ek-page-id": "PptoKontrol",
                            "content-type": "application/json; charset=UTF-8",
                        }),
                        timeout=(10, 20),
                    )
                    TELEMETRIA.registrar_peticion(
                        metodo="GET",
                        endpoint="GetSuministros",
                        latencia_ms=(time.perf_counter() - t_req) * 1000.0,
                        status_http=r_sum.status_code,
                        referencia=f"{ref_tarjeta} #{idx}",
                    )
                    break
                except requests.Timeout as exc:
                    TELEMETRIA.registrar_peticion(
                        metodo="GET",
                        endpoint="GetSuministros",
                        latencia_ms=(time.perf_counter() - t_req) * 1000.0,
                        referencia=f"{ref_tarjeta} #{idx}",
                        es_timeout=True,
                        error_msg=str(exc),
                    )
                    if intento == 1:
                        r_sum = None
                    else:
                        time.sleep(0.3)
                except requests.RequestException as exc:
                    TELEMETRIA.registrar_peticion(
                        metodo="GET",
                        endpoint="GetSuministros",
                        latencia_ms=(time.perf_counter() - t_req) * 1000.0,
                        referencia=f"{ref_tarjeta} #{idx}",
                        error_msg=str(exc),
                    )
                    if intento == 1:
                        r_sum = None
                    else:
                        time.sleep(0.3)
            if r_sum is not None and r_sum.status_code == 200:
                try:
                    sum_rows = r_sum.json() or []
                except ValueError:
                    sum_rows = []
                total_suministros_fila = len(sum_rows)
                for s in sum_rows:
                    sid = s.get("ID")
                    scant = float(s.get("Cantidad") or 0.0)
                    simp = float(s.get("Importe") or s.get("ImporteMoneda") or 0.0)
                    if _es_suministro_negativo(s):
                        ins = s.get("Insumo") or {}
                        um = s.get("UnidadMedida") or (ins.get("UnidadMedida") if isinstance(ins, dict) else None) or {}
                        tipo_ins = _tipo_insumo_suministro(s)
                        suministros_negativos.append({
                            "id": sid,
                            "clave": str(ins.get("Clave") or "").strip(),
                            "nombre": str(ins.get("Nombre") or "").strip(),
                            "unidad": str(um.get("Clave") or um.get("Nombre") or "").strip(),
                            "cantidad": round(scant, 6),
                            "importe": round(simp, 2),
                            "tipo_insumo": tipo_ins,
                            "es_tipo_1": tipo_ins == 1,
                        })

        suministros_tipo1_count = sum(1 for sn in suministros_negativos if sn.get("es_tipo_1"))
        flags_fila: list[str] = []
        if suministros_negativos:
            flags_fila.append("SUMINISTROS_NEGATIVOS")
            total_suministros_negativos += len(suministros_negativos)
            total_suministros_negativos_tipo1 += suministros_tipo1_count
            etiqueta = f"#{idx} {tipo_kontrol or 'CONTRATO'}: {len(suministros_negativos)} en negativo"
            motivos.append(etiqueta)

        filas_detalle.append({
            "fila": idx,
            "id_asignacion": id_asignacion,
            "id_tabulador": id_tabulador,
            "origen": origen or "Original",
            "tipo_kontrol": tipo_kontrol or "SIN TIPO",
            "cantidad": round(cantidad, 8),
            "precio_unitario": round(precio_unitario, 2),
            "suministro_unitario": round(suministro_unit, 2),
            "importe_tope": round(importe_tope, 2),
            "costo_asignado": round(costo_asignado, 2),
            "costo_por_asignar": round(costo_por_asignar, 2),
            "total_suministros": total_suministros_fila,
            "suministros_negativos_count": len(suministros_negativos),
            "suministros_negativos_tipo1_count": suministros_tipo1_count,
            "suministros_negativos": suministros_negativos,
            "flags": flags_fila,
        })

    tiene_anomalia = total_suministros_negativos > 0
    return {
        "id_wbs": id_wbs,
        "id_tabulador": id_tabulador,
        "codigo": tarjeta["codigo"],
        "clave": tarjeta["clave"],
        "nombre": tarjeta["nombre"],
        "frente": tarjeta["frente"],
        "partida": tarjeta["partida"],
        "filas_count": len(filas_detalle),
        "fraccionada": fraccionada,
        "tiene_anomalia": tiene_anomalia,
        "motivos": motivos,
        "total_suministros_negativos": total_suministros_negativos,
        "total_suministros_negativos_tipo1": total_suministros_negativos_tipo1,
        "monto_negativo": float(total_suministros_negativos),
        "filas": filas_detalle,
    }


def escanear_ppto_kontrol_sync(
    clave_obra: str = "",
    id_obra: int | None = None,
    aryve_user: str = "",
    aryve_pass: str = "",
    forzar: bool = False,
    progress_cb: Callable[[int, int, str], None] | None = None,
    desde: str | None = None,
    hasta: str | None = None,
    modo_incremental: bool = True,
    tarjetas_filtro_ids: set[int] | None = None,
) -> dict[str, Any]:
    """Escanea Presupuesto Kontrol (BK) de una obra vigente.

    Con `modo_incremental=True` (por defecto), consulta primero la API de solo lectura
    `get_registros_kontrol_nuevos.php` para auditar en Aryve únicamente las tarjetas
    que tuvieron registros Kontrol en el rango indicado.
    """
    t0 = time.perf_counter()
    if progress_cb:
        progress_cb(0, 0, "Conectando con Aryve y resolviendo obra...")
    session = _get_aryve_session(aryve_user, aryve_pass)
    obra = _resolver_obra(session, clave_obra, id_obra, aryve_user, aryve_pass)
    obra_id = int(obra["id_obra"])

    desde_norm = (desde or "").strip() or (DEFAULT_FECHA_INICIO if modo_incremental and not hasta else "")
    hasta_norm = (hasta or "").strip()
    filtro_key = tuple(sorted(tarjetas_filtro_ids)) if tarjetas_filtro_ids is not None else None
    cache_key: Any = (obra_id, desde_norm, hasta_norm, modo_incremental, filtro_key)

    now = time.time()
    if not forzar:
        cached = _SCAN_CACHE.get(cache_key)
        if cached and (now - cached[1]) < SCAN_CACHE_TTL_SECONDS:
            if progress_cb:
                total_c = int(cached[0].get("resumen", {}).get("total_tarjetas_wbs") or 0)
                progress_cb(total_c, total_c, "Cargado desde caché.")
            return {**cached[0], "desde_cache": True}

    with _SCAN_GLOBAL_LOCK:
        # Re-check cache in case another request just completed this same obra
        now = time.time()
        if not forzar:
            cached = _SCAN_CACHE.get(cache_key)
            if cached and (now - cached[1]) < SCAN_CACHE_TTL_SECONDS:
                if progress_cb:
                    total_c = int(cached[0].get("resumen", {}).get("total_tarjetas_wbs") or 0)
                    progress_cb(total_c, total_c, "Cargado desde caché.")
                return {**cached[0], "desde_cache": True}

        registros_api_count = 0
        ids_tarjeta_objetivo: set[int] | None = set(tarjetas_filtro_ids) if tarjetas_filtro_ids is not None else None
        ids_registro_objetivo: set[int] | None = None
        if modo_incremental and ids_tarjeta_objetivo is None:
            if progress_cb:
                progress_cb(0, 0, f"Consultando registros Kontrol recientes de {obra['clave']}...")
            api_res = obtener_tarjetas_nuevas_obra(
                id_obra=obra_id,
                desde=desde_norm or None,
                hasta=hasta_norm or None,
            )
            registros_api_count = int(api_res.get("total_obra") or 0)
            ids_tarjeta_objetivo = set(api_res.get("tarjetas_ids") or [])
            ids_registro_objetivo = {
                int(r["IdRegistroKontrol"])
                for r in (api_res.get("registros") or [])
                if r.get("IdRegistroKontrol") is not None
            }
        elif ids_tarjeta_objetivo is not None:
            registros_api_count = len(ids_tarjeta_objetivo)

        if modo_incremental and ids_tarjeta_objetivo is not None and len(ids_tarjeta_objetivo) == 0:
            if progress_cb:
                progress_cb(0, 0, f"Sin registros Kontrol nuevos en {obra['clave']}.")
            resultado_vacio = {
                "ok": True,
                "desde_cache": False,
                "es_incremental": True,
                "desde": desde_norm or None,
                "hasta": hasta_norm or None,
                "registros_api_count": 0,
                "id_tabulador": None,
                "obra": obra,
                "fecha_escaneo": datetime.now(timezone.utc).isoformat(),
                "duracion_segundos": round(time.perf_counter() - t0, 2),
                "resumen": {
                    "total_tarjetas_wbs": 0,
                    "total_con_kontrol": 0,
                    "total_fraccionadas": 0,
                    "total_anomalias": 0,
                    "total_suministros_negativos": 0,
                    "total_suministros_negativos_tipo1": 0,
                    "monto_negativo_total": 0.0,
                },
                "tarjetas": [],
            }
            _SCAN_CACHE[cache_key] = (resultado_vacio, time.time())
            return resultado_vacio

        if progress_cb:
            progress_cb(0, 0, f"Descargando árbol WBS de {obra['clave']}...")
        wbs_param = _encode_param({"idObra": obra_id, "idTipoWBS": 4, "filtros": None})
        r_wbs = session.get(
            f"{ARYVE_BASE}/base/scco/PresupuestoKontrol/GetBP/GetWBS/{wbs_param}",
            headers=_base_headers({"x-ek-page-id": "PptoKontrol", "content-type": "application/json; charset=UTF-8"}),
            timeout=30,
        )
        if r_wbs.status_code != 200:
            raise RuntimeError(f"Error consultando GetWBS para {obra['clave']} (HTTP {r_wbs.status_code}).")

        wbs_json = r_wbs.json()
        id_tabulador = int((wbs_json.get("IdTabulador") if isinstance(wbs_json, dict) else None) or 1)
        tarjetas_wbs = _extraer_tarjetas_con_jerarquia(wbs_json)
        if modo_incremental and ids_tarjeta_objetivo is not None:
            tarjetas = [t for t in tarjetas_wbs if t.get("id_tarjeta") in ids_tarjeta_objetivo]
        else:
            tarjetas = tarjetas_wbs
        total_tarjetas = len(tarjetas)
        if progress_cb:
            progress_cb(0, total_tarjetas, f"Analizando {total_tarjetas} tarjetas de {obra['clave']}...")

        evaluadas: list[dict[str, Any]] = []
        procesadas = 0
        workers_ini = TELEMETRIA.get_scan_workers()
        TELEMETRIA.iniciar_lote("escaneo", obra["clave"], total_tarjetas, workers_ini)
        try:
            with ThreadPoolExecutor(max_workers=3) as pool:
                idx = 0
                while idx < total_tarjetas:
                    w_actual = TELEMETRIA.get_scan_workers()
                    lote_tarjetas = tarjetas[idx : idx + w_actual]
                    idx += len(lote_tarjetas)

                    futs = []
                    for t in lote_tarjetas:
                        TELEMETRIA.esperar_permiso_peticion()
                        TELEMETRIA.enter_hilo()
                        futs.append(
                            pool.submit(
                                _evaluar_tarjeta,
                                session,
                                t,
                                id_tabulador,
                                ids_registro_objetivo,
                            )
                        )

                    for fut in as_completed(futs):
                        try:
                            res = fut.result()
                        finally:
                            TELEMETRIA.exit_hilo()
                        procesadas += 1
                        TELEMETRIA.actualizar_progreso(procesadas, total_tarjetas)
                        if res is not None:
                            evaluadas.append(res)
                    pausa_s = max(SCAN_DELAY_SECONDS, TELEMETRIA.calcular_pausa_adaptativa_s(es_limpieza=False))
                    if pausa_s > 0 and procesadas < total_tarjetas:
                        time.sleep(pausa_s)
                    if progress_cb and (procesadas % 5 == 0 or procesadas == total_tarjetas):
                        progress_cb(
                            procesadas,
                            total_tarjetas,
                            f"Escaneando {obra['clave']}: {procesadas}/{total_tarjetas} tarjetas ({TELEMETRIA.get_scan_workers()} hilo(s))...",
                        )
            TELEMETRIA.finalizar_lote(f"Escaneo completado ({procesadas}/{total_tarjetas})")
        except (CircuitoAbiertoError, LoteAbortadoError) as exc:
            TELEMETRIA.finalizar_lote(f"Detenido: {exc}")
            raise

        # Orden natural por código WBS (ej. 1.2.1.3)
        def _sort_key(item: dict[str, Any]) -> tuple[int, ...]:
            parts = []
            for p in str(item.get("codigo") or "").split("."):
                parts.append(int(p) if p.isdigit() else 999999)
            return tuple(parts)

        evaluadas.sort(key=_sort_key)

        total_fraccionadas = sum(1 for x in evaluadas if x["fraccionada"])
        total_anomalias = sum(1 for x in evaluadas if x["tiene_anomalia"])
        total_suministros_negativos = sum(x["total_suministros_negativos"] for x in evaluadas)
        total_suministros_negativos_tipo1 = sum(x.get("total_suministros_negativos_tipo1", 0) for x in evaluadas)

        resultado = {
            "ok": True,
            "desde_cache": False,
            "es_incremental": modo_incremental,
            "desde": desde_norm or None,
            "hasta": hasta_norm or None,
            "registros_api_count": registros_api_count,
            "id_tabulador": id_tabulador,
            "obra": obra,
            "fecha_escaneo": datetime.now(timezone.utc).isoformat(),
            "duracion_segundos": round(time.perf_counter() - t0, 2),
            "resumen": {
                "total_tarjetas_wbs": len(tarjetas_wbs),
                "total_tarjetas_auditadas": len(tarjetas),
                "total_con_kontrol": len(evaluadas),
                "total_fraccionadas": total_fraccionadas,
                "total_anomalias": total_anomalias,
                "total_suministros_negativos": total_suministros_negativos,
                "total_suministros_negativos_tipo1": total_suministros_negativos_tipo1,
                "monto_negativo_total": float(total_suministros_negativos),
            },
            "tarjetas": evaluadas,
        }
        _SCAN_CACHE[cache_key] = (resultado, time.time())

    # Historial en Firestore (fuera del lock; best-effort, no rompe el escaneo)
    if evaluadas or not modo_incremental:
        from app.modules.ppto_kontrol.historial import registrar_escaneo
        registrar_escaneo(resultado)
    return resultado


def _fetch_suministros(
    session: requests.Session,
    id_asignacion: int,
    id_tipo_kontrol: int,
    id_wbs: int,
    id_tabulador: int,
    param2: bool,
) -> list[dict[str, Any]]:
    sum_param = _encode_param({
        "param0": id_asignacion,
        "param1": id_tipo_kontrol,
        "param2": param2,
        "param3": id_wbs,
        "param4": id_tabulador,
        "param6": 1,
    })
    r_sum = session.get(
        f"{ARYVE_BASE}/base/scco/PresupuestoKontroTarjetasAsignacion/Get/GetSuministros/{sum_param}",
        headers=_base_headers({
            "x-ek-page-id": "PptoKontrol",
            "content-type": "application/json; charset=UTF-8",
        }),
        timeout=25,
    )
    if r_sum.status_code != 200:
        raise RuntimeError(f"Error consultando GetSuministros (HTTP {r_sum.status_code}).")
    data = r_sum.json()
    return data if isinstance(data, list) else []


def limpiar_negativos_asignacion_sync(
    id_wbs: int,
    id_asignacion: int | None = None,
    fila: int | None = None,
    id_tabulador: int | None = None,
    id_obra: int | None = None,
    aryve_user: str = "",
    aryve_pass: str = "",
    session: requests.Session | None = None,
    verificar: bool = True,
    negativos_antes_hint: int | None = None,
    solo_tipo_1: bool = True,
) -> dict[str, Any]:
    """Limpia los suministros negativos (ID < 0) de una asignación vía SaveSuministros HTTP.

    Por defecto (`solo_tipo_1=True`) únicamente depura asignaciones que tengan insumos
    negativos de TIPO 1 (Materiales, clave 1xxxxxx); si una asignación no tiene ningún
    negativo de Tipo 1, se omite sin enviar SaveSuministros.
    """
    t0 = time.perf_counter()
    if session is None:
        session = _get_aryve_session(aryve_user, aryve_pass)

    r_all = session.post(
        f"{ARYVE_BASE}/base/scco/PresupuestoKontroTarjetasAsignacion/GetBP/GetAll",
        json={"parametros": {"IdWBSTarjeta": int(id_wbs)}},
        headers=_base_headers({"x-ek-page-id": "PptoKontrol"}),
        timeout=25,
    )
    if r_all.status_code != 200:
        raise RuntimeError(f"Error consultando GetAll para WBS {id_wbs} (HTTP {r_all.status_code}).")

    rows = r_all.json() or []
    target_row: dict[str, Any] | None = None
    if id_asignacion is not None:
        for r in rows:
            if r.get("ID") is not None and int(r["ID"]) == int(id_asignacion):
                target_row = r
                break
    elif fila is not None and 1 <= int(fila) <= len(rows):
        target_row = rows[int(fila) - 1]
    elif len(rows) == 1:
        target_row = rows[0]

    if target_row is None:
        raise LookupError(f"No se encontró la asignación {id_asignacion or f'fila {fila}'} en la tarjeta WBS {id_wbs}.")

    id_asignacion_real = int(target_row.get("ID") or id_asignacion or 0)
    if not id_asignacion_real:
        raise LookupError(f"La asignación en la tarjeta WBS {id_wbs} no tiene ID válido.")

    id_tipo_kontrol = int(target_row.get("IdTipoKontrol") or 1)
    tab_id = int(id_tabulador or target_row.get("IdTabulador") or 0)
    if not tab_id:
        obra_id_lookup = int(id_obra or target_row.get("IdObra") or 0)
        if obra_id_lookup:
            wbs_param = _encode_param({"idObra": obra_id_lookup, "idTipoWBS": 4, "filtros": None})
            r_wbs = session.get(
                f"{ARYVE_BASE}/base/scco/PresupuestoKontrol/GetBP/GetWBS/{wbs_param}",
                headers=_base_headers({"x-ek-page-id": "PptoKontrol", "content-type": "application/json; charset=UTF-8"}),
                timeout=25,
            )
            if r_wbs.status_code == 200:
                wbs_json = r_wbs.json()
                tab_id = int((wbs_json.get("IdTabulador") if isinstance(wbs_json, dict) else None) or 0)
    if not tab_id:
        tab_id = 1

    def _es_objetivo_depurable(s: dict[str, Any]) -> bool:
        if not _es_suministro_negativo(s):
            return False
        return _es_insumo_tipo_1(s) if solo_tipo_1 else True

    # 1. Leer suministros editables (param2=False)
    sum_edit = _fetch_suministros(session, id_asignacion_real, id_tipo_kontrol, int(id_wbs), tab_id, param2=False)
    if not sum_edit:
        raise RuntimeError(
            f"GetSuministros devolvió 0 insumos para asignación {id_asignacion_real} (tabulador {tab_id}). "
            "No se envió SaveSuministros para evitar guardar vacío."
        )

    # 2. Contar negativos depurables (solo Tipo 1 por defecto)
    if negativos_antes_hint is not None:
        negativos_antes = int(negativos_antes_hint)
    elif verificar:
        sum_antes_scan = _fetch_suministros(session, id_asignacion_real, id_tipo_kontrol, int(id_wbs), tab_id, param2=True)
        negativos_antes = sum(1 for s in sum_antes_scan if _es_objetivo_depurable(s))
    else:
        negativos_antes = sum(1 for s in sum_edit if _es_objetivo_depurable(s))

    # Regla de seguridad: si solo_tipo_1 está activo y esta asignación no tiene negativos Tipo 1, omitir PUT
    if solo_tipo_1:
        tiene_tipo1_en_edit = any(_es_objetivo_depurable(s) for s in sum_edit)
        if negativos_antes == 0 and not tiene_tipo1_en_edit:
            TELEMETRIA.registrar_omitida_tipo1(f"WBS {id_wbs}")
            return {
                "ok": True,
                "verificado": verificar,
                "omitido_sin_tipo1": True,
                "id_wbs": int(id_wbs),
                "id_asignacion": id_asignacion_real,
                "http_status": 200,
                "suministros_guardados": 0,
                "negativos_antes": 0,
                "negativos_despues": 0 if verificar else None,
                "resueltos": 0,
                "duracion_segundos": round(time.perf_counter() - t0, 2),
            }

    # 3. Construir payload de SaveSuministros (mismo formato que el PUT del navegador)
    TELEMETRIA.esperar_permiso_peticion()
    payload = dict(target_row)
    payload["IdTabulador"] = tab_id
    payload["Suministros"] = sum_edit
    payload["Estado"] = 2
    payload["TrackChanges"] = True
    payload["suministrable"] = True

    t_put = time.perf_counter()
    try:
        r_save = session.put(
            f"{ARYVE_BASE}/base/scco/PresupuestoKontroTarjetasAsignacion/Get/SaveSuministros/",
            data=json.dumps(payload, separators=(",", ":")).encode("utf-8"),
            headers=_base_headers({
                "x-ek-page-id": "PptoKontrol",
                "content-type": "text/plain;charset=UTF-8",
                "origin": "https://suite.ekloud.net:1445",
            }),
            timeout=30,
        )
        TELEMETRIA.registrar_peticion(
            metodo="PUT",
            endpoint="SaveSuministros",
            latencia_ms=(time.perf_counter() - t_put) * 1000.0,
            status_http=r_save.status_code,
            referencia=f"WBS {id_wbs} / Asig {id_asignacion_real}",
            es_save_put=True,
        )
    except requests.Timeout as exc:
        TELEMETRIA.registrar_peticion(
            metodo="PUT",
            endpoint="SaveSuministros",
            latencia_ms=(time.perf_counter() - t_put) * 1000.0,
            referencia=f"WBS {id_wbs} / Asig {id_asignacion_real}",
            es_timeout=True,
            error_msg=str(exc),
        )
        raise
    except requests.RequestException as exc:
        TELEMETRIA.registrar_peticion(
            metodo="PUT",
            endpoint="SaveSuministros",
            latencia_ms=(time.perf_counter() - t_put) * 1000.0,
            referencia=f"WBS {id_wbs} / Asig {id_asignacion_real}",
            error_msg=str(exc),
        )
        raise
    if r_save.status_code != 200:
        raise RuntimeError(
            f"SaveSuministros falló para asignación {id_asignacion_real} (HTTP {r_save.status_code}): "
            f"{(r_save.text or '')[:300]}"
        )

    # 4. Verificación individual opcional (en lote se prefiere un solo re-escaneo al final)
    negativos_despues: int | None
    if verificar:
        sum_despues_scan = _fetch_suministros(session, id_asignacion_real, id_tipo_kontrol, int(id_wbs), tab_id, param2=True)
        negativos_despues = sum(1 for s in sum_despues_scan if _es_objetivo_depurable(s))
        resueltos = max(0, negativos_antes - negativos_despues)
        ok = negativos_despues == 0
    else:
        negativos_despues = None
        resueltos = negativos_antes
        ok = True

    # Invalidar caché de escaneo de la obra cuando es limpieza individual
    if verificar:
        obra_cache_id = int(id_obra or target_row.get("IdObra") or 0)
        if obra_cache_id:
            _SCAN_CACHE.pop(obra_cache_id, None)

    return {
        "ok": ok,
        "verificado": verificar,
        "id_wbs": int(id_wbs),
        "id_asignacion": id_asignacion_real,
        "http_status": r_save.status_code,
        "suministros_guardados": len(sum_edit),
        "negativos_antes": negativos_antes,
        "negativos_despues": negativos_despues,
        "resueltos": resueltos,
        "duracion_segundos": round(time.perf_counter() - t0, 2),
    }


def limpiar_negativos_obra_sync(
    objetivos: list[dict[str, Any]],
    id_obra: int | None = None,
    aryve_user: str = "",
    aryve_pass: str = "",
    progress_cb: Callable[[int, int, str], None] | None = None,
    max_workers: int = CLEAN_WORKERS,
) -> dict[str, Any]:
    """Limpia en paralelo (3 llamadas HTTP por fila) las asignaciones con negativos de una obra."""
    t0 = time.perf_counter()
    total = len(objetivos)
    if total == 0:
        return {
            "ok": True,
            "total": 0,
            "limpiadas": 0,
            "fallidas": 0,
            "negativos_resueltos": 0,
            "negativos_restantes": None,
            "duracion_segundos": 0.0,
            "detalles": [],
        }

    if progress_cb:
        progress_cb(0, total, "Conectando con Aryve...")

    session = _get_aryve_session(aryve_user, aryve_pass)
    workers = max(1, min(int(max_workers or CLEAN_WORKERS), total))
    detalles: list[dict[str, Any]] = []
    limpiadas = 0
    fallidas = 0
    resueltos_total = 0
    procesadas = 0

    def _run_one(obj: dict[str, Any]) -> dict[str, Any]:
        id_wbs = int(obj["id_wbs"])
        raw_asig = obj.get("id_asignacion")
        id_asignacion = int(raw_asig) if raw_asig is not None else None
        raw_fila = obj.get("fila")
        fila = int(raw_fila) if raw_fila is not None else None
        id_tabulador = obj.get("id_tabulador")
        codigo = str(obj.get("codigo") or id_wbs)
        nombre = str(obj.get("nombre") or "")
        hint = obj.get("negativos_antes")
        try:
            res = limpiar_negativos_asignacion_sync(
                id_wbs=id_wbs,
                id_asignacion=id_asignacion,
                fila=fila,
                id_tabulador=int(id_tabulador) if id_tabulador else None,
                id_obra=id_obra,
                session=session,
                verificar=False,
                negativos_antes_hint=int(hint) if hint is not None else None,
            )
            res["codigo"] = codigo
            res["nombre"] = nombre
            return res
        except Exception as exc:
            return {
                "ok": False,
                "verificado": False,
                "id_wbs": id_wbs,
                "id_asignacion": id_asignacion,
                "codigo": codigo,
                "nombre": nombre,
                "error": str(exc) or exc.__class__.__name__,
                "resueltos": 0,
                "negativos_despues": None,
            }

    if progress_cb:
        progress_cb(0, total, f"Limpiando {total} asignación(es) con {workers} hilo(s)...")

    TELEMETRIA.iniciar_lote("limpieza", str(id_obra or ""), total, workers)
    try:
        with ThreadPoolExecutor(max_workers=workers) as pool:
            for obj in objetivos:
                TELEMETRIA.esperar_permiso_peticion()
                TELEMETRIA.enter_hilo()
                try:
                    res = pool.submit(_run_one, obj).result()
                finally:
                    TELEMETRIA.exit_hilo()
                procesadas += 1
                TELEMETRIA.actualizar_progreso(procesadas, total)
                detalles.append(res)
                if res.get("ok"):
                    limpiadas += 1
                    resueltos_total += int(res.get("resueltos") or 0)
                else:
                    fallidas += 1
                pausa_s = TELEMETRIA.calcular_pausa_adaptativa_s(es_limpieza=True)
                if pausa_s > 0 and procesadas < total:
                    time.sleep(pausa_s)
                if progress_cb and (procesadas % 3 == 0 or procesadas == total):
                    progress_cb(
                        procesadas,
                        total,
                        f"Limpiando ({procesadas}/{total})...",
                    )
        TELEMETRIA.finalizar_lote(f"Limpieza completada ({limpiadas}/{total})")
    except (CircuitoAbiertoError, LoteAbortadoError) as exc:
        TELEMETRIA.finalizar_lote(f"Detenido: {exc}")
        raise

    if id_obra:
        _SCAN_CACHE.pop(int(id_obra), None)

    return {
        "ok": fallidas == 0,
        "total": total,
        "limpiadas": limpiadas,
        "fallidas": fallidas,
        "negativos_resueltos": resueltos_total,
        "negativos_restantes": None,
        "duracion_segundos": round(time.perf_counter() - t0, 2),
        "detalles": detalles,
    }


def generar_explosion_obra_sync(
    clave_obra: str = "",
    id_obra: int | None = None,
    aryve_user: str = "",
    aryve_pass: str = "",
) -> dict[str, Any]:
    """Ejecuta GenerarExplosionKontrol en Aryve para el tabulador principal de una obra."""
    t0 = time.perf_counter()
    session = _get_aryve_session(aryve_user, aryve_pass)
    obra = _resolver_obra(session, clave_obra, id_obra, aryve_user, aryve_pass)
    id_obra_real = int(obra["id_obra"])
    clave_real = str(obra.get("clave") or clave_obra or id_obra_real)

    TELEMETRIA.iniciar_lote("explosion", clave_real, 2, 1)
    headers_exp = {
        "X-EK-PAGE-ID": "ExplosionInsumosKontrol",
        "X-Requested-With": "XMLHttpRequest",
    }
    try:
        TELEMETRIA.antes_de_peticion()
        param_tab = _encode_param(
            {"idObra": id_obra_real, "idTipoWBS": 4, "activos": 1, "principal": 1}
        )
        t_tab = time.perf_counter()
        r_tab = session.get(
            f"{ARYVE_BASE}/base/scco/TabuladoresInsumos/all/{param_tab}",
            headers=headers_exp,
            timeout=30,
        )
        TELEMETRIA.registrar_peticion(
            endpoint="TabuladoresInsumos/all",
            codigo=clave_real,
            http_status=r_tab.status_code,
            latencia_ms=(time.perf_counter() - t_tab) * 1000.0,
            ok=200 <= r_tab.status_code < 300,
        )
        if not (200 <= r_tab.status_code < 300):
            raise RuntimeError(f"Error consultando tabulador principal (HTTP {r_tab.status_code}).")

        tab_raw = r_tab.json()
        tabs = (
            tab_raw
            if isinstance(tab_raw, list)
            else (tab_raw.get("Data") or tab_raw.get("data") or [])
            if isinstance(tab_raw, dict)
            else []
        )
        if not tabs:
            raise RuntimeError(f"No se encontró tabulador principal activo para la obra {clave_real}.")
        id_tabulador = int(
            tabs[0].get("IdTabulador")
            or tabs[0].get("idTabulador")
            or tabs[0].get("Id")
            or 0
        )
        if id_tabulador <= 0:
            raise RuntimeError(f"IdTabulador inválido para la obra {clave_real}.")

        TELEMETRIA.antes_de_peticion()
        t_exp = time.perf_counter()
        r_exp = session.put(
            f"{ARYVE_BASE}/base/scco/ExplosionInsumos/Get/GenerarExplosionKontrol/",
            data=json.dumps(
                {"IdObra": id_obra_real, "IdTipoWBS": 4, "IdTabulador": id_tabulador}
            ),
            headers={**headers_exp, "Content-Type": "text/plain;charset=UTF-8"},
            timeout=180,
        )
        TELEMETRIA.registrar_peticion(
            endpoint="GenerarExplosionKontrol",
            codigo=clave_real,
            http_status=r_exp.status_code,
            latencia_ms=(time.perf_counter() - t_exp) * 1000.0,
            ok=200 <= r_exp.status_code < 300,
            es_escritura=True,
        )
        if not (200 <= r_exp.status_code < 300):
            raise RuntimeError(f"Error generando explosión en Aryve (HTTP {r_exp.status_code}).")

        TELEMETRIA.finalizar_lote(f"Explosión completada ({clave_real})")
        return {
            "ok": True,
            "clave": clave_real,
            "id_obra": id_obra_real,
            "id_tabulador": id_tabulador,
            "http_status": r_exp.status_code,
            "duracion_segundos": round(time.perf_counter() - t0, 2),
        }
    except (CircuitoAbiertoError, LoteAbortadoError) as exc:
        TELEMETRIA.finalizar_lote(f"Detenido: {exc}")
        raise
