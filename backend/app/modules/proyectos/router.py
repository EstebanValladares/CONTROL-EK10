"""Router del módulo Proyectos: Reporte de Insumos y trazabilidad de movimientos."""
from typing import Any
import httpx
from fastapi import APIRouter, HTTPException, Query, status

router = APIRouter(prefix="/proyectos", tags=["proyectos"])

REPORTE_INSUMO_URL = "https://apps.grupovelas.com/API/suministro_nivel/reporte_insumo.php"
MOVIMIENTOS_INSUMO_URL = "https://apps.grupovelas.com/API/suministro_nivel/movimientos_insumo.php"


async def _proxy_get_json(url: str, params: dict[str, Any], timeout_s: float = 45.0) -> Any:
    try:
        async with httpx.AsyncClient(timeout=timeout_s, verify=True) as client:
            resp = await client.get(url, params=params, headers={"Accept": "application/json"})
    except httpx.TimeoutException as exc:
        raise HTTPException(
            status_code=status.HTTP_504_GATEWAY_TIMEOUT,
            detail=f"La API de suministros no respondió en {int(timeout_s)}s.",
        ) from exc
    except httpx.HTTPError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"No se pudo conectar con la API de suministros: {exc}",
        ) from exc

    try:
        data = resp.json()
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Respuesta no JSON desde API de suministros (HTTP {resp.status_code}).",
        ) from exc

    if resp.status_code >= 400 or (isinstance(data, dict) and data.get("ok") is False):
        msg = (
            data.get("error") or data.get("detail") or f"Error en API de suministros (HTTP {resp.status_code})"
            if isinstance(data, dict)
            else f"Error en API de suministros (HTTP {resp.status_code})"
        )
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(msg))

    return data


@router.get("/reporte-insumos")
async def get_reporte_insumos(
    obra: str = Query(..., min_length=1, max_length=40),
    insumo: str = Query(default="", max_length=60),
    nombre: str = Query(default="", max_length=120),
) -> Any:
    """Consulta el reporte de insumos por obra, clave y/o nombre."""
    params: dict[str, Any] = {"obra": obra.strip().upper()}
    if insumo.strip():
        params["insumo"] = insumo.strip()
    if nombre.strip():
        params["nombre"] = nombre.strip()
    return await _proxy_get_json(REPORTE_INSUMO_URL, params, timeout_s=45.0)


@router.get("/movimientos-insumo")
async def get_movimientos_insumo(
    obra: str = Query(..., min_length=1, max_length=40),
    insumo: str = Query(..., min_length=1, max_length=60),
    partida: str = Query(default="", max_length=60),
    sin_partida: str = Query(default="", max_length=8),
    superiores: str = Query(default="", max_length=200),
    tipo: str = Query(default="", max_length=40),
) -> Any:
    """Consulta requisiciones, órdenes de compra y movimientos de almacén para un insumo."""
    params: dict[str, Any] = {
        "obra": obra.strip().upper(),
        "insumo": insumo.strip(),
    }
    if tipo.strip():
        params["tipo"] = tipo.strip()
    if partida.strip():
        params["partida"] = partida.strip()
    elif sin_partida.strip():
        params["sin_partida"] = sin_partida.strip()
    if superiores.strip():
        params["superiores"] = superiores.strip()
    return await _proxy_get_json(MOVIMIENTOS_INSUMO_URL, params, timeout_s=30.0)
