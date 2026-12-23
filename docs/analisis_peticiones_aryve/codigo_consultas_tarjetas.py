"""Extracto exacto de cómo backend/app/modules/ppto_kontrol/service.py consulta las tarjetas en Aryve."""
from __future__ import annotations

import base64
from concurrent.futures import ThreadPoolExecutor, as_completed
import json
import threading
import time
from typing import Any
import urllib.parse

import requests
from requests.adapters import HTTPAdapter

ARYVE_BASE = "https://suite.ekloud.net:1445/Aryve"
SCAN_WORKERS = 15  # Hilos simultáneos usados al escanear tarjetas

_SESSION_LOCK = threading.Lock()
_SESSION_CACHE: dict[str, tuple[requests.Session, float]] = {}


def _encode_param(obj: dict[str, Any]) -> str:
    raw = json.dumps(obj, separators=(",", ":"))
    return base64.b64encode(urllib.parse.quote(raw).encode("utf-8")).decode("ascii")


def _base_headers(extra: dict[str, str] | None = None) -> dict[str, str]:
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
        ),
        "Referer": f"{ARYVE_BASE}/",
        "Accept": "application/json, text/plain, */*",
        "X-Requested-With": "XMLHttpRequest",
    }
    if extra:
        headers.update(extra)
    return headers


def crear_sesion_aryve(user: str, pwd: str) -> requests.Session:
    """1. Login en Aryve (POST /kontrol/login/validate)."""
    session = requests.Session()
    session.verify = False
    adapter = HTTPAdapter(pool_connections=SCAN_WORKERS, pool_maxsize=SCAN_WORKERS)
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
    return session


def obtener_wbs_obra(session: requests.Session, id_obra: int) -> dict[str, Any]:
    """2. Descarga del árbol WBS completo (GET /base/scco/PresupuestoKontrol/GetBP/GetWBS/{param})."""
    wbs_param = _encode_param({"idObra": id_obra, "idTipoWBS": 4, "filtros": None})
    r_wbs = session.get(
        f"{ARYVE_BASE}/base/scco/PresupuestoKontrol/GetBP/GetWBS/{wbs_param}",
        headers=_base_headers({
            "x-ek-page-id": "PptoKontrol",
            "content-type": "application/json; charset=UTF-8",
        }),
        timeout=30,
    )
    if r_wbs.status_code != 200:
        raise RuntimeError(f"Error en GetWBS (HTTP {r_wbs.status_code}).")
    return r_wbs.json()


def consultar_tarjeta(
    session: requests.Session,
    id_wbs: int,
    id_tabulador: int,
) -> list[dict[str, Any]]:
    """3 y 4. Por cada tarjeta: POST GetAll + GET GetSuministros por cada fila."""
    r_all = session.post(
        f"{ARYVE_BASE}/base/scco/PresupuestoKontroTarjetasAsignacion/GetBP/GetAll",
        json={"parametros": {"IdWBSTarjeta": id_wbs}},
        headers=_base_headers({"x-ek-page-id": "PptoKontrol"}),
        timeout=(10, 20),
    )
    if r_all.status_code != 200:
        return []

    rows = r_all.json() or []
    for row in rows:
        id_asignacion = row.get("ID")
        id_tipo_kontrol = int(row.get("IdTipoKontrol") or 1)
        if id_asignacion is not None:
            sum_param = _encode_param({
                "param0": id_asignacion,
                "param1": id_tipo_kontrol,
                "param2": True,
                "param3": id_wbs,
                "param4": id_tabulador,
                "param6": 1,
            })
            session.get(
                f"{ARYVE_BASE}/base/scco/PresupuestoKontroTarjetasAsignacion/Get/GetSuministros/{sum_param}",
                headers=_base_headers({
                    "x-ek-page-id": "PptoKontrol",
                    "content-type": "application/json; charset=UTF-8",
                }),
                timeout=(10, 20),
            )
    return rows


def ejemplo_ejecucion_paralela(
    session: requests.Session,
    tarjetas_ids: list[int],
    id_tabulador: int,
) -> None:
    """Así se lanza el lote paralelo de 15 hilos sobre todas las tarjetas."""
    with ThreadPoolExecutor(max_workers=SCAN_WORKERS) as pool:
        futs = [pool.submit(consultar_tarjeta, session, id_wbs, id_tabulador) for id_wbs in tarjetas_ids]
        for fut in as_completed(futs):
            fut.result()
