"""Servicio de Chat de Equipo en tiempo real para EK10 (canal general, DM 1 a 1, presencia y borrado)."""
import datetime
import os
from pathlib import Path
import sqlite3
import threading
import time
from typing import Any

from app.core.firebase_client import FirebaseClient

_BACKEND_DIR = Path(__file__).resolve().parents[3]
_DB_PATH = _BACKEND_DIR / "data" / "chat_equipo.db"

_ONLINE_TTL_SECONDS = 90.0
_LOGIN_USERS_TTL_SECONDS = 300.0
_TYPING_TTL_SECONDS = 4.5
_TZ_MX = datetime.timezone(datetime.timedelta(hours=-6))

_db_lock = threading.RLock()
_db_initialized = False
_login_users_cache: tuple[float, list[dict[str, Any]]] = (0.0, [])
_typing_lock = threading.Lock()
_typing_state: dict[tuple[str, str], tuple[float, str]] = {}


def canal_directo_id(user1: str, user2: str) -> str:
    """Genera un ID canónico determinista para un chat privado 1 a 1."""
    u1 = str(user1 or "").strip().lower()
    u2 = str(user2 or "").strip().lower()
    return f"dm_{min(u1, u2)}__{max(u1, u2)}"


def _get_conn() -> sqlite3.Connection:
    global _db_initialized
    os.makedirs(_DB_PATH.parent, exist_ok=True)
    conn = sqlite3.connect(str(_DB_PATH), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    if not _db_initialized:
        with _db_lock:
            if not _db_initialized:
                conn.execute("PRAGMA journal_mode=WAL")
                conn.execute(
                    """
                    CREATE TABLE IF NOT EXISTS mensajes (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        canal TEXT NOT NULL,
                        remitente_id TEXT NOT NULL,
                        remitente_nombre TEXT NOT NULL,
                        remitente_rol TEXT DEFAULT 'cliente',
                        destinatario_id TEXT DEFAULT '',
                        destinatario_nombre TEXT DEFAULT '',
                        texto TEXT NOT NULL,
                        timestamp REAL NOT NULL,
                        fecha_hora TEXT NOT NULL,
                        leido INTEGER DEFAULT 0,
                        reply_to_id INTEGER DEFAULT NULL,
                        reply_to_nombre TEXT DEFAULT '',
                        reply_to_texto TEXT DEFAULT ''
                    )
                    """
                )
                cols_existentes = {
                    str(r["name"])
                    for r in conn.execute("PRAGMA table_info(mensajes)").fetchall()
                }
                if "reply_to_id" not in cols_existentes:
                    conn.execute("ALTER TABLE mensajes ADD COLUMN reply_to_id INTEGER DEFAULT NULL")
                if "reply_to_nombre" not in cols_existentes:
                    conn.execute("ALTER TABLE mensajes ADD COLUMN reply_to_nombre TEXT DEFAULT ''")
                if "reply_to_texto" not in cols_existentes:
                    conn.execute("ALTER TABLE mensajes ADD COLUMN reply_to_texto TEXT DEFAULT ''")
                conn.execute("CREATE INDEX IF NOT EXISTS idx_chat_canal_id ON mensajes(canal, id)")
                conn.execute("CREATE INDEX IF NOT EXISTS idx_chat_dest_leido ON mensajes(destinatario_id, leido)")
                conn.execute(
                    """
                    CREATE TABLE IF NOT EXISTS usuarios_presencia (
                        usuario_id TEXT PRIMARY KEY,
                        nombre TEXT NOT NULL,
                        rol TEXT DEFAULT 'cliente',
                        ultima_actividad REAL NOT NULL,
                        fecha_conexion TEXT NOT NULL
                    )
                    """
                )
                conn.execute(
                    """
                    CREATE TABLE IF NOT EXISTS chat_lectura_general (
                        usuario_id TEXT PRIMARY KEY,
                        ultimo_id_leido INTEGER NOT NULL DEFAULT 0
                    )
                    """
                )
                conn.execute(
                    """
                    CREATE TABLE IF NOT EXISTS chat_preferencias_usuario (
                        usuario_id TEXT PRIMARY KEY,
                        tema_id TEXT NOT NULL DEFAULT 'indigo',
                        actualizado_en TEXT DEFAULT ''
                    )
                    """
                )
                conn.commit()
                _db_initialized = True
    return conn


def _general_unread_count_conn(conn: sqlite3.Connection, uid: str) -> int:
    if not uid:
        return 0
    row = conn.execute(
        "SELECT ultimo_id_leido FROM chat_lectura_general WHERE usuario_id = ?",
        (uid,),
    ).fetchone()
    last_read = int(row[0]) if row else 0
    return int(
        conn.execute(
            "SELECT COUNT(*) FROM mensajes WHERE canal = 'general' AND id > ? AND remitente_id != ?",
            (last_read, uid),
        ).fetchone()[0]
        or 0
    )


def _mark_general_read_conn(conn: sqlite3.Connection, uid: str, max_id: int | None = None) -> None:
    if not uid:
        return
    if max_id is None:
        row = conn.execute("SELECT COALESCE(MAX(id), 0) FROM mensajes WHERE canal = 'general'").fetchone()
        max_id = int(row[0] or 0) if row else 0
    if max_id <= 0:
        return
    conn.execute(
        """
        INSERT INTO chat_lectura_general (usuario_id, ultimo_id_leido)
        VALUES (?, ?)
        ON CONFLICT(usuario_id) DO UPDATE SET
            ultimo_id_leido = MAX(chat_lectura_general.ultimo_id_leido, excluded.ultimo_id_leido)
        """,
        (uid, max_id),
    )


def registrar_escribiendo_sync(
    canal: str,
    usuario_id: str,
    nombre: str,
    activo: bool = True,
    destinatario_id: str = "",
) -> dict[str, Any]:
    uid = str(usuario_id or "").strip().lower()
    if not uid:
        return {"ok": True}
    dest = str(destinatario_id or "").strip().lower()
    canal_limpio = canal_directo_id(uid, dest) if dest else (str(canal or "general").strip().lower() or "general")
    ahora = time.monotonic()
    with _typing_lock:
        expiradas = [k for k, (exp, _) in _typing_state.items() if exp <= ahora]
        for k in expiradas:
            _typing_state.pop(k, None)
        if activo:
            _typing_state[(canal_limpio, uid)] = (ahora + _TYPING_TTL_SECONDS, str(nombre or uid.title()).strip())
        else:
            _typing_state.pop((canal_limpio, uid), None)
    return {"ok": True}


def obtener_escribiendo_canal_sync(canal: str, usuario_actual_id: str) -> list[dict[str, str]]:
    uid = str(usuario_actual_id or "").strip().lower()
    canal_limpio = str(canal or "general").strip().lower() or "general"
    ahora = time.monotonic()
    activos: list[dict[str, str]] = []
    with _typing_lock:
        expiradas = [k for k, (exp, _) in _typing_state.items() if exp <= ahora]
        for k in expiradas:
            _typing_state.pop(k, None)
        for (c, u), (_, nom) in _typing_state.items():
            if c == canal_limpio and u != uid:
                activos.append({"usuario_id": u, "nombre": nom})
    return activos


def _obtener_escribiendo_mapa_sync(usuario_actual_id: str) -> dict[str, list[dict[str, str]]]:
    uid = str(usuario_actual_id or "").strip().lower()
    ahora = time.monotonic()
    mapa: dict[str, list[dict[str, str]]] = {}
    with _typing_lock:
        expiradas = [k for k, (exp, _) in _typing_state.items() if exp <= ahora]
        for k in expiradas:
            _typing_state.pop(k, None)
        for (c, u), (_, nom) in _typing_state.items():
            if u != uid:
                mapa.setdefault(c, []).append({"usuario_id": u, "nombre": nom})
    return mapa


def invalidate_login_users_cache() -> None:
    """Invalida la caché en memoria del directorio de usuarios LOGIN."""
    global _login_users_cache
    _login_users_cache = (0.0, [])


def _fetch_login_users_cached() -> list[dict[str, Any]]:
    """Lee usuarios activos de la colección LOGIN en Firestore (caché 60s)."""
    global _login_users_cache
    ahora = time.monotonic()
    if _login_users_cache[1] and (ahora - _login_users_cache[0]) < _LOGIN_USERS_TTL_SECONDS:
        return _login_users_cache[1]

    db = FirebaseClient.get_db()
    if db is None:
        return _login_users_cache[1]

    try:
        items: list[dict[str, Any]] = []
        for doc in db.collection("LOGIN").stream():
            d = doc.to_dict() or {}
            if not d.get("activo", True):
                continue
            uid = str(d.get("username") or doc.id).strip().lower()
            if not uid:
                continue
            items.append(
                {
                    "usuario_id": uid,
                    "nombre": str(d.get("nombre") or uid.title()).strip(),
                    "rol": str(d.get("rol") or "cliente").strip(),
                }
            )
        FirebaseClient.clear_quota_exceeded()
        _login_users_cache = (ahora, items)
        return items
    except Exception as exc:
        FirebaseClient.mark_quota_exceeded(exc)
        print(f"[Chat] Aviso leyendo usuarios LOGIN de Firestore: {exc}")
        return _login_users_cache[1]


def registrar_presencia_sync(usuario_id: str, nombre: str, rol: str = "cliente") -> dict[str, Any]:
    uid = str(usuario_id or "").strip().lower()
    if not uid:
        return {"ok": False}
    nom = str(nombre or uid.title()).strip()
    ahora_ts = time.time()
    ahora_str = datetime.datetime.now(_TZ_MX).strftime("%Y-%m-%d %H:%M:%S")
    with _db_lock:
        conn = _get_conn()
        try:
            conn.execute(
                """
                INSERT INTO usuarios_presencia (usuario_id, nombre, rol, ultima_actividad, fecha_conexion)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(usuario_id) DO UPDATE SET
                    nombre = excluded.nombre,
                    rol = excluded.rol,
                    ultima_actividad = excluded.ultima_actividad,
                    fecha_conexion = excluded.fecha_conexion
                """,
                (uid, nom, rol, ahora_ts, ahora_str),
            )
            conn.commit()
            return {"ok": True}
        finally:
            conn.close()


def marcar_offline_sync(usuario_id: str) -> dict[str, Any]:
    uid = str(usuario_id or "").strip().lower()
    if not uid:
        return {"ok": True}
    with _db_lock:
        conn = _get_conn()
        try:
            conn.execute(
                "UPDATE usuarios_presencia SET ultima_actividad = 0 WHERE usuario_id = ?",
                (uid,),
            )
            conn.commit()
            return {"ok": True}
        finally:
            conn.close()


def _format_hora(ts: float) -> str:
    try:
        return datetime.datetime.fromtimestamp(ts, tz=_TZ_MX).strftime("%I:%M %p").lstrip("0")
    except Exception:
        return ""


def obtener_usuarios_y_canales_sync(usuario_actual_id: str) -> dict[str, Any]:
    """Devuelve todos los usuarios de EK10 (Firestore LOGIN + presencia) con estado en línea y no leídos."""
    uid = str(usuario_actual_id or "").strip().lower()
    ahora_ts = time.time()
    umbral_online = ahora_ts - _ONLINE_TTL_SECONDS

    login_users = _fetch_login_users_cached()

    with _db_lock:
        conn = _get_conn()
        try:
            pres_rows = conn.execute("SELECT * FROM usuarios_presencia").fetchall()
            unread_rows = conn.execute(
                """
                SELECT remitente_id, COUNT(*) AS cnt
                FROM mensajes
                WHERE destinatario_id = ? AND leido = 0
                GROUP BY remitente_id
                """,
                (uid,),
            ).fetchall()
            dm_last_rows = conn.execute(
                """
                SELECT m.canal, m.remitente_id, m.destinatario_id, m.texto, m.timestamp
                FROM mensajes m
                INNER JOIN (
                    SELECT canal, MAX(id) AS max_id
                    FROM mensajes
                    WHERE canal LIKE 'dm_%' AND (remitente_id = ? OR destinatario_id = ?)
                    GROUP BY canal
                ) u ON m.id = u.max_id
                """,
                (uid, uid),
            ).fetchall()
            gen_last = conn.execute(
                "SELECT texto, remitente_nombre, timestamp FROM mensajes WHERE canal = 'general' ORDER BY id DESC LIMIT 1"
            ).fetchone()
            gen_count = conn.execute(
                "SELECT COUNT(*) FROM mensajes WHERE canal = 'general'"
            ).fetchone()[0]
            gen_unread = _general_unread_count_conn(conn, uid)
        finally:
            conn.close()

    typing_map = _obtener_escribiendo_mapa_sync(uid)

    unread_map = {str(r["remitente_id"]).lower(): int(r["cnt"]) for r in unread_rows}
    dm_last_map: dict[str, dict[str, Any]] = {}
    for r in dm_last_rows:
        rem = str(r["remitente_id"]).lower()
        dest = str(r["destinatario_id"]).lower()
        otro = dest if rem == uid else rem
        dm_last_map[otro] = {
            "texto": r["texto"],
            "timestamp": float(r["timestamp"]),
            "hora_corta": _format_hora(float(r["timestamp"])),
            "es_mio": rem == uid,
        }

    merged: dict[str, dict[str, Any]] = {}
    for lu in login_users:
        k = lu["usuario_id"]
        merged[k] = {
            "usuario_id": k,
            "nombre": lu["nombre"],
            "rol": lu["rol"],
            "en_linea": False,
            "ultima_actividad": 0.0,
            "fecha_conexion": "",
        }

    for pr in pres_rows:
        k = str(pr["usuario_id"]).strip().lower()
        if not k:
            continue
        act = float(pr["ultima_actividad"] or 0.0)
        base = merged.get(k) or {"usuario_id": k, "nombre": pr["nombre"], "rol": pr["rol"]}
        merged[k] = {
            "usuario_id": k,
            "nombre": str(pr["nombre"] or base["nombre"]),
            "rol": str(pr["rol"] or base["rol"]),
            "en_linea": act >= umbral_online,
            "ultima_actividad": act,
            "fecha_conexion": pr["fecha_conexion"] or "",
        }

    usuarios_lista: list[dict[str, Any]] = []
    for k, u in merged.items():
        if k == uid:
            continue
        last_dm = dm_last_map.get(k)
        canal_dm = canal_directo_id(uid, k)
        usuarios_lista.append(
            {
                **u,
                "canal": canal_dm,
                "no_leidos": unread_map.get(k, 0),
                "escribiendo": bool(typing_map.get(canal_dm)),
                "ultimo_texto": last_dm["texto"] if last_dm else "",
                "ultimo_timestamp": last_dm["timestamp"] if last_dm else 0.0,
                "hora_corta": last_dm["hora_corta"] if last_dm else "",
                "ultimo_es_mio": last_dm["es_mio"] if last_dm else False,
            }
        )

    usuarios_lista.sort(
        key=lambda x: (
            0 if x["escribiendo"] else 1,
            0 if x["no_leidos"] > 0 else 1,
            0 if x["en_linea"] else 1,
            -float(x["ultimo_timestamp"] or 0.0),
            x["nombre"].lower(),
        )
    )

    total_en_linea = sum(1 for u in usuarios_lista if u["en_linea"]) + (1 if uid else 0)
    return {
        "ok": True,
        "general": {
            "canal": "general",
            "total_mensajes": int(gen_count or 0),
            "no_leidos": gen_unread,
            "escribiendo": typing_map.get("general", []),
            "ultimo_texto": gen_last["texto"] if gen_last else "",
            "ultimo_remitente": gen_last["remitente_nombre"] if gen_last else "",
            "hora_corta": _format_hora(float(gen_last["timestamp"])) if gen_last else "",
        },
        "total_en_linea": total_en_linea,
        "usuarios": usuarios_lista,
    }


def obtener_mensajes_sync(
    canal: str,
    usuario_actual_id: str,
    desde_id: int = 0,
    limite: int = 100,
) -> list[dict[str, Any]]:
    canal_limpio = str(canal or "general").strip().lower() or "general"
    uid = str(usuario_actual_id or "").strip().lower()

    if canal_limpio.startswith("dm_"):
        partes = canal_limpio[3:].split("__")
        if len(partes) == 2 and uid not in (partes[0].lower(), partes[1].lower()):
            return []

    with _db_lock:
        conn = _get_conn()
        try:
            if desde_id > 0:
                filas = conn.execute(
                    "SELECT * FROM mensajes WHERE canal = ? AND id > ? ORDER BY id ASC LIMIT ?",
                    (canal_limpio, desde_id, limite),
                ).fetchall()
            else:
                filas = conn.execute(
                    """
                    SELECT * FROM (
                        SELECT * FROM mensajes WHERE canal = ? ORDER BY id DESC LIMIT ?
                    ) ORDER BY id ASC
                    """,
                    (canal_limpio, limite),
                ).fetchall()

            # Marcar como leídos los mensajes dirigidos al usuario actual en este canal
            if canal_limpio.startswith("dm_") and uid:
                conn.execute(
                    "UPDATE mensajes SET leido = 1 WHERE canal = ? AND destinatario_id = ? AND leido = 0",
                    (canal_limpio, uid),
                )
                conn.commit()
            elif canal_limpio == "general" and uid:
                _mark_general_read_conn(conn, uid)
                conn.commit()
        finally:
            conn.close()

    def _build_reply(row: sqlite3.Row) -> dict[str, Any] | None:
        rid = row["reply_to_id"]
        if rid is None:
            return None
        return {
            "id": int(rid),
            "remitente_nombre": str(row["reply_to_nombre"] or ""),
            "texto": str(row["reply_to_texto"] or ""),
        }

    return [
        {
            "id": int(f["id"]),
            "canal": f["canal"],
            "remitente_id": f["remitente_id"],
            "remitente_nombre": f["remitente_nombre"],
            "remitente_rol": f["remitente_rol"],
            "destinatario_id": f["destinatario_id"],
            "destinatario_nombre": f["destinatario_nombre"],
            "texto": f["texto"],
            "timestamp": float(f["timestamp"]),
            "fecha_hora": f["fecha_hora"],
            "hora_corta": _format_hora(float(f["timestamp"])),
            "leido": bool(f["leido"]),
            "reply_to": _build_reply(f),
        }
        for f in filas
    ]


def enviar_mensaje_sync(
    canal: str,
    remitente_id: str,
    remitente_nombre: str,
    remitente_rol: str,
    texto: str,
    destinatario_id: str = "",
    destinatario_nombre: str = "",
    reply_to_id: int | None = None,
    reply_to_nombre: str = "",
    reply_to_texto: str = "",
) -> dict[str, Any]:
    texto_limpio = str(texto or "").strip()
    if not texto_limpio:
        return {"ok": False, "error": "El mensaje no puede estar vacío."}

    uid = str(remitente_id or "").strip().lower()
    dest_id = str(destinatario_id or "").strip().lower()
    canal_limpio = str(canal or "general").strip().lower() or "general"
    if dest_id:
        canal_limpio = canal_directo_id(uid, dest_id)

    ahora = datetime.datetime.now(_TZ_MX)
    ts = time.time()
    fecha_hora = ahora.strftime("%Y-%m-%d %H:%M:%S")

    r_id: int | None = int(reply_to_id) if reply_to_id else None
    r_nom = str(reply_to_nombre or "").strip()[:160]
    r_txt = str(reply_to_texto or "").strip()[:220]

    with _db_lock:
        conn = _get_conn()
        try:
            if r_id is not None:
                orig = conn.execute(
                    "SELECT remitente_nombre, texto FROM mensajes WHERE id = ? AND canal = ?",
                    (r_id, canal_limpio),
                ).fetchone()
                if orig is not None:
                    r_nom = str(orig["remitente_nombre"] or r_nom).strip()[:160]
                    r_txt = str(orig["texto"] or r_txt).strip()[:220]
            cur = conn.execute(
                """
                INSERT INTO mensajes (
                    canal, remitente_id, remitente_nombre, remitente_rol,
                    destinatario_id, destinatario_nombre, texto, timestamp, fecha_hora, leido,
                    reply_to_id, reply_to_nombre, reply_to_texto
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?, ?, ?)
                """,
                (
                    canal_limpio,
                    uid,
                    remitente_nombre,
                    remitente_rol,
                    dest_id,
                    destinatario_nombre,
                    texto_limpio,
                    ts,
                    fecha_hora,
                    r_id,
                    r_nom,
                    r_txt,
                ),
            )
            msg_id = int(cur.lastrowid or 0)
            if canal_limpio == "general" and uid and msg_id > 0:
                _mark_general_read_conn(conn, uid, msg_id)
            conn.commit()
        finally:
            conn.close()

    with _typing_lock:
        _typing_state.pop((canal_limpio, uid), None)

    return {
        "ok": True,
        "mensaje": {
            "id": msg_id,
            "canal": canal_limpio,
            "remitente_id": uid,
            "remitente_nombre": remitente_nombre,
            "remitente_rol": remitente_rol,
            "destinatario_id": dest_id,
            "destinatario_nombre": destinatario_nombre,
            "texto": texto_limpio,
            "timestamp": ts,
            "fecha_hora": fecha_hora,
            "hora_corta": _format_hora(ts),
            "leido": False,
            "reply_to": (
                {"id": r_id, "remitente_nombre": r_nom, "texto": r_txt}
                if r_id is not None
                else None
            ),
        },
    }


def eliminar_mensaje_sync(msg_id: int, usuario_id: str, usuario_rol: str) -> dict[str, Any]:
    uid = str(usuario_id or "").strip().lower()
    with _db_lock:
        conn = _get_conn()
        try:
            row = conn.execute("SELECT remitente_id, canal FROM mensajes WHERE id = ?", (msg_id,)).fetchone()
            if not row:
                return {"ok": False, "error": "Mensaje no encontrado."}
            es_autor = str(row["remitente_id"]).lower() == uid
            if not es_autor and usuario_rol != "master":
                return {"ok": False, "error": "Solo el autor o Administrador Master pueden eliminar este mensaje."}
            conn.execute("DELETE FROM mensajes WHERE id = ?", (msg_id,))
            conn.commit()
            return {"ok": True, "id": msg_id, "canal": row["canal"]}
        finally:
            conn.close()


def eliminar_conversacion_sync(canal: str, usuario_id: str, usuario_rol: str) -> dict[str, Any]:
    canal_limpio = str(canal or "").strip().lower()
    uid = str(usuario_id or "").strip().lower()
    if canal_limpio.startswith("dm_"):
        partes = canal_limpio[3:].split("__")
        if len(partes) == 2 and uid not in (partes[0].lower(), partes[1].lower()) and usuario_rol != "master":
            return {"ok": False, "error": "No autorizado para eliminar esta conversación."}
    elif canal_limpio == "general" and usuario_rol != "master":
        return {"ok": False, "error": "Solo Administrador Master puede vaciar el canal general."}

    with _db_lock:
        conn = _get_conn()
        try:
            cur = conn.execute("DELETE FROM mensajes WHERE canal = ?", (canal_limpio,))
            conn.commit()
            return {"ok": True, "eliminados": cur.rowcount}
        finally:
            conn.close()


def obtener_resumen_no_leidos_sync(usuario_id: str) -> dict[str, Any]:
    uid = str(usuario_id or "").strip().lower()
    if not uid:
        return {"ok": True, "total_no_leidos": 0, "dm_no_leidos": 0, "general_no_leidos": 0, "en_linea": 0}
    ahora_ts = time.time()
    umbral = ahora_ts - _ONLINE_TTL_SECONDS
    with _db_lock:
        conn = _get_conn()
        try:
            total_dm = int(
                conn.execute(
                    "SELECT COUNT(*) FROM mensajes WHERE destinatario_id = ? AND leido = 0",
                    (uid,),
                ).fetchone()[0]
                or 0
            )
            gen_unread = _general_unread_count_conn(conn, uid)
            en_linea = int(
                conn.execute(
                    "SELECT COUNT(*) FROM usuarios_presencia WHERE ultima_actividad >= ?",
                    (umbral,),
                ).fetchone()[0]
                or 0
            )
            return {
                "ok": True,
                "total_no_leidos": total_dm + gen_unread,
                "dm_no_leidos": total_dm,
                "general_no_leidos": gen_unread,
                "en_linea": en_linea,
            }
        finally:
            conn.close()


_TEMAS_VALIDOS = {"lavanda", "rosa", "durazno", "menta", "cielo", "purpura", "indigo", "grafito"}


def obtener_tema_usuario_sync(usuario_id: str) -> dict[str, Any]:
    uid = str(usuario_id or "").strip().lower()
    if not uid:
        return {"ok": True, "tema_id": "indigo"}
    with _db_lock:
        conn = _get_conn()
        try:
            row = conn.execute(
                "SELECT tema_id FROM chat_preferencias_usuario WHERE usuario_id = ?",
                (uid,),
            ).fetchone()
            tema = str(row["tema_id"]).strip().lower() if row and row["tema_id"] else "indigo"
            if tema not in _TEMAS_VALIDOS:
                tema = "indigo"
            return {"ok": True, "tema_id": tema}
        finally:
            conn.close()


def guardar_tema_usuario_sync(usuario_id: str, tema_id: str) -> dict[str, Any]:
    uid = str(usuario_id or "").strip().lower()
    tema = str(tema_id or "").strip().lower()
    if tema not in _TEMAS_VALIDOS:
        return {"ok": False, "error": "Tema inválido."}
    if not uid:
        return {"ok": True, "tema_id": tema}
    ahora_str = datetime.datetime.now(_TZ_MX).strftime("%Y-%m-%d %H:%M:%S")
    with _db_lock:
        conn = _get_conn()
        try:
            conn.execute(
                """
                INSERT INTO chat_preferencias_usuario (usuario_id, tema_id, actualizado_en)
                VALUES (?, ?, ?)
                ON CONFLICT(usuario_id) DO UPDATE SET
                    tema_id = excluded.tema_id,
                    actualizado_en = excluded.actualizado_en
                """,
                (uid, tema, ahora_str),
            )
            conn.commit()
            return {"ok": True, "tema_id": tema}
        finally:
            conn.close()
