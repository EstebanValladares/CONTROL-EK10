import asyncio
from typing import Any
import httpx
import pyodbc
from tenacity import retry, stop_after_attempt, wait_exponential

from app.core.config import get_settings


def es_modo_master_aryve() -> bool:
    """Determina si hay token de administración configurado para escritura en Aryve."""
    token = get_settings().aryve_api_token
    return bool(token and len(token) > 10)


def get_aryve_credentials() -> tuple[str, str]:
    """Devuelve (EK10_USER, EK10_PASS) desde .env sin exponerlos en código."""
    settings = get_settings()
    return settings.ek10_user, settings.ek10_pass


@retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=0.5, max=4))
async def fetch_aryve_endpoint(
    client: httpx.AsyncClient,
    endpoint: str,
    params: dict[str, Any] | None = None,
) -> Any:
    """Consulta asíncrona con reintentos hacia la API REST de Aryve."""
    settings = get_settings()
    url = f"{settings.aryve_api_base.rstrip('/')}/{endpoint.lstrip('/')}"
    headers = {
        "Accept": "application/json, text/plain, */*",
        "User-Agent": "EK10-Backend/1.0",
    }
    if settings.aryve_api_token:
        headers["Authorization"] = f"Bearer {settings.aryve_api_token}"

    response = await client.get(url, params=params, headers=headers)
    response.raise_for_status()
    return response.json()


def _open_enkontrol_sync() -> pyodbc.Connection:
    settings = get_settings()
    if not settings.enkontrol_dsn:
        raise RuntimeError("ENKONTROL_DSN no configurado en .env")
    conn_str = (
        f"DSN={settings.enkontrol_dsn};"
        f"UID={settings.enkontrol_uid};"
        f"PWD={settings.enkontrol_pwd};"
    )
    return pyodbc.connect(conn_str, timeout=15)


async def query_enkontrol(sql: str, params: tuple[Any, ...] = ()) -> list[dict[str, Any]]:
    """Ejecuta consultas SQL Server/Enkontrol sin bloquear el event loop de FastAPI."""

    def _run() -> list[dict[str, Any]]:
        with _open_enkontrol_sync() as conn:
            cursor = conn.cursor()
            cursor.execute(sql, params)
            columns = [col[0] for col in cursor.description] if cursor.description else []
            return [dict(zip(columns, row)) for row in cursor.fetchall()]

    return await asyncio.to_thread(_run)
