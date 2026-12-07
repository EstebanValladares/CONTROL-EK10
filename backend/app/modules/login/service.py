import asyncio
import base64
import hashlib
import hmac
import json
import os
import secrets
import time
from contextlib import suppress
from functools import lru_cache
from typing import Any
from cryptography.fernet import Fernet
from fastapi import HTTPException, status
import httpx

from app.core.aryve_client import get_aryve_credentials
from app.core.config import get_settings
from app.core.firebase_client import FirebaseClient, sanitizar_doc_id
from app.core.sqlite_store import get_sqlite_conn
from app.modules.usuarios.automation.selectores import ARYVE_BASE_URL

SESSION_COOKIE_NAME = "dashboard_session"
SESSION_TTL_SECONDS = 60 * 60 * 12  # 12 horas
REMEMBER_TTL_SECONDS = 60 * 60 * 24 * 7  # 7 días
FIRESTORE_LOGIN_COLLECTION = "LOGIN"
_aryve_creds_cache: dict[str, tuple[str, str]] = {}
_firestore_synced_hashes: dict[str, str] = {}


@lru_cache(maxsize=1)
def _get_hmac_secret() -> bytes:
    env_secret = get_settings().dashboard_auth_secret.strip()
    if env_secret:
        return env_secret.encode("utf-8")
    secret_path = ".auth_secret"
    if os.path.exists(secret_path):
        with open(secret_path, "r", encoding="utf-8") as f:
            val = f.read().strip()
            if val:
                return val.encode("utf-8")
    nuevo = secrets.token_hex(32)
    with open(secret_path, "w", encoding="utf-8") as f:
        f.write(nuevo)
    return nuevo.encode("utf-8")


def hash_password(password: str, salt: str | None = None) -> str:
    salt = salt or secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 120_000)
    return f"pbkdf2_sha256${salt}${dk.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    try:
        alg, salt, hex_digest = stored_hash.split("$", 2)
        if alg != "pbkdf2_sha256":
            return False
        dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 120_000)
        return hmac.compare_digest(dk.hex(), hex_digest)
    except Exception:
        return False


def create_session_token(uid: str, nombre: str, rol: str, ttl_seconds: int = SESSION_TTL_SECONDS) -> str:
    """Genera un token HMAC-SHA256 firmado (Llave Maestra / Sesión)."""
    payload = {
        "uid": uid,
        "nombre": nombre,
        "rol": rol,
        "exp": int(time.time()) + ttl_seconds,
    }
    raw = base64.urlsafe_b64encode(json.dumps(payload, separators=(",", ":")).encode("utf-8")).decode("ascii")
    sig = hmac.new(_get_hmac_secret(), raw.encode("ascii"), hashlib.sha256).hexdigest()
    return f"{raw}.{sig}"


def verify_session_token(token: str) -> dict[str, Any] | None:
    try:
        raw, sig = token.split(".", 1)
        expected = hmac.new(_get_hmac_secret(), raw.encode("ascii"), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(sig, expected):
            return None
        payload = json.loads(base64.urlsafe_b64decode(raw.encode("ascii")).decode("utf-8"))
        if int(payload.get("exp", 0)) < int(time.time()):
            return None
        return payload
    except Exception:
        return None


@lru_cache(maxsize=1)
def _get_fernet() -> Fernet:
    key = base64.urlsafe_b64encode(hashlib.sha256(_get_hmac_secret()).digest())
    return Fernet(key)


def encrypt_aryve_secret(plain: str) -> str:
    return _get_fernet().encrypt(plain.encode("utf-8")).decode("ascii")


def decrypt_aryve_secret(cipher: str) -> str:
    try:
        return _get_fernet().decrypt(cipher.encode("ascii")).decode("utf-8")
    except Exception:
        return ""


def extract_uid_from_request(authorization: str | None, session_cookie: str | None) -> str | None:
    token = (
        authorization.removeprefix("Bearer ").strip()
        if authorization and authorization.startswith("Bearer ")
        else session_cookie
    )
    payload = verify_session_token(token) if token else None
    return str(payload.get("uid")) if payload and payload.get("uid") else None


_MASTER_POSICION_KEYWORDS = ("ADMINISTRADOR EK", "ADMINISTRADOR ARYVE", "ENKONTROL")


def _ensure_aryve_sesiones_table(conn: Any) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS aryve_sesiones (
            uid TEXT PRIMARY KEY,
            aryve_user TEXT NOT NULL,
            aryve_password_enc TEXT NOT NULL,
            nombre TEXT NOT NULL DEFAULT '',
            rol TEXT NOT NULL DEFAULT 'cliente',
            actualizado_en TEXT NOT NULL DEFAULT ''
        );
        """
    )


def _save_local_aryve_session(uid: str, aryve_user: str, password: str, nombre: str, rol: str) -> None:
    enc = encrypt_aryve_secret(password)
    ahora = time.strftime("%Y-%m-%d %H:%M:%S")
    conn = get_sqlite_conn()
    try:
        _ensure_aryve_sesiones_table(conn)
        conn.execute(
            """
            INSERT INTO aryve_sesiones (uid, aryve_user, aryve_password_enc, nombre, rol, actualizado_en)
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(uid) DO UPDATE SET
                aryve_user = excluded.aryve_user,
                aryve_password_enc = excluded.aryve_password_enc,
                nombre = excluded.nombre,
                rol = excluded.rol,
                actualizado_en = excluded.actualizado_en
            """,
            (uid, aryve_user, enc, nombre, rol, ahora),
        )
        conn.commit()
    finally:
        conn.close()


def _load_local_aryve_session(uid: str) -> tuple[str, str, str, str] | None:
    conn = None
    try:
        conn = get_sqlite_conn()
        _ensure_aryve_sesiones_table(conn)
        row = conn.execute(
            "SELECT aryve_user, aryve_password_enc, nombre, rol FROM aryve_sesiones WHERE uid = ?",
            (uid,),
        ).fetchone()
        if not row:
            return None
        dec = decrypt_aryve_secret(str(row["aryve_password_enc"] or ""))
        if not row["aryve_user"] or not dec:
            return None
        return (str(row["aryve_user"]), dec, str(row["nombre"] or uid), str(row["rol"] or "cliente"))
    except Exception:
        return None
    finally:
        if conn is not None:
            conn.close()


def _lookup_ek10_user_profile(uname: str, ek10_default_user: str = "") -> tuple[str, str]:
    """Obtiene (nombre, rol) desde ek10.db para usuarios autenticados vía Aryve."""
    fallback_nombre = uname.split("@")[0].replace(".", " ").title() if "@" in uname else uname.title()
    is_master = uname in ("admin", "master") or (
        bool(ek10_default_user) and uname == ek10_default_user.strip().lower()
    )
    conn = None
    try:
        conn = get_sqlite_conn()
        row = conn.execute(
            """
            SELECT nombres, apellidos, posicion, area
            FROM usuarios
            WHERE lower(clave) = ? OR lower(correo_clave) = ?
            ORDER BY activo DESC
            LIMIT 1
            """,
            (uname, uname),
        ).fetchone()
        if row:
            nombre_full = f"{row['nombres'] or ''} {row['apellidos'] or ''}".strip()
            nombre = " ".join(nombre_full.split()).title() if nombre_full else fallback_nombre
            area_up = str(row["area"] or "").strip().upper()
            pos_up = str(row["posicion"] or "").strip().upper()
            if (
                is_master
                or area_up == "SISTEMAS"
                or any(kw in pos_up for kw in _MASTER_POSICION_KEYWORDS)
            ):
                return (nombre, "master")
            return (nombre, "cliente")
    except Exception:
        pass
    finally:
        if conn is not None:
            conn.close()
    return (fallback_nombre, "master" if is_master else "cliente")


async def _validate_aryve_credentials(aryve_user: str, password: str) -> tuple[bool, bool]:
    """Valida usuario y contraseña contra Aryve (/kontrol/login/validate).

    Retorna (es_valido, aryve_disponible).
    """
    base_url = ARYVE_BASE_URL.rstrip("/")
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
        "Referer": f"{base_url}/",
        "X-Requested-With": "XMLHttpRequest",
    }
    try:
        async with httpx.AsyncClient(verify=False, timeout=10.0, follow_redirects=True) as client:
            res = await client.post(
                f"{base_url}/kontrol/login/validate",
                data={"username": aryve_user, "password": password, "returnUrl": "", "msj": ""},
                headers=headers,
            )
            ok = res.status_code == 200 and ".AspNet.ApplicationCookie" in client.cookies
            return (ok, True)
    except httpx.RequestError as exc:
        print(f"[Login] Aryve no alcanzable temporalmente ({exc}).")
        return (False, False)
    except Exception as exc:
        print(f"[Login] Error validando contra Aryve: {exc}")
        return (False, False)


async def _authenticate_local_or_firestore(uname: str, password: str) -> dict[str, Any]:
    """Autenticación local de respaldo (admin/master o caché offline si Aryve no responde)."""
    settings = get_settings()

    def _query() -> dict[str, Any] | None:
        db = FirebaseClient.get_db()
        if db is None:
            return None
        try:
            snap = db.collection(FIRESTORE_LOGIN_COLLECTION).document(sanitizar_doc_id(uname)).get(timeout=5.0)
            FirebaseClient.clear_quota_exceeded()
            return (snap.to_dict() or {}) if snap.exists else {}
        except Exception as exc:
            FirebaseClient.mark_quota_exceeded(exc)
            print(f"[Login] Aviso consultando Firestore (posible 429): {exc}")
            return None

    data = await asyncio.to_thread(_query)
    if data is None:
        if settings.env == "development" and uname in ("master", "admin") and password == settings.dashboard_default_pass:
            return {"uid": uname, "username": uname, "nombre": uname.title(), "rol": "master"}
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="No se pudo contactar Aryve ni Firestore temporalmente.",
        )

    if not data:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Usuario o contraseña incorrectos.")

    if not data.get("activo", True):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Usuario desactivado.")

    pw_hash = data.get("password_hash") or ""
    pw_ok = verify_password(password, pw_hash) if pw_hash else (str(data.get("password", "")) == password)
    if not pw_ok:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Usuario o contraseña incorrectos.")

    rol = data.get("rol") if data.get("rol") in ("master", "cliente", "admin") else "cliente"
    aryve_user = str(data.get("aryve_user") or "").strip()
    aryve_enc = str(data.get("aryve_password_enc") or "").strip()
    if aryve_user and aryve_enc:
        dec = decrypt_aryve_secret(aryve_enc)
        if dec:
            _aryve_creds_cache[uname] = (aryve_user, dec)
    return {
        "uid": uname,
        "username": uname,
        "nombre": data.get("nombre") or uname,
        "rol": rol,
        "aryve_user": aryve_user,
        "has_aryve_credentials": bool(aryve_user and aryve_enc),
    }


async def _sync_aryve_user_to_firestore(
    uname: str,
    aryve_user: str,
    password: str,
    nombre: str,
    rol: str,
) -> None:
    """Registra o actualiza al usuario de Aryve en Firestore LOGIN sin bloquear el login."""
    pw_sig = hashlib.sha256(f"{aryve_user}:{password}".encode("utf-8")).hexdigest()[:16]
    if _firestore_synced_hashes.get(uname) == pw_sig:
        return
    enc = encrypt_aryve_secret(password)
    doc_id = sanitizar_doc_id(uname)
    ahora = time.strftime("%Y-%m-%d %H:%M:%S")

    def _upsert() -> bool:
        db = FirebaseClient.get_db()
        if db is None:
            return False
        try:
            ref = db.collection(FIRESTORE_LOGIN_COLLECTION).document(doc_id)
            snap = ref.get(timeout=5.0)
            FirebaseClient.clear_quota_exceeded()
            if snap.exists:
                existing = snap.to_dict() or {}
                final_rol = existing.get("rol") if existing.get("rol") == "master" else rol
                ref.set(
                    {
                        "username": uname,
                        "nombre": existing.get("nombre") or nombre,
                        "rol": final_rol,
                        "activo": True,
                        "origen": "aryve",
                        "aryve_user": aryve_user,
                        "aryve_password_enc": enc,
                        "actualizado_en": ahora,
                    },
                    merge=True,
                )
                return False
            ref.set(
                {
                    "username": uname,
                    "nombre": nombre,
                    "rol": rol,
                    "activo": True,
                    "origen": "aryve",
                    "aryve_user": aryve_user,
                    "aryve_password_enc": enc,
                    "actualizado_en": ahora,
                }
            )
            return True
        except Exception as exc:
            FirebaseClient.mark_quota_exceeded(exc)
            print(f"[Login] Aviso sincronizando usuario Aryve en Firestore: {exc}")
            return False

    created = await asyncio.to_thread(_upsert)
    _firestore_synced_hashes[uname] = pw_sig
    if created:
        with suppress(Exception):
            from app.modules.chat.service import invalidate_login_users_cache

            invalidate_login_users_cache()


async def authenticate_user(username: str, password: str) -> dict[str, Any]:
    """Autentica directamente contra Aryve (con respaldo local para admin/master o sin conexión)."""
    raw_user = username.strip()
    uname = raw_user.lower()
    if not uname or not password:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Ingresa usuario y contraseña.")

    settings = get_settings()

    # Cuentas administrativas locales de emergencia
    if uname in ("admin", "master"):
        return await _authenticate_local_or_firestore(uname, password)

    # 1. Validación directa con Aryve (único login para todo el equipo)
    es_valido, aryve_disponible = await _validate_aryve_credentials(raw_user, password)
    if es_valido:
        nombre, rol = await asyncio.to_thread(_lookup_ek10_user_profile, uname, settings.ek10_user)
        _aryve_creds_cache[uname] = (raw_user, password)
        await asyncio.to_thread(_save_local_aryve_session, uname, raw_user, password, nombre, rol)
        with suppress(Exception):
            from app.modules.chat.service import registrar_presencia_sync

            registrar_presencia_sync(uname, nombre, rol)
        asyncio.create_task(_sync_aryve_user_to_firestore(uname, raw_user, password, nombre, rol))
        return {
            "uid": uname,
            "username": uname,
            "nombre": nombre,
            "rol": rol,
            "aryve_user": raw_user,
            "has_aryve_credentials": True,
        }

    # 2. Si Aryve respondió y rechazó las credenciales, denegar sin demora
    if aryve_disponible:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Usuario o contraseña de Aryve incorrectos.",
        )

    # 3. Respaldo offline: si Aryve no responde temporalmente, verificar sesión cifrada local
    local_sess = await asyncio.to_thread(_load_local_aryve_session, uname)
    if local_sess and hmac.compare_digest(local_sess[1], password):
        _aryve_creds_cache[uname] = (local_sess[0], local_sess[1])
        return {
            "uid": uname,
            "username": uname,
            "nombre": local_sess[2],
            "rol": local_sess[3],
            "aryve_user": local_sess[0],
            "has_aryve_credentials": True,
        }

    raise HTTPException(
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        detail="No se pudo conectar con Aryve para validar tu acceso.",
    )


async def register_user_in_firestore(username: str, nombre: str, password: str) -> dict[str, Any]:
    """Crea un usuario nuevo en la colección 'login' de Firestore con contraseña PBKDF2."""
    uname = username.strip().lower()
    if not uname:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Usuario inválido.")

    doc_id = sanitizar_doc_id(uname)
    doc_data = {
        "username": uname,
        "nombre": nombre.strip() or uname,
        "password_hash": hash_password(password),
        "rol": "cliente",
        "activo": True,
        "actualizado_en": time.strftime("%Y-%m-%d %H:%M:%S"),
    }

    def _create() -> str:
        db = FirebaseClient.get_db()
        if db is None:
            return "no_db"
        ref = db.collection(FIRESTORE_LOGIN_COLLECTION).document(doc_id)
        if ref.get(timeout=8.0).exists:
            return "exists"
        ref.set(doc_data)
        return "ok"

    result = await asyncio.to_thread(_create)
    if result == "no_db":
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Firestore no está disponible (verifica firebase_credentials.json).",
        )
    if result == "exists":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Ese usuario ya existe en Firestore.",
        )

    from app.modules.chat.service import invalidate_login_users_cache

    invalidate_login_users_cache()

    return {
        "uid": uname,
        "username": uname,
        "nombre": doc_data["nombre"],
        "rol": "cliente",
        "aryve_user": "",
        "has_aryve_credentials": False,
    }


async def save_user_aryve_credentials(uid: str, aryve_user: str, aryve_password: str) -> str:
    """Guarda credenciales de Aryve cifradas con Fernet en SQLite local y LOGIN/{uid}."""
    uname = uid.strip().lower()
    a_user = aryve_user.strip()
    a_pass = aryve_password
    enc = encrypt_aryve_secret(a_pass)
    _aryve_creds_cache[uname] = (a_user, a_pass)
    nombre, rol = await asyncio.to_thread(_lookup_ek10_user_profile, uname, get_settings().ek10_user)
    await asyncio.to_thread(_save_local_aryve_session, uname, a_user, a_pass, nombre, rol)

    def _save() -> None:
        try:
            db = FirebaseClient.get_db()
            if db is None:
                return
            db.collection(FIRESTORE_LOGIN_COLLECTION).document(sanitizar_doc_id(uname)).set(
                {
                    "aryve_user": a_user,
                    "aryve_password_enc": enc,
                    "actualizado_en": time.strftime("%Y-%m-%d %H:%M:%S"),
                },
                merge=True,
            )
        except Exception as exc:
            FirebaseClient.mark_quota_exceeded(exc)
            print(f"[Login] Aviso guardando credenciales Aryve en Firestore: {exc}")

    await asyncio.to_thread(_save)
    return a_user


async def get_user_aryve_credentials(uid: str | None) -> tuple[str, str]:
    """Obtiene credenciales de Aryve del usuario autenticado (caché/SQLite, Firestore o .env)."""
    if uid:
        uname = uid.strip().lower()
        cached = _aryve_creds_cache.get(uname)
        if cached and cached[0] and cached[1]:
            return cached

        local_sess = await asyncio.to_thread(_load_local_aryve_session, uname)
        if local_sess:
            pair = (local_sess[0], local_sess[1])
            _aryve_creds_cache[uname] = pair
            return pair

        def _read() -> tuple[str, str] | None:
            try:
                db = FirebaseClient.get_db()
                if db is None:
                    return None
                snap = db.collection(FIRESTORE_LOGIN_COLLECTION).document(sanitizar_doc_id(uname)).get(timeout=5.0)
                if not snap.exists:
                    return None
                d = snap.to_dict() or {}
                au = str(d.get("aryve_user") or "").strip()
                ae = str(d.get("aryve_password_enc") or "").strip()
                if au and ae:
                    dec = decrypt_aryve_secret(ae)
                    if dec:
                        return (au, dec)
            except Exception as exc:
                FirebaseClient.mark_quota_exceeded(exc)
            return None

        res = await asyncio.to_thread(_read)
        if res:
            _aryve_creds_cache[uname] = res
            return res

    return get_aryve_credentials()


async def get_user_aryve_status(uid: str | None) -> tuple[str, bool]:
    """Devuelve (aryve_user, has_aryve_credentials) sin exponer contraseña."""
    if not uid:
        return "", False
    uname = uid.strip().lower()
    cached = _aryve_creds_cache.get(uname)
    if cached and cached[0] and cached[1]:
        return cached[0], True
    au, ap = await get_user_aryve_credentials(uname)
    # Solo reportar True si está en el caché del usuario (no el fallback global .env)
    if uname in _aryve_creds_cache and au and ap:
        return au, True
    return "", False
