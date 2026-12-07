"""Router FastAPI para consultas de Escalatoria de Precios & Obras."""
import asyncio
from typing import Any
from fastapi import APIRouter, Cookie, Header, HTTPException, Query

from app.modules.escalatorias.service import (
    consultar_tabla_insumos_sync,
    obtener_detalle_sync,
    obtener_resumen_sync,
    sincronizar_enkontrol_sync,
)
from app.modules.login.service import (
    SESSION_COOKIE_NAME,
    extract_uid_from_request,
    get_user_aryve_credentials,
)

router = APIRouter(prefix="/escalatorias", tags=["escalatorias"])


async def _optional_creds(
    authorization: str | None,
    session_cookie: str | None,
) -> tuple[str, str]:
    try:
        uid = extract_uid_from_request(authorization, session_cookie)
        return await get_user_aryve_credentials(uid)
    except Exception:
        return ("", "")


@router.get("/resumen")
async def get_resumen_escalatorias() -> dict[str, Any]:
    return await asyncio.to_thread(obtener_resumen_sync)


@router.get("/tabla-insumos")
async def get_tabla_insumos_escalatorias(
    obra: str = Query(default=""),
    folio_oc: str = Query(default=""),
    ver_todo: bool = Query(default=False),
    limite: int = Query(default=80, ge=1, le=200),
    authorization: str | None = Header(default=None),
    session_cookie: str | None = Cookie(default=None, alias=SESSION_COOKIE_NAME),
) -> dict[str, Any]:
    u, p = await _optional_creds(authorization, session_cookie)
    return await asyncio.to_thread(
        consultar_tabla_insumos_sync,
        obra=obra,
        folio_oc=folio_oc,
        ver_todo=ver_todo,
        limite=limite,
        aryve_user=u,
        aryve_pass=p,
    )


@router.get("/{id_escalatoria}/detalle")
async def get_detalle_escalatoria(
    id_escalatoria: int,
    authorization: str | None = Header(default=None),
    session_cookie: str | None = Cookie(default=None, alias=SESSION_COOKIE_NAME),
) -> dict[str, Any]:
    u, p = await _optional_creds(authorization, session_cookie)
    detalle = await asyncio.to_thread(obtener_detalle_sync, id_escalatoria, u, p)
    if not detalle:
        raise HTTPException(status_code=404, detail="Escalatoria no encontrada.")
    return detalle


@router.post("/sincronizar")
async def post_sincronizar_escalatorias(
    authorization: str | None = Header(default=None),
    session_cookie: str | None = Cookie(default=None, alias=SESSION_COOKIE_NAME),
) -> dict[str, Any]:
    u, p = await _optional_creds(authorization, session_cookie)
    return await asyncio.to_thread(sincronizar_enkontrol_sync, u, p)
