"""Router FastAPI para auditoría en vivo de Presupuesto Kontrol."""
import asyncio
import json
import time
import uuid
from typing import Any

from fastapi import APIRouter, Cookie, Header, HTTPException, Query, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from app.modules.login.service import (
    SESSION_COOKIE_NAME,
    extract_uid_from_request,
    get_user_aryve_credentials,
)
from app.modules.ppto_kontrol import historial, kontrol_api, programador
from app.modules.ppto_kontrol.service import (
    escanear_ppto_kontrol_sync,
    generar_explosion_obra_sync,
    limpiar_negativos_asignacion_sync,
    limpiar_negativos_obra_sync,
    listar_obras_vigentes_sync,
)
from app.modules.ppto_kontrol.telemetria import TELEMETRIA

router = APIRouter(prefix="/ppto-kontrol", tags=["ppto-kontrol"])

# Modo incremental activo con API get_registros_kontrol_nuevos.php
PPTO_KONTROL_PAUSADO = False
_MSG_PAUSA = "Auditoría en vivo pausada temporalmente para proteger la red de Aryve."


def _verificar_no_pausado() -> None:
    if PPTO_KONTROL_PAUSADO:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=_MSG_PAUSA)


class LimpiarAsignacionRequest(BaseModel):
    id_wbs: int
    id_asignacion: int | None = None
    fila: int | None = None
    id_tabulador: int | None = None
    id_obra: int | None = None
    negativos_antes: int | None = None


class ObjetivoLimpieza(BaseModel):
    id_wbs: int
    id_asignacion: int | None = None
    fila: int | None = None
    id_tabulador: int | None = None
    codigo: str = ""
    nombre: str = ""
    negativos_antes: int | None = None


class LimpiarObraRequest(BaseModel):
    id_obra: int | None = None
    clave_obra: str = ""
    objetivos: list[ObjetivoLimpieza] = Field(default_factory=list)


class ObraProgramadaItem(BaseModel):
    clave: str
    nombre: str = ""
    id_obra: int | None = None


class GuardarProgramacionRequest(BaseModel):
    activo: bool = False
    obras: list[ObraProgramadaItem] = Field(default_factory=list)
    horas: list[str] = Field(default_factory=list)
    dias: list[int] = Field(default_factory=lambda: [0, 1, 2, 3, 4])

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


@router.get("/novedades")
async def get_novedades_ppto_kontrol(
    desde: str | None = Query(default=None),
    hasta: str | None = Query(default=None),
) -> dict[str, Any]:
    """Consulta la API de solo lectura sin tocar Aryve para ver registros Kontrol recientes."""
    try:
        return await asyncio.to_thread(
            kontrol_api.consultar_registros_kontrol,
            desde=desde or kontrol_api.DEFAULT_FECHA_INICIO,
            hasta=hasta,
        )
    except Exception as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.post("/escanear/iniciar", status_code=status.HTTP_202_ACCEPTED)
async def post_iniciar_escaneo_ppto_kontrol(
    clave_obra: str = Query(default=""),
    id_obra: int | None = Query(default=None),
    forzar: bool = Query(default=False),
    desde: str | None = Query(default=None),
    hasta: str | None = Query(default=None),
    incremental: bool = Query(default=True),
    authorization: str | None = Header(default=None),
    session_cookie: str | None = Cookie(default=None, alias=SESSION_COOKIE_NAME),
) -> dict[str, Any]:
    _verificar_no_pausado()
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
                desde=desde,
                hasta=hasta,
                modo_incremental=incremental,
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


@router.get("/historial/cartera")
async def get_historial_cartera() -> dict[str, Any]:
    obras = await asyncio.to_thread(historial.listar_cartera)
    return {
        "obras": obras,
        "total_negativos": sum(int(o.get("total_suministros_negativos") or 0) for o in obras),
    }


@router.get("/historial/{clave}")
async def get_historial_obra(clave: str, dias: int = Query(default=30, ge=1, le=365)) -> dict[str, Any]:
    serie = await asyncio.to_thread(historial.historial_obra, clave, dias)
    return {"clave": clave.upper(), "serie": serie}


@router.get("/historial/{clave}/detalle")
async def get_detalle_obra(clave: str) -> dict[str, Any]:
    d = await asyncio.to_thread(historial.detalle_obra, clave)
    if d is None:
        raise HTTPException(status_code=404, detail="Sin historial para esta obra.")
    return d


@router.get("/escanear")
async def get_escanear_ppto_kontrol(
    clave_obra: str = Query(default=""),
    id_obra: int | None = Query(default=None),
    forzar: bool = Query(default=False),
    desde: str | None = Query(default=None),
    hasta: str | None = Query(default=None),
    incremental: bool = Query(default=True),
    authorization: str | None = Header(default=None),
    session_cookie: str | None = Cookie(default=None, alias=SESSION_COOKIE_NAME),
) -> dict[str, Any]:
    _verificar_no_pausado()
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
            desde=desde,
            hasta=hasta,
            modo_incremental=incremental,
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.post("/limpiar/asignacion")
async def post_limpiar_asignacion(
    body: LimpiarAsignacionRequest,
    authorization: str | None = Header(default=None),
    session_cookie: str | None = Cookie(default=None, alias=SESSION_COOKIE_NAME),
) -> dict[str, Any]:
    _verificar_no_pausado()
    u, p = await _optional_creds(authorization, session_cookie)
    try:
        return await asyncio.to_thread(
            limpiar_negativos_asignacion_sync,
            id_wbs=body.id_wbs,
            id_asignacion=body.id_asignacion,
            fila=body.fila,
            id_tabulador=body.id_tabulador,
            id_obra=body.id_obra,
            aryve_user=u,
            aryve_pass=p,
            negativos_antes_hint=body.negativos_antes,
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.post("/limpiar/iniciar", status_code=status.HTTP_202_ACCEPTED)
async def post_iniciar_limpieza_ppto_kontrol(
    body: LimpiarObraRequest,
    authorization: str | None = Header(default=None),
    session_cookie: str | None = Cookie(default=None, alias=SESSION_COOKIE_NAME),
) -> dict[str, Any]:
    _verificar_no_pausado()
    if not body.objetivos:
        raise HTTPException(status_code=400, detail="No se recibieron asignaciones para limpiar.")
    u, p = await _optional_creds(authorization, session_cookie)
    job_id = str(uuid.uuid4())
    total = len(body.objetivos)
    _SCAN_JOBS[job_id] = {
        "job_id": job_id,
        "status": "running",
        "progress": 0,
        "procesadas": 0,
        "total": total,
        "message": f"Iniciando limpieza de {total} asignación(es)...",
        "result": None,
        "error": None,
        "created_at": time.time(),
    }
    _prune_jobs()

    def _on_progress(procesadas: int, tot: int, msg: str) -> None:
        pct = int((procesadas / tot) * 100) if tot > 0 else 5
        _update_job(
            job_id,
            procesadas=procesadas,
            total=tot,
            progress=min(99, max(5, pct)),
            message=msg,
        )

    objetivos_dict = [o.model_dump() for o in body.objetivos]

    async def _runner() -> None:
        try:
            res = await asyncio.to_thread(
                limpiar_negativos_obra_sync,
                objetivos=objetivos_dict,
                id_obra=body.id_obra,
                aryve_user=u,
                aryve_pass=p,
                progress_cb=_on_progress,
            )
            _update_job(
                job_id,
                status="done",
                progress=100,
                message="Limpieza completada.",
                result=res,
            )
        except Exception as exc:
            _update_job(
                job_id,
                status="error",
                progress=100,
                message="Error al limpiar negativos.",
                error=str(exc) or exc.__class__.__name__,
            )

    asyncio.create_task(_runner())
    return {
        "job_id": job_id,
        "status": "running",
        "progress": 0,
        "message": _SCAN_JOBS[job_id]["message"],
    }


@router.get("/limpiar/estado/{job_id}")
async def get_estado_limpieza_ppto_kontrol(job_id: str) -> dict[str, Any]:
    job = _SCAN_JOBS.get(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Trabajo de limpieza no encontrado o expirado.")
    return {k: v for k, v in job.items() if k != "created_at"}


class ExplosionRequest(BaseModel):
    id_obra: int | None = None
    clave_obra: str = ""


@router.post("/explosion")
async def post_generar_explosion_ppto_kontrol(
    body: ExplosionRequest,
    authorization: str | None = Header(default=None),
    ek10_session: str | None = Cookie(default=None),
) -> dict[str, Any]:
    if PPTO_KONTROL_PAUSADO:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=_MSG_PAUSA)
    u, p = await _resolver_aryve_creds(authorization, ek10_session)
    try:
        return await asyncio.to_thread(
            generar_explosion_obra_sync,
            clave_obra=body.clave_obra,
            id_obra=body.id_obra,
            aryve_user=u,
            aryve_pass=p,
        )
    except Exception as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.get("/programacion")
async def get_programacion_ppto_kontrol() -> dict[str, Any]:
    return await asyncio.to_thread(programador.obtener_programacion)


@router.put("/programacion")
async def put_programacion_ppto_kontrol(body: GuardarProgramacionRequest) -> dict[str, Any]:
    return await asyncio.to_thread(
        programador.guardar_programacion,
        activo=body.activo,
        obras=[o.model_dump() for o in body.obras],
        horas=body.horas,
        dias=body.dias,
    )


@router.post("/programacion/ejecutar", status_code=status.HTTP_202_ACCEPTED)
async def post_ejecutar_programacion_ppto_kontrol(
    authorization: str | None = Header(default=None),
    session_cookie: str | None = Cookie(default=None, alias=SESSION_COOKIE_NAME),
) -> dict[str, Any]:
    _verificar_no_pausado()
    u, p = await _optional_creds(authorization, session_cookie)
    try:
        return await asyncio.to_thread(programador.iniciar_ejecucion_manual, u, p)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.post("/programacion/detener")
async def post_detener_programacion_ppto_kontrol() -> dict[str, Any]:
    TELEMETRIA.abortar_lote()
    return await asyncio.to_thread(programador.detener_ejecucion)


# ── Telemetría en vivo, Circuit Breaker y Control Remoto (Android / Web) ──


class TelemetriaControlRequest(BaseModel):
    accion: str  # pausar | reanudar | abortar | abrir_circuito | resetear_circuito
    motivo: str | None = None


class TelemetriaConfigRequest(BaseModel):
    pausa_base_escaneo_s: float | None = None
    pausa_base_limpieza_s: float | None = None
    umbral_degradado_ms: float | None = None
    umbral_critico_ms: float | None = None
    umbral_errores_consecutivos: int | None = None
    scan_workers: int | None = None


@router.get("/telemetria")
async def get_telemetria_ppto_kontrol(
    ultimos_eventos: int = Query(default=40, ge=1, le=120),
) -> dict[str, Any]:
    return TELEMETRIA.snapshot(modulo_pausado=PPTO_KONTROL_PAUSADO, ultimos_eventos=ultimos_eventos)


@router.get("/telemetria/calendario")
async def get_telemetria_calendario(
    dias: int = Query(default=60, ge=1, le=365),
) -> dict[str, Any]:
    items = await asyncio.to_thread(TELEMETRIA.obtener_calendario_dias, dias)
    return {"dias": items}


@router.get("/telemetria/stream")
async def stream_telemetria_ppto_kontrol(
    ultimos_eventos: int = Query(default=30, ge=1, le=120),
) -> StreamingResponse:
    async def _gen():
        while True:
            snap = TELEMETRIA.snapshot(
                modulo_pausado=PPTO_KONTROL_PAUSADO,
                ultimos_eventos=ultimos_eventos,
            )
            yield f"data: {json.dumps(snap, ensure_ascii=False)}\n\n"
            await asyncio.sleep(1.0)

    return StreamingResponse(
        _gen(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.post("/telemetria/control")
async def post_control_telemetria(body: TelemetriaControlRequest) -> dict[str, Any]:
    acc = (body.accion or "").strip().lower()
    if acc == "pausar":
        TELEMETRIA.pausar_lote()
    elif acc == "reanudar":
        TELEMETRIA.reanudar_lote()
    elif acc == "abortar":
        TELEMETRIA.abortar_lote()
        await asyncio.to_thread(programador.detener_ejecucion)
    elif acc == "abrir_circuito":
        TELEMETRIA.abrir_circuito_manual(body.motivo or "Kill switch manual desde app")
        await asyncio.to_thread(programador.detener_ejecucion)
    elif acc == "resetear_circuito":
        TELEMETRIA.resetear_circuito()
    else:
        raise HTTPException(
            status_code=400,
            detail="Acción inválida. Usa: pausar, reanudar, abortar, abrir_circuito o resetear_circuito.",
        )
    return TELEMETRIA.snapshot(modulo_pausado=PPTO_KONTROL_PAUSADO)


@router.put("/telemetria/config")
async def put_config_telemetria(body: TelemetriaConfigRequest) -> dict[str, Any]:
    TELEMETRIA.actualizar_config(
        pausa_base_escaneo_s=body.pausa_base_escaneo_s,
        pausa_base_limpieza_s=body.pausa_base_limpieza_s,
        umbral_degradado_ms=body.umbral_degradado_ms,
        umbral_critico_ms=body.umbral_critico_ms,
        umbral_errores_consecutivos=body.umbral_errores_consecutivos,
        scan_workers=body.scan_workers,
    )
    return TELEMETRIA.snapshot(modulo_pausado=PPTO_KONTROL_PAUSADO)
