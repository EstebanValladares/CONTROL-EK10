from __future__ import annotations

from fastapi import APIRouter, Cookie, Header, HTTPException, Query
from pydantic import BaseModel, Field

from app.modules.login.service import (
    SESSION_COOKIE_NAME,
    extract_uid_from_request,
    get_user_aryve_credentials,
)
from app.modules.proyectos_gestion.service import (
    depurar_permisos_proyectos,
    desasignar_posiciones_proyecto,
    listar_proyectos,
    obtener_posiciones_proyecto,
)

router = APIRouter(prefix="/proyectos-gestion", tags=["proyectos-gestion"])


async def _creds_for_request(
    authorization: str | None,
    session_cookie: str | None,
) -> tuple[str, str]:
    uid = extract_uid_from_request(authorization, session_cookie)
    return await get_user_aryve_credentials(uid)


class DepurarPermisosPayload(BaseModel):
    proyectos: list[str | int] = Field(default_factory=list)
    usuarios_protegidos: list[str] = Field(default_factory=list)


class DesasignarPosicionesPayload(BaseModel):
    ids_posiciones: list[int] = Field(default_factory=list)


@router.get("/proyectos")
async def get_proyectos(
    search: str = Query(default=""),
    authorization: str | None = Header(default=None),
    session_cookie: str | None = Cookie(default=None, alias=SESSION_COOKIE_NAME),
):
    aryve_user, aryve_pass = await _creds_for_request(authorization, session_cookie)
    try:
        return {"items": await listar_proyectos(aryve_user, aryve_pass, search)}
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/proyectos/{id_proyecto}/posiciones")
async def get_posiciones_proyecto(
    id_proyecto: int,
    authorization: str | None = Header(default=None),
    session_cookie: str | None = Cookie(default=None, alias=SESSION_COOKIE_NAME),
):
    aryve_user, aryve_pass = await _creds_for_request(authorization, session_cookie)
    try:
        return {"items": await obtener_posiciones_proyecto(aryve_user, aryve_pass, id_proyecto)}
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/depurar-permisos")
async def post_depurar_permisos(
    payload: DepurarPermisosPayload,
    authorization: str | None = Header(default=None),
    session_cookie: str | None = Cookie(default=None, alias=SESSION_COOKIE_NAME),
):
    aryve_user, aryve_pass = await _creds_for_request(authorization, session_cookie)
    try:
        return await depurar_permisos_proyectos(
            aryve_user,
            aryve_pass,
            proyectos=payload.proyectos,
            usuarios_protegidos=payload.usuarios_protegidos,
        )
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/proyectos/{id_proyecto}/desasignar")
async def post_desasignar_posiciones(
    id_proyecto: int,
    payload: DesasignarPosicionesPayload,
    authorization: str | None = Header(default=None),
    session_cookie: str | None = Cookie(default=None, alias=SESSION_COOKIE_NAME),
):
    aryve_user, aryve_pass = await _creds_for_request(authorization, session_cookie)
    try:
        return await desasignar_posiciones_proyecto(
            aryve_user,
            aryve_pass,
            id_proyecto=id_proyecto,
            ids_posiciones=payload.ids_posiciones,
        )
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
