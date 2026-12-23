"""Router FastAPI para el módulo espejo de Puffy Web."""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Cookie, Header, HTTPException
from pydantic import BaseModel, Field

from app.modules.login.service import SESSION_COOKIE_NAME, extract_uid_from_request
from app.modules.puffy.service import (
    puffy_apartados,
    puffy_cambiar_clave,
    puffy_chat,
    puffy_confirmar_accion,
    puffy_entrar,
    puffy_estado,
    puffy_limpiar_historial,
    puffy_marcar_avisos_leidas,
    puffy_nueva_conversacion,
    puffy_salir,
)

router = APIRouter(prefix="/puffy", tags=["puffy"])


class PuffyEntrarPayload(BaseModel):
    usuario: str = Field(..., min_length=1, max_length=120)
    clave: str = Field(..., min_length=1, max_length=200)


class PuffyChatPayload(BaseModel):
    texto: str = Field(..., min_length=1, max_length=4000)


class PuffyConfirmarPayload(BaseModel):
    seleccion: Any = None


class PuffyAvisosLeidasPayload(BaseModel):
    ids: list[Any] = Field(default_factory=list)


class PuffyCambiarClavePayload(BaseModel):
    actual: str = Field(..., min_length=1, max_length=200)
    nueva: str = Field(..., min_length=1, max_length=200)


@router.get("/estado")
async def get_puffy_estado(
    authorization: str | None = Header(default=None),
    session_cookie: str | None = Cookie(default=None, alias=SESSION_COOKIE_NAME),
):
    uid = extract_uid_from_request(authorization, session_cookie)
    return await puffy_estado(uid)


@router.post("/entrar")
async def post_puffy_entrar(
    payload: PuffyEntrarPayload,
    authorization: str | None = Header(default=None),
    session_cookie: str | None = Cookie(default=None, alias=SESSION_COOKIE_NAME),
):
    uid = extract_uid_from_request(authorization, session_cookie)
    try:
        return await puffy_entrar(uid, payload.usuario, payload.clave)
    except PermissionError as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/salir")
async def post_puffy_salir(
    authorization: str | None = Header(default=None),
    session_cookie: str | None = Cookie(default=None, alias=SESSION_COOKIE_NAME),
):
    uid = extract_uid_from_request(authorization, session_cookie)
    return await puffy_salir(uid)


@router.post("/chat")
async def post_puffy_chat(
    payload: PuffyChatPayload,
    authorization: str | None = Header(default=None),
    session_cookie: str | None = Cookie(default=None, alias=SESSION_COOKIE_NAME),
):
    uid = extract_uid_from_request(authorization, session_cookie)
    try:
        return await puffy_chat(uid, payload.texto)
    except PermissionError as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/acciones/{accion_id}/confirmar")
async def post_puffy_confirmar(
    accion_id: str,
    payload: PuffyConfirmarPayload,
    authorization: str | None = Header(default=None),
    session_cookie: str | None = Cookie(default=None, alias=SESSION_COOKIE_NAME),
):
    uid = extract_uid_from_request(authorization, session_cookie)
    try:
        return await puffy_confirmar_accion(uid, accion_id, payload.seleccion)
    except PermissionError as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.delete("/historial")
async def delete_puffy_historial(
    authorization: str | None = Header(default=None),
    session_cookie: str | None = Cookie(default=None, alias=SESSION_COOKIE_NAME),
):
    uid = extract_uid_from_request(authorization, session_cookie)
    return await puffy_limpiar_historial(uid)


@router.post("/nueva")
async def post_puffy_nueva(
    authorization: str | None = Header(default=None),
    session_cookie: str | None = Cookie(default=None, alias=SESSION_COOKIE_NAME),
):
    uid = extract_uid_from_request(authorization, session_cookie)
    try:
        return await puffy_nueva_conversacion(uid)
    except PermissionError as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/apartados")
async def get_puffy_apartados(
    authorization: str | None = Header(default=None),
    session_cookie: str | None = Cookie(default=None, alias=SESSION_COOKIE_NAME),
):
    uid = extract_uid_from_request(authorization, session_cookie)
    try:
        return await puffy_apartados(uid)
    except PermissionError as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/avisos/leidas")
async def post_puffy_avisos_leidas(
    payload: PuffyAvisosLeidasPayload,
    authorization: str | None = Header(default=None),
    session_cookie: str | None = Cookie(default=None, alias=SESSION_COOKIE_NAME),
):
    uid = extract_uid_from_request(authorization, session_cookie)
    try:
        return await puffy_marcar_avisos_leidas(uid, payload.ids)
    except PermissionError as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/cambiar-clave")
async def post_puffy_cambiar_clave(
    payload: PuffyCambiarClavePayload,
    authorization: str | None = Header(default=None),
    session_cookie: str | None = Cookie(default=None, alias=SESSION_COOKIE_NAME),
):
    uid = extract_uid_from_request(authorization, session_cookie)
    try:
        return await puffy_cambiar_clave(uid, payload.actual, payload.nueva)
    except PermissionError as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
