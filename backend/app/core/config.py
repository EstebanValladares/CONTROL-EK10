from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Configuración centralizada cargada desde .env."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "EK10 API"
    env: str = "development"
    debug: bool = False

    cors_origins: list[str] = ["http://localhost:5173", "http://127.0.0.1:5173"]

    redis_host: str = "127.0.0.1"
    redis_port: int = 6379
    redis_db: int = 0

    max_http_concurrency: int = 5
    max_worker_jobs: int = 4
    job_cache_ttl_seconds: int = 3600

    # Credenciales Aryve / EK10 / EK9
    ek10_user: str = ""
    ek10_pass: str = ""
    ek9_user: str = ""
    ek9_pass: str = ""
    aryve_api_base: str = "http://34.51.46.13/API/suministro_nivel"
    aryve_api_token: str = ""
    auto_read_token: str = ""

    # Llave Maestra / Auth HMAC
    dashboard_auth_secret: str = ""
    dashboard_default_pass: str = "Velas2026!"

    # Firebase / Firestore & Google Drive OAuth
    firebase_credentials_path: str = "firebase_credentials.json"
    google_oauth_client_path: str = "google_oauth_client.json"
    google_token_path: str = "google_token.json"

    # Enkontrol SQL Server (pyodbc)
    enkontrol_dsn: str = ""
    enkontrol_uid: str = ""
    enkontrol_pwd: str = ""

    @property
    def redis_url(self) -> str:
        return f"redis://{self.redis_host}:{self.redis_port}/{self.redis_db}"


@lru_cache
def get_settings() -> Settings:
    return Settings()
