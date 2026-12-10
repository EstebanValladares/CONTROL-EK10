"""Router FastAPI para Permisos de Proyecto / Obra."""
from __future__ import annotations

from fastapi import APIRouter, Cookie, Header, HTTPException, Query
from pydantic import BaseModel, Field

from app.modules.login.service import (
    SESSION_COOKIE_NAME,
    extract_uid_from_request,
    get_user_aryve_credentials,
)
from app.modules.proyectos_gestion.service import (
    asignar_permiso_proyecto_aryve,
    listar_permisos_proyecto_aryve,
)

router = APIRouter(prefix="/proyectos-gestion", tags=["proyectos-gestion"])


class AsignarPermisoPayload(BaseModel):
    usuario_id: str = Field(..., min_length=1)
    usuario_nombre: str = ""
    posicion_clave: str = ""
    posicion_nombre: str = ""
    obra_id: int | None = None
    id_proyecto: int | None = None
    obra_clave: str = Field(..., min_length=1)
    obra_nombre: str = ""


@router.get("/permisos/lista")
async def get_permisos_lista(
    obra: str = Query(default=""),
    id_proyecto: int | None = Query(default=None),
    authorization: str | None = Header(default=None),
    session_cookie: str | None = Cookie(default=None, alias=SESSION_COOKIE_NAME),
):
    uid = extract_uid_from_request(authorization, session_cookie)
    aryve_user, aryve_pass = await get_user_aryve_credentials(uid)
    try:
        return await listar_permisos_proyecto_aryve(
            aryve_user=aryve_user,
            aryve_pass=aryve_pass,
            obra_clave=obra,
            id_proyecto=id_proyecto,
        )
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/permisos/asignar")
async def post_asignar_permiso(
    payload: AsignarPermisoPayload,
    authorization: str | None = Header(default=None),
    session_cookie: str | None = Cookie(default=None, alias=SESSION_COOKIE_NAME),
):
    uid = extract_uid_from_request(authorization, session_cookie)
    aryve_user, aryve_pass = await get_user_aryve_credentials(uid)
    try:
        return await asignar_permiso_proyecto_aryve(
            aryve_user=aryve_user,
            aryve_pass=aryve_pass,
            usuario_id=payload.usuario_id,
            usuario_nombre=payload.usuario_nombre,
            posicion_clave=payload.posicion_clave,
            posicion_nombre=payload.posicion_nombre,
            obra_id=payload.obra_id,
            id_proyecto=payload.id_proyecto,
            obra_clave=payload.obra_clave,
        )
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
