"""Router FastAPI para auditoría en vivo de Presupuesto Kontrol."""
import asyncio
import time
import uuid
from typing import Any

from fastapi import APIRouter, Cookie, Header, HTTPException, Query, status

from app.modules.login.service import (
    SESSION_COOKIE_NAME,
    extract_uid_from_request,
    get_user_aryve_credentials,
)
from app.modules.ppto_kontrol.service import (
    escanear_ppto_kontrol_sync,
    listar_obras_vigentes_sync,
)

router = APIRouter(prefix="/ppto-kontrol", tags=["ppto-kontrol"])

_SCAN_JOBS: dict[str, dict[str, Any]] = {}
_SCAN_JOBS_MAX = 8


def _prune_jobs() -> None:
    if len(_SCAN_JOBS) <= _SCAN_JOBS_MAX:
        return
    ordered = sorted(_SCAN_JOBS.items(), key=lambda kv: kv[1].get("created_at", 0.0))
    for job_id, _ in ordered[: len(_SCAN_JOBS) - _SCAN_JOBS_MAX]:
        _SCAN_JOBS.pop(job_id, None)


def _update_job(job_id: str, **fields: Any) -> None:
    job = _SCAN_JOBS.get(job_id)
    if job is not None:
        job.update(fields)


async def _optional_creds(
    authorization: str | None,
    session_cookie: str | None,
) -> tuple[str, str]:
    try:
        uid = extract_uid_from_request(authorization, session_cookie)
        return await get_user_aryve_credentials(uid)
    except Exception:
        return ("", "")


@router.get("/obras")
async def get_obras_ppto_kontrol(
    forzar: bool = Query(default=False),
    authorization: str | None = Header(default=None),
    session_cookie: str | None = Cookie(default=None, alias=SESSION_COOKIE_NAME),
) -> dict[str, Any]:
    u, p = await _optional_creds(authorization, session_cookie)
    try:
        return await asyncio.to_thread(listar_obras_vigentes_sync, u, p, forzar)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.post("/escanear/iniciar", status_code=status.HTTP_202_ACCEPTED)
async def post_iniciar_escaneo_ppto_kontrol(
    clave_obra: str = Query(default=""),
    id_obra: int | None = Query(default=None),
    forzar: bool = Query(default=False),
    authorization: str | None = Header(default=None),
    session_cookie: str | None = Cookie(default=None, alias=SESSION_COOKIE_NAME),
) -> dict[str, Any]:
    if not clave_obra.strip() and id_obra is None:
        raise HTTPException(status_code=400, detail="Indica clave_obra o id_obra.")
    u, p = await _optional_creds(authorization, session_cookie)
    job_id = str(uuid.uuid4())
    _SCAN_JOBS[job_id] = {
        "job_id": job_id,
        "status": "running",
        "progress": 0,
        "procesadas": 0,
        "total": 0,
        "message": f"Iniciando escaneo de {clave_obra.strip().upper() or id_obra}...",
        "result": None,
        "error": None,
        "created_at": time.time(),
    }
    _prune_jobs()

    def _on_progress(procesadas: int, total: int, msg: str) -> None:
        pct = int((procesadas / total) * 100) if total > 0 else 5
        _update_job(
            job_id,
            procesadas=procesadas,
            total=total,
            progress=min(99, max(5, pct)),
            message=msg,
        )

    async def _runner() -> None:
        try:
            res = await asyncio.to_thread(
                escanear_ppto_kontrol_sync,
                clave_obra=clave_obra,
                id_obra=id_obra,
                aryve_user=u,
                aryve_pass=p,
                forzar=forzar,
                progress_cb=_on_progress,
            )
            _update_job(
                job_id,
                status="done",
                progress=100,
                message="Escaneo completado.",
                result=res,
            )
        except Exception as exc:
            _update_job(
                job_id,
                status="error",
                progress=100,
                message="Error al escanear obra.",
                error=str(exc) or exc.__class__.__name__,
            )

    asyncio.create_task(_runner())
    return {
        "job_id": job_id,
        "status": "running",
        "progress": 0,
        "message": _SCAN_JOBS[job_id]["message"],
    }


@router.get("/escanear/estado/{job_id}")
async def get_estado_escaneo_ppto_kontrol(job_id: str) -> dict[str, Any]:
    job = _SCAN_JOBS.get(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Trabajo de escaneo no encontrado o expirado.")
    return {k: v for k, v in job.items() if k != "created_at"}


@router.get("/escanear")
async def get_escanear_ppto_kontrol(
    clave_obra: str = Query(default=""),
    id_obra: int | None = Query(default=None),
    forzar: bool = Query(default=False),
    authorization: str | None = Header(default=None),
    session_cookie: str | None = Cookie(default=None, alias=SESSION_COOKIE_NAME),
) -> dict[str, Any]:
    if not clave_obra.strip() and id_obra is None:
        raise HTTPException(status_code=400, detail="Indica clave_obra o id_obra.")
    u, p = await _optional_creds(authorization, session_cookie)
    try:
        return await asyncio.to_thread(
            escanear_ppto_kontrol_sync,
            clave_obra=clave_obra,
            id_obra=id_obra,
            aryve_user=u,
            aryve_pass=p,
            forzar=forzar,
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
