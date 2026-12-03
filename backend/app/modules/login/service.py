import asyncio
import base64
import hashlib
import hmac
import json
import os
import secrets
import time
from functools import lru_cache
from typing import Any
from cryptography.fernet import Fernet
from fastapi import HTTPException, status

from app.core.aryve_client import get_aryve_credentials
from app.core.config import get_settings
from app.core.firebase_client import FirebaseClient, sanitizar_doc_id

SESSION_COOKIE_NAME = "dashboard_session"
SESSION_TTL_SECONDS = 60 * 60 * 12  # 12 horas
REMEMBER_TTL_SECONDS = 60 * 60 * 24 * 7  # 7 días
FIRESTORE_LOGIN_COLLECTION = "LOGIN"
_aryve_creds_cache: dict[str, tuple[str, str]] = {}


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


async def authenticate_user(username: str, password: str) -> dict[str, Any]:
    """Autentica contra la colección 'LOGIN' de Firestore (con fallback dev si hay 429)."""
    uname = username.strip().lower()
    settings = get_settings()

    def _query() -> dict[str, Any] | None:
        db = FirebaseClient.get_db()
        if db is None:
            return None
        try:
            snap = db.collection(FIRESTORE_LOGIN_COLLECTION).document(sanitizar_doc_id(uname)).get(timeout=8.0)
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
            detail="Firestore temporalmente sin cuota; en local usa usuario 'master' o 'admin'.",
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

    return {
        "uid": uname,
        "username": uname,
        "nombre": doc_data["nombre"],
        "rol": "cliente",
        "aryve_user": "",
        "has_aryve_credentials": False,
    }


async def save_user_aryve_credentials(uid: str, aryve_user: str, aryve_password: str) -> str:
    """Guarda credenciales de Aryve cifradas con Fernet en LOGIN/{uid}."""
    uname = uid.strip().lower()
    a_user = aryve_user.strip()
    a_pass = aryve_password
    enc = encrypt_aryve_secret(a_pass)
    _aryve_creds_cache[uname] = (a_user, a_pass)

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
    """Obtiene credenciales de Aryve del usuario autenticado (o fallback .env)."""
    if uid:
        uname = uid.strip().lower()
        cached = _aryve_creds_cache.get(uname)
        if cached and cached[0] and cached[1]:
            return cached

        def _read() -> tuple[str, str] | None:
            try:
                db = FirebaseClient.get_db()
                if db is None:
                    return None
                snap = db.collection(FIRESTORE_LOGIN_COLLECTION).document(sanitizar_doc_id(uname)).get(timeout=8.0)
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
