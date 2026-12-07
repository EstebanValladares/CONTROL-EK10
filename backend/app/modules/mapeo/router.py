"""Router FastAPI para Mapeo de Lotes & Homologación EK09 vs EK10."""
import asyncio
from typing import Any
from fastapi import APIRouter, Cookie, Header, HTTPException, Query

from app.modules.login.service import (
    SESSION_COOKIE_NAME,
    extract_uid_from_request,
    get_user_aryve_credentials,
)
from app.modules.mapeo.service import (
    consultar_lotes_sync,
    obtener_resumen_sync,
    sincronizar_ambas_fuentes,
)

router = APIRouter(prefix="/mapeo", tags=["mapeo"])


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
async def get_resumen_mapeo() -> dict[str, Any]:
    return await asyncio.to_thread(obtener_resumen_sync)


@router.get("/lotes")
async def get_lotes_mapeo(
    cc: str = Query(default=""),
    manzana: str = Query(default=""),
    lote: str = Query(default=""),
    no_int: str = Query(default=""),
    id_lote_ek: str = Query(default=""),
    busqueda: str = Query(default=""),
    limite: int = Query(default=50, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
) -> dict[str, Any]:
    return await asyncio.to_thread(
        consultar_lotes_sync,
        cc=cc,
        manzana=manzana,
        lote=lote,
        no_int=no_int,
        id_lote_ek=id_lote_ek,
        busqueda=busqueda,
        limite=limite,
        offset=offset,
    )


@router.post("/sincronizar")
async def post_sincronizar_mapeo(
    authorization: str | None = Header(default=None),
    session_cookie: str | None = Cookie(default=None, alias=SESSION_COOKIE_NAME),
) -> dict[str, Any]:
    u, p = await _optional_creds(authorization, session_cookie)
    res = await sincronizar_ambas_fuentes(aryve_user=u, aryve_pass=p, solo_si_cambia=False)
    if not res.get("ok"):
        raise HTTPException(status_code=500, detail=res.get("mensaje") or "Error sincronizando mapeo.")
    return res
