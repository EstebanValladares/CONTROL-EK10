"""Router FastAPI para Chat de Equipo EK10 (sesión real, presencia en línea y borrado)."""
import asyncio
from typing import Any
from fastapi import APIRouter, Cookie, Header, HTTPException, Query, status
from pydantic import BaseModel, Field

from app.modules.chat.service import (
    eliminar_conversacion_sync,
    eliminar_mensaje_sync,
    enviar_mensaje_sync,
    guardar_tema_usuario_sync,
    marcar_offline_sync,
    obtener_escribiendo_canal_sync,
    obtener_mensajes_sync,
    obtener_resumen_no_leidos_sync,
    obtener_tema_usuario_sync,
    obtener_usuarios_y_canales_sync,
    registrar_escribiendo_sync,
    registrar_presencia_sync,
)
from app.modules.login.service import SESSION_COOKIE_NAME, verify_session_token

router = APIRouter(prefix="/chat", tags=["chat"])


class EnviarMensajeRequest(BaseModel):
    canal: str = Field(default="general", max_length=120)
    texto: str = Field(..., min_length=1, max_length=2000)
    destinatario_id: str = Field(default="", max_length=120)
    destinatario_nombre: str = Field(default="", max_length=160)
    reply_to_id: int | None = Field(default=None, ge=1)
    reply_to_nombre: str = Field(default="", max_length=160)
    reply_to_texto: str = Field(default="", max_length=300)


class EliminarChatRequest(BaseModel):
    canal: str = Field(..., min_length=1, max_length=120)


class EscribiendoRequest(BaseModel):
    canal: str = Field(default="general", max_length=120)
    activo: bool = True
    destinatario_id: str = Field(default="", max_length=120)


class TemaChatRequest(BaseModel):
    tema_id: str = Field(..., min_length=1, max_length=40)


def _require_session_user(
    authorization: str | None,
    session_cookie: str | None,
) -> dict[str, Any]:
    token = (
        authorization.removeprefix("Bearer ").strip()
        if authorization and authorization.startswith("Bearer ")
        else session_cookie
    )
    payload = verify_session_token(token) if token else None
    if not payload or not payload.get("uid"):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Sesión inválida o expirada para el chat.",
        )
    return {
        "uid": str(payload["uid"]).strip().lower(),
        "nombre": str(payload.get("nombre") or payload["uid"]).strip(),
        "rol": str(payload.get("rol") or "cliente").strip(),
    }


@router.post("/presencia")
async def post_presencia(
    authorization: str | None = Header(default=None),
    session_cookie: str | None = Cookie(default=None, alias=SESSION_COOKIE_NAME),
) -> dict[str, Any]:
    u = _require_session_user(authorization, session_cookie)
    return await asyncio.to_thread(registrar_presencia_sync, u["uid"], u["nombre"], u["rol"])


@router.post("/offline")
async def post_offline(
    authorization: str | None = Header(default=None),
    session_cookie: str | None = Cookie(default=None, alias=SESSION_COOKIE_NAME),
) -> dict[str, Any]:
    try:
        u = _require_session_user(authorization, session_cookie)
    except HTTPException:
        return {"ok": True}
    return await asyncio.to_thread(marcar_offline_sync, u["uid"])


@router.get("/resumen")
async def get_resumen_chat(
    authorization: str | None = Header(default=None),
    session_cookie: str | None = Cookie(default=None, alias=SESSION_COOKIE_NAME),
) -> dict[str, Any]:
    u = _require_session_user(authorization, session_cookie)
    await asyncio.to_thread(registrar_presencia_sync, u["uid"], u["nombre"], u["rol"])
    return await asyncio.to_thread(obtener_resumen_no_leidos_sync, u["uid"])


@router.get("/usuarios")
async def get_usuarios_chat(
    authorization: str | None = Header(default=None),
    session_cookie: str | None = Cookie(default=None, alias=SESSION_COOKIE_NAME),
) -> dict[str, Any]:
    u = _require_session_user(authorization, session_cookie)
    await asyncio.to_thread(registrar_presencia_sync, u["uid"], u["nombre"], u["rol"])
    return await asyncio.to_thread(obtener_usuarios_y_canales_sync, u["uid"])


@router.get("/mensajes")
async def get_mensajes_chat(
    canal: str = Query(default="general"),
    desde_id: int = Query(default=0, ge=0),
    limite: int = Query(default=100, ge=1, le=300),
    authorization: str | None = Header(default=None),
    session_cookie: str | None = Cookie(default=None, alias=SESSION_COOKIE_NAME),
) -> dict[str, Any]:
    u = _require_session_user(authorization, session_cookie)
    await asyncio.to_thread(registrar_presencia_sync, u["uid"], u["nombre"], u["rol"])
    mensajes = await asyncio.to_thread(obtener_mensajes_sync, canal, u["uid"], desde_id, limite)
    escribiendo = obtener_escribiendo_canal_sync(canal, u["uid"])
    return {"ok": True, "canal": canal, "mensajes": mensajes, "escribiendo": escribiendo}


@router.post("/escribiendo")
async def post_escribiendo(
    body: EscribiendoRequest,
    authorization: str | None = Header(default=None),
    session_cookie: str | None = Cookie(default=None, alias=SESSION_COOKIE_NAME),
) -> dict[str, Any]:
    u = _require_session_user(authorization, session_cookie)
    return registrar_escribiendo_sync(body.canal, u["uid"], u["nombre"], body.activo, body.destinatario_id)


@router.post("/enviar")
async def post_enviar_mensaje(
    body: EnviarMensajeRequest,
    authorization: str | None = Header(default=None),
    session_cookie: str | None = Cookie(default=None, alias=SESSION_COOKIE_NAME),
) -> dict[str, Any]:
    u = _require_session_user(authorization, session_cookie)
    await asyncio.to_thread(registrar_presencia_sync, u["uid"], u["nombre"], u["rol"])
    res = await asyncio.to_thread(
        enviar_mensaje_sync,
        body.canal,
        u["uid"],
        u["nombre"],
        u["rol"],
        body.texto,
        body.destinatario_id,
        body.destinatario_nombre,
        body.reply_to_id,
        body.reply_to_nombre,
        body.reply_to_texto,
    )
    if not res.get("ok"):
        raise HTTPException(status_code=400, detail=res.get("error") or "Error enviando mensaje.")
    return res


@router.delete("/mensajes/{msg_id}")
async def delete_mensaje_chat(
    msg_id: int,
    authorization: str | None = Header(default=None),
    session_cookie: str | None = Cookie(default=None, alias=SESSION_COOKIE_NAME),
) -> dict[str, Any]:
    u = _require_session_user(authorization, session_cookie)
    res = await asyncio.to_thread(eliminar_mensaje_sync, msg_id, u["uid"], u["rol"])
    if not res.get("ok"):
        raise HTTPException(status_code=403, detail=res.get("error") or "No se pudo eliminar el mensaje.")
    return res


@router.post("/eliminar")
async def post_eliminar_chat(
    body: EliminarChatRequest,
    authorization: str | None = Header(default=None),
    session_cookie: str | None = Cookie(default=None, alias=SESSION_COOKIE_NAME),
) -> dict[str, Any]:
    u = _require_session_user(authorization, session_cookie)
    res = await asyncio.to_thread(eliminar_conversacion_sync, body.canal, u["uid"], u["rol"])
    if not res.get("ok"):
        raise HTTPException(status_code=403, detail=res.get("error") or "No se pudo eliminar el chat.")
    return res


@router.get("/tema")
async def get_tema_chat(
    authorization: str | None = Header(default=None),
    session_cookie: str | None = Cookie(default=None, alias=SESSION_COOKIE_NAME),
) -> dict[str, Any]:
    u = _require_session_user(authorization, session_cookie)
    return await asyncio.to_thread(obtener_tema_usuario_sync, u["uid"])


@router.put("/tema")
async def put_tema_chat(
    body: TemaChatRequest,
    authorization: str | None = Header(default=None),
    session_cookie: str | None = Cookie(default=None, alias=SESSION_COOKIE_NAME),
) -> dict[str, Any]:
    u = _require_session_user(authorization, session_cookie)
    res = await asyncio.to_thread(guardar_tema_usuario_sync, u["uid"], body.tema_id)
    if not res.get("ok"):
        raise HTTPException(status_code=400, detail=res.get("error") or "Tema inválido.")
    return res
