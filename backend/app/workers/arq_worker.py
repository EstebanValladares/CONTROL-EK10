import asyncio
import json
from datetime import datetime, timezone
from typing import Any
import httpx
from arq.connections import RedisSettings

from app.core.config import get_settings
from app.services.hash_cache import set_cached_result

settings = get_settings()


async def update_job_state(
    redis: Any,
    job_id: str,
    status: str,
    progress: int,
    message: str,
    result: dict[str, Any] | None = None,
    error: str | None = None,
) -> None:
    """Actualiza el estado del job en Redis para que SSE lo lea en tiempo real."""
    state = {
        "job_id": job_id,
        "status": status,
        "progress": progress,
        "message": message,
        "result": result,
        "error": error,
        "updated_at": datetime.now(timezone.utc).isoformat(),
    }
    await redis.set(
        f"job_state:{job_id}",
        json.dumps(state, default=str),
        ex=settings.job_cache_ttl_seconds,
    )


async def run_background_task(
    ctx: dict[str, Any],
    job_id: str,
    task_type: str,
    payload: dict[str, Any],
    cache_key: str,
) -> dict[str, Any]:
    """Worker principal: ejecuta peticiones HTTP/Excel/Enkontrol sin bloquear la API."""
    redis = ctx["redis"]
    http_client: httpx.AsyncClient = ctx["http_client"]
    semaphore: asyncio.Semaphore = ctx["http_semaphore"]

    try:
        await update_job_state(redis, job_id, "running", 15, f"Iniciando {task_type}...")

        # Ejemplo de uso controlado de concurrencia HTTP (Aryve / APIs externas)
        async with semaphore:
            # Aquí irían tus llamadas reales con http_client, pyodbc en asyncio.to_thread,
            # o generación de Excel con write_excel_streaming
            await asyncio.sleep(0.5)

        await update_job_state(redis, job_id, "running", 65, "Procesando datos y hashes...")
        await asyncio.sleep(0.5)

        result = {
            "task_type": task_type,
            "items_processed": len(payload),
            "cache_key": cache_key,
        }
        await set_cached_result(redis, cache_key, result, ttl_seconds=settings.job_cache_ttl_seconds)
        await update_job_state(redis, job_id, "done", 100, "Proceso completado", result=result)
        return result

    except Exception as exc:
        await update_job_state(redis, job_id, "error", 100, "Error en el proceso", error=str(exc))
        raise


async def startup(ctx: dict[str, Any]) -> None:
    ctx["http_client"] = httpx.AsyncClient(timeout=httpx.Timeout(30.0))
    ctx["http_semaphore"] = asyncio.Semaphore(settings.max_http_concurrency)


async def shutdown(ctx: dict[str, Any]) -> None:
    http_client: httpx.AsyncClient | None = ctx.get("http_client")
    if http_client:
        await http_client.aclose()


class WorkerSettings:
    functions = [run_background_task]
    on_startup = startup
    on_shutdown = shutdown
    max_jobs = settings.max_worker_jobs
    redis_settings = RedisSettings(
        host=settings.redis_host,
        port=settings.redis_port,
        database=settings.redis_db,
    )
