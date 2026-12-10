"""Router FastAPI para Permisos de Proyecto / Obra."""
from __future__ import annotations

from fastapi import APIRouter, Cookie, Header, HTTPException
from pydantic import BaseModel, Field

from app.modules.login.service import (
    SESSION_COOKIE_NAME,
    extract_uid_from_request,
    get_user_aryve_credentials,
)

router = APIRouter(prefix="/proyectos-gestion", tags=["proyectos-gestion"])


class AsignarPermisoPayload(BaseModel):
    usuario_id: str = Field(..., min_length=1)
    usuario_nombre: str = ""
    posicion_clave: str = ""
    posicion_nombre: str = ""
    obra_id: int | None = None
    obra_clave: str = Field(..., min_length=1)
    obra_nombre: str = ""


@router.post("/permisos/asignar")
async def post_asignar_permiso(
    payload: AsignarPermisoPayload,
    authorization: str | None = Header(default=None),
    session_cookie: str | None = Cookie(default=None, alias=SESSION_COOKIE_NAME),
):
    uid = extract_uid_from_request(authorization, session_cookie)
    await get_user_aryve_credentials(uid)
    raise HTTPException(
        status_code=501,
        detail=(
            f"Listo para conectar HTTP de Aryve ({payload.usuario_nombre or payload.usuario_id} · "
            f"{payload.posicion_nombre or payload.posicion_clave} → {payload.obra_clave}). "
            "Falta capturar el cURL de guardado de permisos en Aryve."
        ),
    )
