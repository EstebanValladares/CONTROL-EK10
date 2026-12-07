from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Cookie, Header, HTTPException, Query
from pydantic import BaseModel, Field

from app.modules.login.service import (
    SESSION_COOKIE_NAME,
    extract_uid_from_request,
    get_user_aryve_credentials,
)
from app.modules.orden_compra.service import (
    buscar_centros_costo,
    buscar_proveedores,
    buscar_requisiciones_pendientes,
    buscar_solicitantes,
    crear_orden_compra_desde_requisiciones,
    obtener_catalogos_iniciales,
    obtener_dependencias_cc,
)

router = APIRouter(prefix="/orden-compra", tags=["orden-compra"])


async def _creds_for_request(
    authorization: str | None,
    session_cookie: str | None,
) -> tuple[str, str]:
    uid = extract_uid_from_request(authorization, session_cookie)
    return await get_user_aryve_credentials(uid)


class BuscarRequisicionesPayload(BaseModel):
    id_centro_costo: int
    comercializadora: bool = False
    id_contratacion: int | None = None
    folio_requisicion: str = ""
    fecha_inicio: str | None = None
    fecha_fin: str | None = None


class CrearOrdenCompraPayload(BaseModel):
    centro_costo: dict[str, Any]
    compania: dict[str, Any]
    proveedor: dict[str, Any]
    tipo_proceso: dict[str, Any]
    solicitante: dict[str, Any]
    comercializadora: bool = True
    contratacion: dict[str, Any] | None = None
    lab: dict[str, Any] | None = None
    prioridad: dict[str, Any] | None = None
    moneda_base: dict[str, Any] | None = None
    tipo_cambio: float = 1.0
    fecha: str | None = None
    comentarios: str = ""
    detalles_seleccionados: list[dict[str, Any]] = Field(default_factory=list)


@router.get("/catalogos")
async def get_catalogos(
    authorization: str | None = Header(default=None),
    session_cookie: str | None = Cookie(default=None, alias=SESSION_COOKIE_NAME),
):
    aryve_user, aryve_pass = await _creds_for_request(authorization, session_cookie)
    try:
        return await obtener_catalogos_iniciales(aryve_user, aryve_pass)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/centros-costo")
async def get_centros_costo(
    search: str = Query(default=""),
    authorization: str | None = Header(default=None),
    session_cookie: str | None = Cookie(default=None, alias=SESSION_COOKIE_NAME),
):
    aryve_user, aryve_pass = await _creds_for_request(authorization, session_cookie)
    try:
        return {"items": await buscar_centros_costo(aryve_user, aryve_pass, search)}
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/centro-costo/{id_cc}/dependencias")
async def get_dependencias_cc(
    id_cc: int,
    authorization: str | None = Header(default=None),
    session_cookie: str | None = Cookie(default=None, alias=SESSION_COOKIE_NAME),
):
    aryve_user, aryve_pass = await _creds_for_request(authorization, session_cookie)
    try:
        return await obtener_dependencias_cc(aryve_user, aryve_pass, id_cc)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/proveedores")
async def get_proveedores(
    search: str = Query(default=""),
    authorization: str | None = Header(default=None),
    session_cookie: str | None = Cookie(default=None, alias=SESSION_COOKIE_NAME),
):
    aryve_user, aryve_pass = await _creds_for_request(authorization, session_cookie)
    try:
        return {"items": await buscar_proveedores(aryve_user, aryve_pass, search)}
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/solicitantes")
async def get_solicitantes(
    search: str = Query(default=""),
    authorization: str | None = Header(default=None),
    session_cookie: str | None = Cookie(default=None, alias=SESSION_COOKIE_NAME),
):
    aryve_user, aryve_pass = await _creds_for_request(authorization, session_cookie)
    try:
        return {"items": await buscar_solicitantes(aryve_user, aryve_pass, search)}
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/requisiciones/buscar")
async def post_buscar_requisiciones(
    payload: BuscarRequisicionesPayload,
    authorization: str | None = Header(default=None),
    session_cookie: str | None = Cookie(default=None, alias=SESSION_COOKIE_NAME),
):
    aryve_user, aryve_pass = await _creds_for_request(authorization, session_cookie)
    try:
        items = await buscar_requisiciones_pendientes(
            aryve_user,
            aryve_pass,
            id_centro_costo=payload.id_centro_costo,
            comercializadora=payload.comercializadora,
            id_contratacion=payload.id_contratacion,
            folio_requisicion=payload.folio_requisicion,
            fecha_inicio=payload.fecha_inicio,
            fecha_fin=payload.fecha_fin,
        )
        return {"items": items}
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/crear")
async def post_crear_oc(
    payload: CrearOrdenCompraPayload,
    authorization: str | None = Header(default=None),
    session_cookie: str | None = Cookie(default=None, alias=SESSION_COOKIE_NAME),
):
    aryve_user, aryve_pass = await _creds_for_request(authorization, session_cookie)
    try:
        return await crear_orden_compra_desde_requisiciones(
            aryve_user,
            aryve_pass,
            centro_costo=payload.centro_costo,
            compania=payload.compania,
            proveedor=payload.proveedor,
            tipo_proceso=payload.tipo_proceso,
            solicitante=payload.solicitante,
            comercializadora=payload.comercializadora,
            contratacion=payload.contratacion,
            lab=payload.lab,
            prioridad=payload.prioridad,
            moneda_base=payload.moneda_base,
            tipo_cambio=payload.tipo_cambio,
            fecha=payload.fecha,
            comentarios=payload.comentarios,
            detalles_seleccionados=payload.detalles_seleccionados,
        )
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
