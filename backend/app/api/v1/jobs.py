import asyncio
import json
import uuid
from typing import AsyncGenerator
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import StreamingResponse

from app.schemas.jobs import JobCreateRequest, JobCreateResponse, JobStatusResponse
from app.services.hash_cache import compute_payload_hash, get_cached_result
from app.workers.arq_worker import update_job_state

router = APIRouter(prefix="/jobs", tags=["jobs"])


@router.post("", response_model=JobCreateResponse)
async def create_job(request: Request, body: JobCreateRequest) -> JobCreateResponse:
    """Encola una tarea o devuelve resultado inmediato si ya existe en caché por hash O(1)."""
    redis = request.app.state.redis
    arq_pool = request.app.state.arq_pool

    cache_key = compute_payload_hash(body.task_type, body.payload)
    cached = await get_cached_result(redis, cache_key)
    job_id = str(uuid.uuid4())

    if cached is not None:
        await update_job_state(
            redis,
            job_id,
            status="done",
            progress=100,
            message="Resultado recuperado desde caché",
            result=cached,
        )
        return JobCreateResponse(job_id=job_id, status="done", cached=True)

    await update_job_state(redis, job_id, status="queued", progress=0, message="En cola...")
    await arq_pool.enqueue_job(
        "run_background_task",
        job_id,
        body.task_type,
        body.payload,
        cache_key,
    )
    return JobCreateResponse(job_id=job_id, status="queued", cached=False)


@router.get("/{job_id}", response_model=JobStatusResponse)
async def get_job_status(request: Request, job_id: str) -> JobStatusResponse:
    redis = request.app.state.redis
    raw = await redis.get(f"job_state:{job_id}")
    if not raw:
        raise HTTPException(status_code=404, detail="Job no encontrado")
    return JobStatusResponse(**json.loads(raw))


@router.get("/{job_id}/stream")
async def stream_job_progress(request: Request, job_id: str) -> StreamingResponse:
    """Stream SSE ligero para mostrar progreso en vivo en Vue 3 sin WebSockets."""
    redis = request.app.state.redis

    async def event_generator() -> AsyncGenerator[str, None]:
        last_payload = ""
        while True:
            if await request.is_disconnected():
                break

            raw = await redis.get(f"job_state:{job_id}")
            if raw:
                decoded = raw.decode("utf-8") if isinstance(raw, bytes) else raw
                if decoded != last_payload:
                    last_payload = decoded
                    yield f"data: {decoded}\n\n"
                    data = json.loads(decoded)
                    if data.get("status") in {"done", "error"}:
                        break
            await asyncio.sleep(0.5)

    return StreamingResponse(event_generator(), media_type="text/event-stream")
