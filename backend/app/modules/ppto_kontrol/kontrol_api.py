"""Cliente para la API de solo lectura get_registros_kontrol_nuevos.php (/API/auto)."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
import os
import time
from typing import Any

import requests

from app.core.config import get_settings
from app.core.sqlite_store import get_sqlite_conn

KONTROL_API_URL = "https://apps.grupovelas.com/API/auto/get_registros_kontrol_nuevos.php"
DEFAULT_FECHA_INICIO = "2026-12-24"
_MARGEN_ID_SEGURO = 50  # Retroceso recomendado para no perder registros concurrentes


def _get_auto_read_token() -> str:
    settings = get_settings()
    token = (
        getattr(settings, "auto_read_token", "")
        or os.environ.get("AUTO_READ_TOKEN", "")
        or os.environ.get("auto_read", "")
    ).strip()
    if not token:
        raise RuntimeError(
            "Falta configurar AUTO_READ_TOKEN en backend/.env para consultar get_registros_kontrol_nuevos.php."
        )
    return token


def _ahora_mx() -> datetime:
    return datetime.now(timezone.utc) - timedelta(hours=6)


def fecha_hoy_mx() -> str:
    return _ahora_mx().strftime("%Y-%m-%d")


def _init_cursor_table() -> None:
    with get_sqlite_conn() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS ppto_kontrol_api_cursor (
                id INTEGER PRIMARY KEY CHECK (id = 1),
                ultimo_id_kontrol INTEGER NOT NULL DEFAULT 0,
                actualizado_en TEXT NOT NULL DEFAULT ''
            );
            """
        )
        row = conn.execute("SELECT id FROM ppto_kontrol_api_cursor WHERE id = 1").fetchone()
        if row is None:
            conn.execute(
                "INSERT INTO ppto_kontrol_api_cursor (id, ultimo_id_kontrol, actualizado_en) VALUES (1, 0, ?)",
                (_ahora_mx().strftime("%Y-%m-%d %H:%M:%S"),),
            )
        conn.commit()


def obtener_ultimo_id_kontrol() -> int:
    _init_cursor_table()
    with get_sqlite_conn() as conn:
        row = conn.execute("SELECT ultimo_id_kontrol FROM ppto_kontrol_api_cursor WHERE id = 1").fetchone()
        return int(row["ultimo_id_kontrol"]) if row else 0


def guardar_ultimo_id_kontrol(ultimo_id: int) -> None:
    _init_cursor_table()
    with get_sqlite_conn() as conn:
        conn.execute(
            "UPDATE ppto_kontrol_api_cursor SET ultimo_id_kontrol = ?, actualizado_en = ? WHERE id = 1",
            (int(ultimo_id), _ahora_mx().strftime("%Y-%m-%d %H:%M:%S")),
        )
        conn.commit()


def _llamar_pagina(
    params: dict[str, Any],
    token: str,
    timeout: tuple[int, int] = (10, 30),
) -> dict[str, Any]:
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/json",
    }
    max_intentos = 2
    for intento in range(max_intentos):
        r = requests.get(KONTROL_API_URL, params=params, headers=headers, timeout=timeout)
        try:
            data = r.json()
        except ValueError:
            data = {}

        if r.status_code == 200 and data.get("ok"):
            return data

        codigo = data.get("codigo") or f"http_{r.status_code}"
        req_id = data.get("request_id") or r.headers.get("X-Request-Id") or ""
        msg = data.get("error") or f"HTTP {r.status_code}"

        if r.status_code == 409 and intento < max_intentos - 1:
            espera = min(10, max(1, int(data.get("reintentar_en") or 2)))
            time.sleep(espera)
            continue

        if r.status_code in (503, 504) and intento < max_intentos - 1:
            time.sleep(2.0)
            continue

        sufijo = f" [request_id={req_id}]" if req_id else ""
        raise RuntimeError(f"Error en API Kontrol ({codigo}): {msg}{sufijo}")

    raise RuntimeError("No se pudo obtener respuesta válida de get_registros_kontrol_nuevos.php.")


def consultar_registros_kontrol(
    desde: str | None = None,
    hasta: str | None = None,
    despues_de_id: int | None = None,
    por_pagina: int = 1000,
    max_paginas: int = 20,
) -> dict[str, Any]:
    """Consulta get_registros_kontrol_nuevos.php paginando de forma segura por despues_de_id."""
    token = _get_auto_read_token()
    por_pag = max(1, min(1000, int(por_pagina)))

    cursor_id = despues_de_id
    registros_por_id: dict[int, dict[str, Any]] = {}
    paginas_leidas = 0
    total_coincidencias: int | None = None
    desde_usado: str | None = None
    hasta_usado: str | None = None
    hay_mas = False

    for _ in range(max_paginas):
        params: dict[str, Any] = {"por_pagina": por_pag}
        if desde:
            params["desde"] = desde
        if hasta:
            params["hasta"] = hasta
        if cursor_id is not None and cursor_id >= 0:
            params["despues_de_id"] = int(cursor_id)

        data = _llamar_pagina(params, token)
        paginas_leidas += 1
        if paginas_leidas == 1:
            total_coincidencias = data.get("total_coincidencias")
            desde_usado = data.get("desde")
            hasta_usado = data.get("hasta")

        lote = data.get("registros") or []
        max_id_lote = cursor_id or 0
        for reg in lote:
            rid = int(reg["IdRegistroKontrol"])
            registros_por_id[rid] = {
                "IdRegistroKontrol": rid,
                "IdTarjeta": int(reg["IdTarjeta"]),
                "IdObra": int(reg["IdObra"]),
            }
            if rid > max_id_lote:
                max_id_lote = rid

        hay_mas = bool(data.get("hay_mas"))
        if not hay_mas or not lote or max_id_lote == cursor_id:
            break
        cursor_id = max_id_lote

    registros = sorted(registros_por_id.values(), key=lambda x: x["IdRegistroKontrol"])
    ultimo_id = registros[-1]["IdRegistroKontrol"] if registros else (despues_de_id or 0)
    return {
        "ok": True,
        "desde": desde_usado,
        "hasta": hasta_usado,
        "total_coincidencias": total_coincidencias,
        "paginas_leidas": paginas_leidas,
        "hay_mas": hay_mas,
        "ultimo_id": ultimo_id,
        "registros": registros,
    }


def obtener_tarjetas_nuevas_obra(
    id_obra: int,
    desde: str | None = None,
    hasta: str | None = None,
    despues_de_id: int | None = None,
) -> dict[str, Any]:
    """Devuelve los IdTarjeta y registros Kontrol nuevos filtrados para una obra específica."""
    fecha_desde = (desde or "").strip() or (DEFAULT_FECHA_INICIO if not despues_de_id and not hasta else None)
    fecha_hasta = (hasta or "").strip() or None
    resp = consultar_registros_kontrol(
        desde=fecha_desde,
        hasta=fecha_hasta,
        despues_de_id=despues_de_id,
    )
    regs_obra = [r for r in resp["registros"] if int(r["IdObra"]) == int(id_obra)]
    tarjetas_ids = sorted({int(r["IdTarjeta"]) for r in regs_obra})
    return {
        "ok": True,
        "id_obra": int(id_obra),
        "desde": resp["desde"],
        "hasta": resp["hasta"],
        "total_api": len(resp["registros"]),
        "total_obra": len(regs_obra),
        "tarjetas_ids": tarjetas_ids,
        "ultimo_id": resp["ultimo_id"],
        "registros": regs_obra,
    }


def obtener_novedades_incrementales(
    obras_objetivo_ids: set[int] | None = None,
) -> dict[str, Any]:
    """Consulta únicamente los registros posteriores al cursor guardado (con margen de seguridad)."""
    ultimo_guardado = obtener_ultimo_id_kontrol()
    desde_cursor = max(0, ultimo_guardado - _MARGEN_ID_SEGURO) if ultimo_guardado > 0 else None
    resp = consultar_registros_kontrol(
        desde=DEFAULT_FECHA_INICIO if desde_cursor is None else None,
        despues_de_id=desde_cursor,
    )
    regs = resp["registros"]
    nuevos = [r for r in regs if r["IdRegistroKontrol"] > ultimo_guardado] if ultimo_guardado > 0 else regs

    por_obra: dict[int, set[int]] = {}
    for r in nuevos:
        oid = int(r["IdObra"])
        if obras_objetivo_ids is not None and oid not in obras_objetivo_ids:
            continue
        por_obra.setdefault(oid, set()).add(int(r["IdTarjeta"]))

    return {
        "ok": True,
        "ultimo_guardado": ultimo_guardado,
        "nuevo_ultimo_id": resp["ultimo_id"],
        "total_nuevos": len(nuevos),
        "por_obra": {oid: sorted(tids) for oid, tids in por_obra.items()},
    }
