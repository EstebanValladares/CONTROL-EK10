"""Router FastAPI para el módulo de Proveedores (Mapeo OC EK10 -> EK9)."""
from __future__ import annotations

from fastapi import APIRouter, Cookie, Header, HTTPException, Query
from pydantic import BaseModel

from app.modules.login.service import (
    SESSION_COOKIE_NAME,
    extract_uid_from_request,
    get_user_aryve_credentials,
)
from app.modules.proveedores.service import (
    buscar_proveedores_ek9,
    consultar_oc_ek10,
    guardar_mapeo_oc_ek9,
    listar_mapeos_oc_ek9,
    mapear_en_aryve,
)

router = APIRouter(prefix="/proveedores", tags=["proveedores"])


class MapeoOcEk9Payload(BaseModel):
    obra_clave: str = ""
    folio_oc: str
    compania_clave: str = ""
    compania_nombre: str = ""
    ek10_prov_id: int | None = None
    ek10_prov_clave: str = ""
    ek10_prov_nombre: str = ""
    ek10_prov_rfc: str = ""
    ek9_empresa: str = "01"
    ek9_numpro: str
    ek9_nombre: str = ""
    ek9_rfc: str = ""


async def _creds_for_request(
    authorization: str | None,
    session_cookie: str | None,
) -> tuple[str, str]:
    uid = extract_uid_from_request(authorization, session_cookie)
    return await get_user_aryve_credentials(uid)


@router.get("/oc-ek10")
async def get_oc_ek10(
    obra: str = Query(default=""),
    oc: str = Query(default=""),
    id_centro_costo: int | None = Query(default=None),
    authorization: str | None = Header(default=None),
    session_cookie: str | None = Cookie(default=None, alias=SESSION_COOKIE_NAME),
):
    aryve_user, aryve_pass = await _creds_for_request(authorization, session_cookie)
    try:
        return await consultar_oc_ek10(
            aryve_user=aryve_user,
            aryve_pass=aryve_pass,
            obra=obra,
            oc=oc,
            id_centro_costo=id_centro_costo,
        )
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/ek9")
async def get_proveedores_ek9(
    empresa: str = Query(default="01"),
    q: str = Query(default=""),
    limit: int = Query(default=50, ge=1, le=100),
    authorization: str | None = Header(default=None),
    session_cookie: str | None = Cookie(default=None, alias=SESSION_COOKIE_NAME),
):
    extract_uid_from_request(authorization, session_cookie)
    try:
        return await buscar_proveedores_ek9(empresa=empresa, query=q, limit=limit)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/mapear")
async def post_mapear_oc_ek9(
    payload: MapeoOcEk9Payload,
    authorization: str | None = Header(default=None),
    session_cookie: str | None = Cookie(default=None, alias=SESSION_COOKIE_NAME),
):
    uid = extract_uid_from_request(authorization, session_cookie)
    aryve_user, aryve_pass = await _creds_for_request(authorization, session_cookie)
    try:
        aryve_res = await mapear_en_aryve(
            aryve_user=aryve_user,
            aryve_pass=aryve_pass,
            prov_clave=payload.ek10_prov_clave,
            ek9_numpro=payload.ek9_numpro,
            ek9_nombre=payload.ek9_nombre,
            prov_id=payload.ek10_prov_id,
        )
        local_res = await guardar_mapeo_oc_ek9(payload.model_dump(), uid)
        return {
            **local_res,
            "id_enk": aryve_res["id_enk"],
            "clave_ek10": aryve_res["clave_ek10"],
            "mensaje": f"Guardado en EK10: {aryve_res['clave_ek10']} → ID ENK {aryve_res['id_enk']}",
        }
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/mapeos")
async def get_mapeos_oc_ek9(
    limit: int = Query(default=20, ge=1, le=100),
    authorization: str | None = Header(default=None),
    session_cookie: str | None = Cookie(default=None, alias=SESSION_COOKIE_NAME),
):
    extract_uid_from_request(authorization, session_cookie)
    return {"items": await listar_mapeos_oc_ek9(limit=limit)}
