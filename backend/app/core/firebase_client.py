import os
import re
import threading
import time
from typing import Any
import firebase_admin
from firebase_admin import credentials, firestore

from app.core.config import get_settings


def sanitizar_doc_id(texto: str) -> str:
    """Normaliza un identificador para usarlo como ID de documento válido en Firestore."""
    limpio = re.sub(r"[/\\]+", "_", str(texto or "").strip())
    return limpio or "SIN_NOMBRE"


class FirebaseClient:
    """Cliente singleton thread-safe para Firestore (db-velas)."""

    _lock = threading.Lock()
    _db: Any = None
    _init_attempted: bool = False
    _quota_exceeded_at: float = 0.0
    _QUOTA_FLAG_TTL_SECONDS: float = 60.0 * 30  # 30 minutos de aviso tras un 429

    @classmethod
    def mark_quota_exceeded(cls, exc: Exception | None = None) -> None:
        msg = str(exc or "").lower()
        if exc is None or "429" in msg or "quota" in msg or "resourceexhausted" in exc.__class__.__name__.lower():
            cls._quota_exceeded_at = time.time()

    @classmethod
    def is_quota_exceeded(cls) -> bool:
        if cls._quota_exceeded_at <= 0:
            return False
        return (time.time() - cls._quota_exceeded_at) < cls._QUOTA_FLAG_TTL_SECONDS

    @classmethod
    def clear_quota_exceeded(cls) -> None:
        cls._quota_exceeded_at = 0.0

    @classmethod
    def get_db(cls) -> Any | None:
        if cls._db is not None:
            return cls._db

        with cls._lock:
            if cls._db is not None:
                return cls._db

            settings = get_settings()
            cred_path = settings.firebase_credentials_path
            if cls._init_attempted or not cred_path or not os.path.exists(cred_path):
                return None

            cls._init_attempted = True
            try:
                if not firebase_admin._apps:
                    cred = credentials.Certificate(cred_path)
                    firebase_admin.initialize_app(cred)
                cls._db = firestore.client()
                return cls._db
            except Exception as exc:
                print(f"[FirebaseClient] No se pudo inicializar Firestore: {exc}")
                return None
