import asyncio
import json
import uuid
from datetime import datetime, timezone
from typing import Any, AsyncGenerator
from fastapi import APIRouter, Cookie, Header, HTTPException, Query, Request, status
from fastapi.responses import StreamingResponse

from app.core.playwright_runner import run_playwright_coro
from app.modules.login.service import (
    SESSION_COOKIE_NAME,
    extract_uid_from_request,
    get_user_aryve_credentials,
)
from app.modules.usuarios.automation.posicion_bot import ejecutar_alta_posicion_playwright
from app.modules.usuarios.automation.usuario_bot import (
    ejecutar_alta_completa_playwright,
    ejecutar_alta_usuario_playwright,
)
from app.modules.usuarios.schemas import (
    AltaCompletaRequest,
    CrearAryveJobResponse,
    PosicionCreateRequest,
    PosicionOut,
    PosicionesListResponse,
    SyncAryveResponse,
    UsuarioCreateRequest,
    UsuarioOut,
    UsuarioUpdateRequest,
)
from app.modules.usuarios.service import (
    actualizar_usuario,
    crear_posicion,
    crear_usuario,
    listar_posiciones,
    listar_usuarios,
    obtener_siguiente_consecutivo_rapido,
    recalcular_posiciones_en_vivo,
    sincronizar_usuarios_aryve,
)

router = APIRouter(prefix="/usuarios", tags=["usuarios"])

# Estado en memoria para progreso en tiempo real (funciona con o sin Redis en local)
_ARYVE_JOB_STATES: dict[str, dict[str, Any]] = {}


def _set_job_state(
    job_id: str,
    status_str: str,
    progress: int,
    message: str,
    result: dict[str, Any] | None = None,
    error: str | None = None,
) -> None:
    _ARYVE_JOB_STATES[job_id] = {
        "job_id": job_id,
        "status": status_str,
        "progress": progress,
        "message": message,
        "result": result,
        "error": error,
        "updated_at": datetime.now(timezone.utc).isoformat(),
    }


@router.get("/posiciones", response_model=PosicionesListResponse)
async def get_posiciones(forzar: bool = Query(default=False)) -> PosicionesListResponse:
    return await listar_posiciones(forzar=forzar)


@router.post("/posiciones", response_model=PosicionOut, status_code=status.HTTP_201_CREATED)
async def post_posicion(body: PosicionCreateRequest) -> PosicionOut:
    return await crear_posicion(body)


@router.get("/posiciones/siguiente")
async def get_siguiente_posicion() -> dict[str, str]:
    """Consulta silenciosa de 1 sola lectura (META_CONSECUTIVO) para sincronizar entre compañeros."""
    return await obtener_siguiente_consecutivo_rapido()


@router.post("/posiciones/recalcular", response_model=PosicionesListResponse)
async def post_recalcular_posiciones() -> PosicionesListResponse:
    """Sincroniza en vivo con Aryve y Firestore para obtener la siguiente clave POS-XXXX real."""
    return await recalcular_posiciones_en_vivo()


@router.post("/posiciones/crear-aryve", response_model=CrearAryveJobResponse, status_code=status.HTTP_202_ACCEPTED)
async def post_crear_posicion_aryve(
    body: PosicionCreateRequest,
    authorization: str | None = Header(default=None),
    session_cookie: str | None = Cookie(default=None, alias=SESSION_COOKIE_NAME),
) -> CrearAryveJobResponse:
    """Lanza el alta y guardado de Posición en Aryve con Playwright headless en segundo plano."""
    uid = extract_uid_from_request(authorization, session_cookie)
    aryve_user, aryve_pass = await get_user_aryve_credentials(uid)
    job_id = str(uuid.uuid4())
    _set_job_state(job_id, "queued", 0, "En cola para Playwright...")

    async def _runner() -> None:
        async def _progress(pct: int, msg: str) -> None:
            _set_job_state(job_id, "running", pct, msg)

        try:
            res = await run_playwright_coro(
                lambda: ejecutar_alta_posicion_playwright(
                    body.model_dump(), _progress, aryve_user=aryve_user, aryve_pass=aryve_pass
                )
            )
            await crear_posicion(body)
            _set_job_state(job_id, "done", 100, f"Posición {body.clave} guardada en Aryve y Firestore.", result=res)
        except Exception as exc:
            err_detail = str(exc) or exc.__class__.__name__
            print(f"[CrearPosicionAryve] Error: {err_detail}")
            _set_job_state(job_id, "error", 100, "Error creando posición en Aryve", error=err_detail)

    asyncio.create_task(_runner())
    return CrearAryveJobResponse(job_id=job_id, status="queued")


@router.post("/crear-completo-aryve", response_model=CrearAryveJobResponse, status_code=status.HTTP_202_ACCEPTED)
async def post_crear_completo_aryve(
    body: AltaCompletaRequest,
    authorization: str | None = Header(default=None),
    session_cookie: str | None = Cookie(default=None, alias=SESSION_COOKIE_NAME),
) -> CrearAryveJobResponse:
    """Crea Posición y Usuario en Aryve en una sola sesión Playwright (doble velocidad)."""
    uid = extract_uid_from_request(authorization, session_cookie)
    aryve_user, aryve_pass = await get_user_aryve_credentials(uid)
    job_id = str(uuid.uuid4())
    _set_job_state(job_id, "queued", 0, "En cola para sesión única Playwright...")

    async def _runner() -> None:
        async def _progress(pct: int, msg: str) -> None:
            prev_res = (_ARYVE_JOB_STATES.get(job_id) or {}).get("result")
            _set_job_state(job_id, "running", pct, msg, result=prev_res)

        async def _on_pos_done(_pos_res: dict[str, Any]) -> None:
            await crear_posicion(body.posicion)
            _set_job_state(
                job_id,
                "running",
                52,
                f"Posición {body.posicion.clave} guardada. Creando usuario...",
                result={"posicion_ok": True},
            )

        try:
            res = await run_playwright_coro(
                lambda: ejecutar_alta_completa_playwright(
                    body.posicion.model_dump(),
                    body.usuario.model_dump(),
                    _progress,
                    on_posicion_done=_on_pos_done,
                    aryve_user=aryve_user,
                    aryve_pass=aryve_pass,
                )
            )
            await crear_usuario(body.usuario, extra=res.get("usuario"))
            _set_job_state(
                job_id,
                "done",
                100,
                "Posición y Usuario creados en una sola sesión.",
                result={"posicion_ok": True, **res},
            )
        except Exception as exc:
            err_detail = str(exc) or exc.__class__.__name__
            prev_res = (_ARYVE_JOB_STATES.get(job_id) or {}).get("result")
            print(f"[CrearCompletoAryve] Error: {err_detail}")
            _set_job_state(
                job_id,
                "error",
                100,
                "Error en flujo completo Playwright",
                result=prev_res,
                error=err_detail,
            )

    asyncio.create_task(_runner())
    return CrearAryveJobResponse(job_id=job_id, status="queued")


@router.get("/posiciones/crear-aryve/{job_id}/stream")
async def stream_crear_posicion_aryve(request: Request, job_id: str) -> StreamingResponse:
    """Stream SSE silencioso del progreso de creación de posición."""

    async def _events() -> AsyncGenerator[str, None]:
        last_sent = ""
        while True:
            if await request.is_disconnected():
                break
            state = _ARYVE_JOB_STATES.get(job_id)
            if state:
                encoded = json.dumps(state, default=str)
                if encoded != last_sent:
                    last_sent = encoded
                    yield f"data: {encoded}\n\n"
                    if state["status"] in {"done", "error"}:
                        break
            await asyncio.sleep(0.35)

    return StreamingResponse(_events(), media_type="text/event-stream")


@router.get("", response_model=list[UsuarioOut])
async def get_usuarios() -> list[UsuarioOut]:
    return await listar_usuarios()


@router.post("", response_model=UsuarioOut, status_code=status.HTTP_201_CREATED)
async def post_usuario(body: UsuarioCreateRequest) -> UsuarioOut:
    return await crear_usuario(body)


@router.post("/crear-aryve", response_model=CrearAryveJobResponse, status_code=status.HTTP_202_ACCEPTED)
async def post_crear_usuario_aryve(
    body: UsuarioCreateRequest,
    authorization: str | None = Header(default=None),
    session_cookie: str | None = Cookie(default=None, alias=SESSION_COOKIE_NAME),
) -> CrearAryveJobResponse:
    """Lanza el alta de usuario en Aryve con Playwright headless en segundo plano."""
    uid = extract_uid_from_request(authorization, session_cookie)
    aryve_user, aryve_pass = await get_user_aryve_credentials(uid)
    job_id = str(uuid.uuid4())
    _set_job_state(job_id, "queued", 0, "En cola para Playwright...")

    async def _runner() -> None:
        async def _progress(pct: int, msg: str) -> None:
            _set_job_state(job_id, "running", pct, msg)

        try:
            res = await run_playwright_coro(
                lambda: ejecutar_alta_usuario_playwright(
                    body.model_dump(), _progress, aryve_user=aryve_user, aryve_pass=aryve_pass
                )
            )
            await crear_usuario(body, extra=res)
            _set_job_state(job_id, "done", 100, "Usuario creado en Aryve y Firestore.", result=res)
        except Exception as exc:
            err_detail = str(exc) or exc.__class__.__name__
            print(f"[CrearUsuarioAryve] Error: {err_detail}")
            _set_job_state(job_id, "error", 100, "Error en automatización Playwright", error=err_detail)

    asyncio.create_task(_runner())
    return CrearAryveJobResponse(job_id=job_id, status="queued")


@router.post("/crear-completo-aryve", response_model=CrearAryveJobResponse, status_code=status.HTTP_202_ACCEPTED)
async def post_crear_completo_aryve(
    body: AltaCompletaRequest,
    authorization: str | None = Header(default=None),
    session_cookie: str | None = Cookie(default=None, alias=SESSION_COOKIE_NAME),
) -> CrearAryveJobResponse:
    """Crea Posición y Usuario en Aryve en una sola sesión Playwright (doble velocidad)."""
    uid = extract_uid_from_request(authorization, session_cookie)
    aryve_user, aryve_pass = await get_user_aryve_credentials(uid)
    job_id = str(uuid.uuid4())
    _set_job_state(job_id, "queued", 0, "En cola para sesión única Playwright...")

    async def _runner() -> None:
        async def _progress(pct: int, msg: str) -> None:
            prev_res = (_ARYVE_JOB_STATES.get(job_id) or {}).get("result")
            _set_job_state(job_id, "running", pct, msg, result=prev_res)

        async def _on_pos_done(_pos_res: dict[str, Any]) -> None:
            await crear_posicion(body.posicion)
            _set_job_state(
                job_id,
                "running",
                52,
                f"Posición {body.posicion.clave} guardada. Creando usuario...",
                result={"posicion_ok": True},
            )

        try:
            res = await run_playwright_coro(
                lambda: ejecutar_alta_completa_playwright(
                    body.posicion.model_dump(),
                    body.usuario.model_dump(),
                    _progress,
                    on_posicion_done=_on_pos_done,
                    aryve_user=aryve_user,
                    aryve_pass=aryve_pass,
                )
            )
            await crear_usuario(body.usuario, extra=res.get("usuario"))
            _set_job_state(
                job_id,
                "done",
                100,
                "Posición y Usuario creados en una sola sesión.",
                result={"posicion_ok": True, **res},
            )
        except Exception as exc:
            err_detail = str(exc) or exc.__class__.__name__
            prev_res = (_ARYVE_JOB_STATES.get(job_id) or {}).get("result")
            print(f"[CrearCompletoAryve] Error: {err_detail}")
            _set_job_state(
                job_id,
                "error",
                100,
                "Error en flujo completo Playwright",
                result=prev_res,
                error=err_detail,
            )

    asyncio.create_task(_runner())
    return CrearAryveJobResponse(job_id=job_id, status="queued")


@router.get("/crear-aryve/{job_id}/stream")
async def stream_crear_aryve(request: Request, job_id: str) -> StreamingResponse:
    """Stream SSE con el progreso en tiempo real del bot Playwright."""

    async def _events() -> AsyncGenerator[str, None]:
        last_sent = ""
        while True:
            if await request.is_disconnected():
                break
            state = _ARYVE_JOB_STATES.get(job_id)
            if state:
                encoded = json.dumps(state, default=str)
                if encoded != last_sent:
                    last_sent = encoded
                    yield f"data: {encoded}\n\n"
                    if state["status"] in {"done", "error"}:
                        break
            await asyncio.sleep(0.35)

    return StreamingResponse(_events(), media_type="text/event-stream")


@router.post("/sincronizar-aryve", response_model=SyncAryveResponse)
async def post_sincronizar_aryve() -> SyncAryveResponse:
    try:
        return await sincronizar_usuarios_aryve()
    except RuntimeError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.patch("/{uid}", response_model=UsuarioOut)
async def patch_usuario(uid: str, body: UsuarioUpdateRequest) -> UsuarioOut:
    updated = await actualizar_usuario(uid, body)
    if updated is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Usuario no encontrado",
        )
    return updated
