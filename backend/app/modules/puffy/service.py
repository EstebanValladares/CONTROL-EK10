"""Servicio espejo HTTP para Puffy Web (sesiones por usuario en SQLite + chat/acciones)."""
from __future__ import annotations

import asyncio
from datetime import datetime, timezone
import json
import os
from typing import Any

import httpx

from app.core.sqlite_store import get_sqlite_conn


def _base_url() -> str:
    return os.getenv("PUFFY_URL", "https://apps.grupovelas.com/puffy").rstrip("/")


def _headers(base_url: str) -> dict[str, str]:
    origin = base_url.split("/puffy")[0] if "/puffy" in base_url else base_url
    return {
        "X-Puffy": "1",
        "Origin": origin,
        "Referer": f"{base_url}/",
    }


def _ensure_tables() -> None:
    with get_sqlite_conn() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS puffy_sesiones (
                ek10_uid TEXT PRIMARY KEY,
                puffy_usuario TEXT NOT NULL DEFAULT '',
                cookies_json TEXT NOT NULL DEFAULT '{}',
                perfil_json TEXT NOT NULL DEFAULT '{}',
                actualizado_en TEXT NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS puffy_mensajes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                ek10_uid TEXT NOT NULL,
                rol TEXT NOT NULL,
                texto TEXT NOT NULL,
                acciones_json TEXT NOT NULL DEFAULT '[]',
                creado_en TEXT NOT NULL
            )
            """
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_puffy_msg_uid ON puffy_mensajes(ek10_uid, id)"
        )
        conn.commit()


def _guardar_sesion_sync(
    ek10_uid: str,
    puffy_usuario: str,
    cookies: dict[str, str],
    perfil: dict[str, Any],
) -> None:
    _ensure_tables()
    ahora = datetime.now(timezone.utc).isoformat()
    with get_sqlite_conn() as conn:
        conn.execute(
            """
            INSERT INTO puffy_sesiones (ek10_uid, puffy_usuario, cookies_json, perfil_json, actualizado_en)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(ek10_uid) DO UPDATE SET
                puffy_usuario = excluded.puffy_usuario,
                cookies_json = excluded.cookies_json,
                perfil_json = excluded.perfil_json,
                actualizado_en = excluded.actualizado_en
            """,
            (
                ek10_uid,
                puffy_usuario,
                json.dumps(cookies, ensure_ascii=False),
                json.dumps(perfil, ensure_ascii=False),
                ahora,
            ),
        )
        conn.commit()


def _leer_sesion_sync(ek10_uid: str) -> dict[str, Any] | None:
    _ensure_tables()
    with get_sqlite_conn() as conn:
        row = conn.execute(
            "SELECT * FROM puffy_sesiones WHERE ek10_uid = ?",
            (ek10_uid,),
        ).fetchone()
        if not row:
            return None
        return {
            "puffy_usuario": row["puffy_usuario"],
            "cookies": json.loads(row["cookies_json"] or "{}"),
            "perfil": json.loads(row["perfil_json"] or "{}"),
            "actualizado_en": row["actualizado_en"],
        }


def _borrar_sesion_sync(ek10_uid: str) -> None:
    _ensure_tables()
    with get_sqlite_conn() as conn:
        conn.execute("DELETE FROM puffy_sesiones WHERE ek10_uid = ?", (ek10_uid,))
        conn.commit()


def _agregar_mensaje_sync(
    ek10_uid: str,
    rol: str,
    texto: str,
    acciones: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    _ensure_tables()
    ahora = datetime.now(timezone.utc).isoformat()
    acc_list = acciones or []
    with get_sqlite_conn() as conn:
        cur = conn.execute(
            """
            INSERT INTO puffy_mensajes (ek10_uid, rol, texto, acciones_json, creado_en)
            VALUES (?, ?, ?, ?, ?)
            """,
            (ek10_uid, rol, texto, json.dumps(acc_list, ensure_ascii=False), ahora),
        )
        msg_id = int(cur.lastrowid or 0)
        conn.commit()
    return {
        "id": msg_id,
        "rol": rol,
        "texto": texto,
        "acciones": acc_list,
        "creado_en": ahora,
    }


def _listar_mensajes_sync(ek10_uid: str, limit: int = 100) -> list[dict[str, Any]]:
    _ensure_tables()
    with get_sqlite_conn() as conn:
        rows = conn.execute(
            """
            SELECT * FROM (
                SELECT * FROM puffy_mensajes WHERE ek10_uid = ? ORDER BY id DESC LIMIT ?
            ) ORDER BY id ASC
            """,
            (ek10_uid, limit),
        ).fetchall()
    out: list[dict[str, Any]] = []
    for r in rows:
        try:
            acciones = json.loads(r["acciones_json"] or "[]")
        except Exception:
            acciones = []
        out.append(
            {
                "id": int(r["id"]),
                "rol": r["rol"],
                "texto": r["texto"],
                "acciones": acciones if isinstance(acciones, list) else [],
                "creado_en": r["creado_en"],
            }
        )
    return out


def _limpiar_historial_sync(ek10_uid: str) -> int:
    _ensure_tables()
    with get_sqlite_conn() as conn:
        cur = conn.execute("DELETE FROM puffy_mensajes WHERE ek10_uid = ?", (ek10_uid,))
        conn.commit()
        return int(cur.rowcount or 0)


def _extraer_error(res: httpx.Response, default_msg: str) -> str:
    try:
        data = res.json()
        if isinstance(data, dict):
            return str(data.get("detail") or data.get("error") or data.get("mensaje") or default_msg)
    except Exception:
        pass
    return res.text[:250] or default_msg


async def _obtener_historial_remoto(client: httpx.AsyncClient, base: str) -> list[dict[str, Any]]:
    """Jala los mensajes reales de la conversación del usuario desde GET /api/chat en Puffy."""
    try:
        r = await client.get(f"{base}/api/chat", headers=_headers(base), timeout=12.0)
        if r.status_code != 200:
            return []
        data = r.json()
        raw_msgs = data.get("mensajes") if isinstance(data, dict) else []
        if not isinstance(raw_msgs, list):
            return []
        out: list[dict[str, Any]] = []
        for idx, m in enumerate(raw_msgs, start=1):
            if not isinstance(m, dict):
                continue
            de = str(m.get("de") or "").strip().lower()
            rol = "user" if de in ("yo", "user", "usuario") else "puffy"
            acciones = m.get("acciones") if isinstance(m.get("acciones"), list) else []
            out.append(
                {
                    "id": m.get("id") or idx,
                    "rol": rol,
                    "texto": str(m.get("texto") or ""),
                    "acciones": acciones,
                    "creado_en": str(m.get("fecha") or ""),
                }
            )
        return out
    except Exception:
        return []


async def puffy_entrar(ek10_uid: str, usuario: str, clave: str) -> dict[str, Any]:
    u = usuario.strip()
    if not u or not clave:
        raise ValueError("Ingresa usuario y contraseña de Puffy.")

    base = _base_url()
    headers = _headers(base)
    async with httpx.AsyncClient(timeout=20.0) as client:
        res = await client.post(
            f"{base}/api/entrar",
            json={"usuario": u, "clave": clave},
            headers=headers,
        )
        if res.status_code != 200:
            raise PermissionError(_extraer_error(res, f"Error al entrar a Puffy (HTTP {res.status_code})."))

        cookies = dict(client.cookies)
        perfil: dict[str, Any] = {"usuario": u}
        try:
            yo_res = await client.get(f"{base}/api/yo", headers=headers, timeout=8.0)
            if yo_res.status_code == 200 and isinstance(yo_res.json(), dict):
                perfil = yo_res.json()
        except Exception:
            pass
        remotos = await _obtener_historial_remoto(client, base)

    await asyncio.to_thread(_guardar_sesion_sync, ek10_uid, u, cookies, perfil)
    mensajes = remotos if remotos else await asyncio.to_thread(_listar_mensajes_sync, ek10_uid, 100)
    return {
        "ok": True,
        "conectado": True,
        "puffy_usuario": u,
        "perfil": perfil,
        "mensajes": mensajes,
    }


async def puffy_estado(ek10_uid: str) -> dict[str, Any]:
    sesion = await asyncio.to_thread(_leer_sesion_sync, ek10_uid)
    mensajes = await asyncio.to_thread(_listar_mensajes_sync, ek10_uid, 100)
    if not sesion or not sesion.get("cookies"):
        return {
            "ok": True,
            "conectado": False,
            "puffy_usuario": "",
            "perfil": None,
            "mensajes": mensajes,
        }

    base = _base_url()
    headers = _headers(base)
    try:
        async with httpx.AsyncClient(timeout=12.0) as client:
            client.cookies.update(sesion["cookies"])
            yo_res = await client.get(f"{base}/api/yo", headers=headers)
            if yo_res.status_code == 200:
                perfil = yo_res.json() if isinstance(yo_res.json(), dict) else sesion.get("perfil")
                remotos = await _obtener_historial_remoto(client, base)
                return {
                    "ok": True,
                    "conectado": True,
                    "puffy_usuario": sesion.get("puffy_usuario", ""),
                    "perfil": perfil,
                    "mensajes": remotos if remotos else mensajes,
                }
            if yo_res.status_code == 401:
                await asyncio.to_thread(_borrar_sesion_sync, ek10_uid)
                return {
                    "ok": True,
                    "conectado": False,
                    "puffy_usuario": "",
                    "perfil": None,
                    "mensajes": mensajes,
                }
    except Exception:
        pass

    return {
        "ok": True,
        "conectado": True,
        "puffy_usuario": sesion.get("puffy_usuario", ""),
        "perfil": sesion.get("perfil"),
        "mensajes": mensajes,
    }


async def puffy_salir(ek10_uid: str) -> dict[str, Any]:
    sesion = await asyncio.to_thread(_leer_sesion_sync, ek10_uid)
    if sesion and sesion.get("cookies"):
        base = _base_url()
        try:
            async with httpx.AsyncClient(timeout=6.0) as client:
                client.cookies.update(sesion["cookies"])
                await client.post(f"{base}/api/salir", headers=_headers(base))
        except Exception:
            pass
    await asyncio.to_thread(_borrar_sesion_sync, ek10_uid)
    return {"ok": True, "conectado": False}


async def puffy_chat(ek10_uid: str, texto: str) -> dict[str, Any]:
    msg_texto = texto.strip()
    if not msg_texto:
        raise ValueError("Escribe un mensaje para Puffy.")

    sesion = await asyncio.to_thread(_leer_sesion_sync, ek10_uid)
    if not sesion or not sesion.get("cookies"):
        raise PermissionError("Sesión de Puffy no iniciada. Inicia sesión primero.")

    base = _base_url()
    headers = _headers(base)
    async with httpx.AsyncClient(timeout=60.0) as client:
        client.cookies.update(sesion["cookies"])
        res = await client.post(
            f"{base}/api/chat",
            json={"texto": msg_texto},
            headers=headers,
        )
        if res.status_code == 401:
            await asyncio.to_thread(_borrar_sesion_sync, ek10_uid)
            raise PermissionError("Tu sesión en Puffy expiró. Vuelve a iniciar sesión.")
        if res.status_code != 200:
            raise RuntimeError(_extraer_error(res, f"Error de Puffy (HTTP {res.status_code})."))

        data = res.json() if res.headers.get("content-type", "").startswith("application/json") else {}
        respuesta = str(data.get("respuesta") or data.get("mensaje") or "").strip() or "Sin respuesta."
        acciones = data.get("acciones") if isinstance(data.get("acciones"), list) else []

        # Actualizar cookies si el servidor rotó alguna
        nuevas_cookies = {**sesion["cookies"], **dict(client.cookies)}
        if nuevas_cookies != sesion["cookies"]:
            await asyncio.to_thread(
                _guardar_sesion_sync,
                ek10_uid,
                sesion.get("puffy_usuario", ""),
                nuevas_cookies,
                sesion.get("perfil") or {},
            )

    user_msg = await asyncio.to_thread(_agregar_mensaje_sync, ek10_uid, "user", msg_texto, [])
    puffy_msg = await asyncio.to_thread(_agregar_mensaje_sync, ek10_uid, "puffy", respuesta, acciones)

    return {
        "ok": True,
        "respuesta": respuesta,
        "acciones": acciones,
        "usuario_msg": user_msg,
        "puffy_msg": puffy_msg,
    }


async def puffy_confirmar_accion(
    ek10_uid: str,
    accion_id: str,
    seleccion: Any = None,
) -> dict[str, Any]:
    sesion = await asyncio.to_thread(_leer_sesion_sync, ek10_uid)
    if not sesion or not sesion.get("cookies"):
        raise PermissionError("Sesión de Puffy no iniciada.")

    base = _base_url()
    headers = _headers(base)
    async with httpx.AsyncClient(timeout=60.0) as client:
        client.cookies.update(sesion["cookies"])
        res = await client.post(
            f"{base}/api/acciones/{accion_id}/confirmar",
            json={"seleccion": seleccion},
            headers=headers,
        )
        if res.status_code == 401:
            await asyncio.to_thread(_borrar_sesion_sync, ek10_uid)
            raise PermissionError("Tu sesión en Puffy expiró. Vuelve a iniciar sesión.")
        if res.status_code != 200:
            raise RuntimeError(_extraer_error(res, f"No se pudo confirmar la acción (HTTP {res.status_code})."))
        data = res.json()

    respuesta = str(data.get("respuesta") or data.get("mensaje") or "Acción confirmada.").strip()
    puffy_msg = await asyncio.to_thread(_agregar_mensaje_sync, ek10_uid, "puffy", respuesta, [])
    return {"ok": True, "respuesta": respuesta, "puffy_msg": puffy_msg, "raw": data}


async def puffy_limpiar_historial(ek10_uid: str) -> dict[str, Any]:
    eliminados = await asyncio.to_thread(_limpiar_historial_sync, ek10_uid)
    return {"ok": True, "eliminados": eliminados}


async def puffy_nueva_conversacion(ek10_uid: str) -> dict[str, Any]:
    sesion = await asyncio.to_thread(_leer_sesion_sync, ek10_uid)
    if not sesion or not sesion.get("cookies"):
        raise PermissionError("Sesión de Puffy no iniciada.")

    base = _base_url()
    headers = _headers(base)
    async with httpx.AsyncClient(timeout=15.0) as client:
        client.cookies.update(sesion["cookies"])
        res = await client.post(f"{base}/api/chat/nueva", headers=headers)
        if res.status_code == 401:
            await asyncio.to_thread(_borrar_sesion_sync, ek10_uid)
            raise PermissionError("Tu sesión en Puffy expiró. Vuelve a iniciar sesión.")
        if res.status_code != 200:
            raise RuntimeError(_extraer_error(res, f"No se pudo iniciar nueva conversación (HTTP {res.status_code})."))

    await asyncio.to_thread(_limpiar_historial_sync, ek10_uid)
    return {"ok": True, "mensaje": "Nueva conversación iniciada en Puffy."}


async def puffy_apartados(ek10_uid: str) -> dict[str, Any]:
    sesion = await asyncio.to_thread(_leer_sesion_sync, ek10_uid)
    if not sesion or not sesion.get("cookies"):
        raise PermissionError("Sesión de Puffy no iniciada.")

    base = _base_url()
    headers = _headers(base)

    async def _fetch(client: httpx.AsyncClient, path: str, default: Any) -> Any:
        try:
            r = await client.get(f"{base}{path}", headers=headers, timeout=10.0)
            if r.status_code == 401:
                raise PermissionError("Tu sesión en Puffy expiró. Vuelve a iniciar sesión.")
            if r.status_code == 200:
                return r.json()
        except PermissionError:
            raise
        except Exception:
            pass
        return default

    async with httpx.AsyncClient(timeout=15.0) as client:
        client.cookies.update(sesion["cookies"])
        try:
            avisos, acciones, notas, bitacora, actividades = await asyncio.gather(
                _fetch(client, "/api/avisos", {"no_leidas": 0, "avisos": []}),
                _fetch(client, "/api/acciones", []),
                _fetch(client, "/api/notas", []),
                _fetch(client, "/api/bitacora", []),
                _fetch(client, "/api/actividades", []),
            )
        except PermissionError:
            await asyncio.to_thread(_borrar_sesion_sync, ek10_uid)
            raise

    return {
        "ok": True,
        "avisos": avisos if isinstance(avisos, dict) else {"no_leidas": 0, "avisos": []},
        "acciones": acciones if isinstance(acciones, list) else [],
        "notas": notas if isinstance(notas, list) else [],
        "bitacora": bitacora if isinstance(bitacora, list) else [],
        "actividades": actividades if isinstance(actividades, list) else [],
    }


async def puffy_marcar_avisos_leidas(ek10_uid: str, ids: list[Any]) -> dict[str, Any]:
    sesion = await asyncio.to_thread(_leer_sesion_sync, ek10_uid)
    if not sesion or not sesion.get("cookies"):
        raise PermissionError("Sesión de Puffy no iniciada.")

    base = _base_url()
    headers = _headers(base)
    async with httpx.AsyncClient(timeout=10.0) as client:
        client.cookies.update(sesion["cookies"])
        res = await client.post(
            f"{base}/api/avisos/leidas",
            json={"ids": ids},
            headers=headers,
        )
        if res.status_code == 401:
            await asyncio.to_thread(_borrar_sesion_sync, ek10_uid)
            raise PermissionError("Tu sesión en Puffy expiró.")
        if res.status_code != 200:
            raise RuntimeError(_extraer_error(res, f"Error marcando avisos (HTTP {res.status_code})."))
        return res.json() if isinstance(res.json(), dict) else {"ok": True}


async def puffy_cambiar_clave(ek10_uid: str, actual: str, nueva: str) -> dict[str, Any]:
    sesion = await asyncio.to_thread(_leer_sesion_sync, ek10_uid)
    if not sesion or not sesion.get("cookies"):
        raise PermissionError("Sesión de Puffy no iniciada.")
    if not actual or not nueva:
        raise ValueError("Ingresa la contraseña actual y la nueva.")

    base = _base_url()
    headers = _headers(base)
    async with httpx.AsyncClient(timeout=15.0) as client:
        client.cookies.update(sesion["cookies"])
        res = await client.post(
            f"{base}/api/clave",
            json={"actual": actual, "nueva": nueva},
            headers=headers,
        )
        if res.status_code == 401:
            await asyncio.to_thread(_borrar_sesion_sync, ek10_uid)
            raise PermissionError("Tu sesión en Puffy expiró.")
        if res.status_code != 200:
            raise RuntimeError(_extraer_error(res, f"No se pudo cambiar la contraseña (HTTP {res.status_code})."))
    return {"ok": True, "mensaje": "Contraseña actualizada en Puffy."}
