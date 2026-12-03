"""Motor SQLite en modo WAL para almacenamiento masivo rápido ($0 USD, 0 cuota Firestore)."""
import sqlite3
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parents[2] / "data"
DB_PATH = DATA_DIR / "ek10.db"


def get_sqlite_conn() -> sqlite3.Connection:
    """Abre conexión SQLite optimizada para concurrencia web (WAL + NORMAL)."""
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(DB_PATH), timeout=10.0, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA synchronous=NORMAL;")
    conn.execute("PRAGMA temp_store=MEMORY;")
    conn.execute("PRAGMA busy_timeout=5000;")
    return conn


def init_sqlite_schema() -> None:
    """Inicializa las tablas locales de EK10 si no existen."""
    with get_sqlite_conn() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS usuarios (
                id TEXT PRIMARY KEY,
                id_aryve TEXT DEFAULT '',
                clave TEXT DEFAULT '',
                nombres TEXT NOT NULL DEFAULT '',
                apellidos TEXT NOT NULL DEFAULT '',
                correo_clave TEXT NOT NULL DEFAULT '',
                posicion TEXT DEFAULT '',
                posicion_clave TEXT DEFAULT '',
                area TEXT DEFAULT '',
                telefono TEXT DEFAULT '',
                vigencia_fin TEXT DEFAULT '',
                estatus TEXT DEFAULT 'ACTIVO',
                entorno TEXT DEFAULT 'PROD',
                activo INTEGER DEFAULT 1,
                actualizado_en TEXT DEFAULT ''
            );
            """
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_usuarios_correo ON usuarios(correo_clave);"
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_usuarios_posicion ON usuarios(posicion);"
        )
        conn.commit()
