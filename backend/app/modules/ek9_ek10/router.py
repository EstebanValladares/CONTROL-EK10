"""Router FastAPI para EK9 - EK10 (Drive/XLSX, Reporte de Insumos y Puffy Requisiciones)."""
import asyncio
from datetime import datetime
import io
from typing import Any
from urllib.parse import unquote

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from app.modules.ek9_ek10 import drive_service, service
from app.modules.ek9_ek10.puffy_service import PuffyService

router = APIRouter(prefix="/ek9-ek10", tags=["ek9-ek10"])


class OrdenUpdate(BaseModel):
    ESTADO: str | None = None
    CLAVE_PROVEEDOR: str | None = None
    REQUISICION_EK10: str | None = None
    COMPLEMENTO: str | None = None
    ORDEN_COMPRA_EK10: str | None = None
    VERIFICADO_ARYVE: str | None = None
    marcado_listo: bool | None = None
    notas_usuario: str | None = None


class DetalleUpdate(BaseModel):
    ESTATUS_FALTANTE: str | None = None
    DISPONIBLE_NIVELES: float | None = None
    ADITIVA: float | None = None
    EN_ARYVE: float | None = None
    FALTA_EN_ARYVE: float | None = None
    REQUISICION_EK10: str | None = None
    COMPLEMENTO: str | None = None
    ORDEN_COMPRA_EK10: str | None = None
    ESTADO: str | None = None
    marcado_listo: bool | None = None
    notas_usuario: str | None = None
    partida_seleccionada: str | None = None
    partida_seleccionada_nombre: str | None = None
    partida_seleccionada_por_req: float | None = None


class DriveCargarRequest(BaseModel):
    url: str


class DriveAutoSyncRequest(BaseModel):
    activo: bool


class PuffyPrepararItem(BaseModel):
    insumo: str
    cantidad: float
    partida: str | None = ""


class PuffyPrepararRequest(BaseModel):
    numero: int
    obra: str = "EY0"
    items: list[PuffyPrepararItem] = []
    texto_libre: str | None = None
    contratacion: str = "MARY EK9_1"
    solicitante: str = "Yeudiel Esteban Richard Pérez"


class PuffyConfirmarRequest(BaseModel):
    numero: int
    cc: str = "EY0"
    accion_id: Any
    folio_tentativo: str | None = ""


def _intentar_autosync_drive(orden: dict[str, Any]) -> dict[str, Any]:
    with service._lock:
        data = service.cargar_sesion()
        file_id = data.get("drive_file_id") or ""
        auto_sync = bool(data.get("drive_auto_sync", False))

    if not file_id or not auto_sync:
        return {"sincronizado": False}

    try:
        res = drive_service.sincronizar_orden_en_drive(file_id, orden)
        if not res.get("ok"):
            return {"sincronizado": False, "detail": res.get("detail", "")}
        ahora = datetime.now().strftime("%H:%M:%S")
        with service._lock:
            data = service.cargar_sesion()
            data["drive_ultimo_sync"] = ahora
            data["drive_ultimo_error"] = ""
            service.guardar_sesion(data)
        return {"sincronizado": True, "hora": ahora, **res}
    except Exception as exc:
        err = str(exc)
        with service._lock:
            data = service.cargar_sesion()
            data["drive_ultimo_error"] = err
            service.guardar_sesion(data)
        return {"sincronizado": False, "error": err}


@router.get("/estado")
async def obtener_estado() -> dict[str, Any]:
    def _load() -> dict[str, Any]:
        with service._lock:
            data = service.cargar_sesion()
            if data.get("cargado") and data.get("ordenes"):
                if service.aplicar_folios_y_estados(data["ordenes"], data.get("detalle")) > 0:
                    service.guardar_sesion(data)
        return {"ok": True, **data}

    return await asyncio.to_thread(_load)


@router.post("/cargar-xlsx")
async def cargar_xlsx(request: Request) -> dict[str, Any]:
    raw_name = request.headers.get("x-filename") or "archivo.xlsx"
    nombre = unquote(raw_name).strip() or "archivo.xlsx"
    if not nombre.lower().endswith((".xlsx", ".xlsm")):
        raise HTTPException(status_code=400, detail="Formato no soportado. Sube un archivo .xlsx o .xlsm.")
    contenido = await request.body()
    if not contenido:
        raise HTTPException(status_code=400, detail="El archivo está vacío.")
    return await asyncio.to_thread(service.procesar_bytes_xlsx, nombre, contenido)


@router.get("/drive/estado")
async def drive_estado() -> dict[str, Any]:
    def _load() -> dict[str, Any]:
        oauth = drive_service.obtener_estado_oauth()
        data = service.cargar_sesion()
        return {
            "ok": True,
            **oauth,
            "drive_file_id": data.get("drive_file_id", ""),
            "drive_url": data.get("drive_url", ""),
            "drive_auto_sync": bool(data.get("drive_auto_sync", False)),
            "drive_ultimo_sync": data.get("drive_ultimo_sync", ""),
            "drive_ultimo_error": data.get("drive_ultimo_error", ""),
        }

    return await asyncio.to_thread(_load)


@router.post("/drive/conectar")
async def drive_conectar() -> dict[str, Any]:
    try:
        res = await asyncio.to_thread(drive_service.conectar_oauth)
        return {"ok": True, **res}
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/drive/cargar")
async def drive_cargar(payload: DriveCargarRequest) -> dict[str, Any]:
    try:
        descarga = await asyncio.to_thread(drive_service.descargar_xlsx_desde_drive, payload.url)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    return await asyncio.to_thread(
        service.procesar_bytes_xlsx,
        descarga["nombre"],
        descarga["contenido"],
        descarga["file_id"],
        payload.url.strip(),
    )


@router.post("/drive/auto-sync")
async def drive_toggle_autosync(payload: DriveAutoSyncRequest) -> dict[str, Any]:
    def _save() -> None:
        with service._lock:
            data = service.cargar_sesion()
            data["drive_auto_sync"] = bool(payload.activo)
            service.guardar_sesion(data)

    await asyncio.to_thread(_save)
    return {"ok": True, "drive_auto_sync": bool(payload.activo)}


@router.post("/drive/sincronizar/{numero}")
async def drive_sincronizar_orden(numero: int) -> dict[str, Any]:
    def _sync() -> dict[str, Any]:
        with service._lock:
            data = service.cargar_sesion()
            file_id = data.get("drive_file_id") or ""
            target = next((o for o in data.get("ordenes", []) if int(o.get("NUMERO", -1)) == numero), None)
        if not file_id:
            raise HTTPException(status_code=400, detail="No hay archivo de Google Drive vinculado.")
        if not target:
            raise HTTPException(status_code=404, detail=f"Orden #{numero} no encontrada.")
        res = drive_service.sincronizar_orden_en_drive(file_id, target)
        if not res.get("ok"):
            raise HTTPException(status_code=400, detail=res.get("detail") or "No se pudo sincronizar con Drive.")
        ahora = datetime.now().strftime("%H:%M:%S")
        with service._lock:
            data = service.cargar_sesion()
            data["drive_ultimo_sync"] = ahora
            data["drive_ultimo_error"] = ""
            service.guardar_sesion(data)
        return {"ok": True, "hora": ahora, **res}

    return await asyncio.to_thread(_sync)


@router.post("/limpiar")
async def limpiar_sesion() -> dict[str, Any]:
    vacio = service.estado_vacio()
    await asyncio.to_thread(service.guardar_sesion, vacio)
    return {"ok": True, **vacio}


@router.put("/ordenes/{numero}")
async def actualizar_orden(numero: int, payload: OrdenUpdate) -> dict[str, Any]:
    def _update() -> tuple[dict[str, Any], dict[str, Any]]:
        with service._lock:
            data = service.cargar_sesion()
            target = next((o for o in data.get("ordenes", []) if int(o.get("NUMERO", -1)) == numero), None)
            if not target:
                raise HTTPException(status_code=404, detail=f"Orden #{numero} no encontrada.")

            cambios = payload.model_dump(exclude_unset=True)
            for k, v in cambios.items():
                target[k] = v
            service.recalcular_estado_orden(target)

            if "REQUISICION_EK10" in cambios or "ORDEN_COMPRA_EK10" in cambios:
                PuffyService.guardar_folio_fijo(
                    cc=target.get("CC") or "EY0",
                    numero=numero,
                    folio=target.get("REQUISICION_EK10") if "REQUISICION_EK10" in cambios else None,
                    oc=target.get("ORDEN_COMPRA_EK10") if "ORDEN_COMPRA_EK10" in cambios else None,
                )

            campos_sync = ("ESTADO", "REQUISICION_EK10", "COMPLEMENTO", "ORDEN_COMPRA_EK10", "VERIFICADO_ARYVE")
            if any(k in cambios for k in campos_sync):
                for d in data.get("detalle", []):
                    if int(d.get("NUMERO", -1)) == numero:
                        for k in campos_sync:
                            if target.get(k) is not None:
                                d[k] = target.get(k)
            service.guardar_sesion(data)

        drive_sync = _intentar_autosync_drive(target)
        return target, drive_sync

    target, drive_sync = await asyncio.to_thread(_update)
    return {"ok": True, "orden": target, "drive_sync": drive_sync}


@router.put("/detalle/{item_id}")
async def actualizar_detalle(item_id: int, payload: DetalleUpdate) -> dict[str, Any]:
    def _update() -> dict[str, Any]:
        with service._lock:
            data = service.cargar_sesion()
            target = next((d for d in data.get("detalle", []) if int(d.get("id", -1)) == item_id), None)
            if not target:
                raise HTTPException(status_code=404, detail=f"Partida #{item_id} no encontrada.")
            for k, v in payload.model_dump(exclude_unset=True).items():
                target[k] = v
            service.guardar_sesion(data)
            return target

    updated = await asyncio.to_thread(_update)
    return {"ok": True, "detalle": updated}


@router.get("/consultar-presupuesto")
async def consultar_presupuesto(
    obra: str = Query(..., description="Clave de la obra, ej. EY0"),
    insumo: str = Query(..., description="Clave del insumo, ej. 1170001"),
    cantidad: float = Query(0.0, description="Cantidad solicitada"),
    forzar: bool = Query(False, description="Ignorar caché e ir directo a Reporte de Insumos"),
) -> dict[str, Any]:
    return await service.consultar_presupuesto_insumo(obra=obra, insumo=insumo, cantidad=cantidad, forzar=forzar)


@router.post("/puffy/preparar-requisicion")
async def puffy_preparar_requisicion(payload: PuffyPrepararRequest) -> dict[str, Any]:
    try:
        items = [it.model_dump() for it in payload.items]
        res = await PuffyService.preparar_requisicion(
            obra=payload.obra,
            items=items,
            contratacion=payload.contratacion,
            solicitante=payload.solicitante,
            texto_libre=payload.texto_libre,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    verificado_txt = (res.get("verificado_aryve_sugerido") or "").strip()
    if verificado_txt:
        def _save_verif() -> tuple[dict[str, Any] | None, dict[str, Any]]:
            orden_actualizada = None
            with service._lock:
                data = service.cargar_sesion()
                target = next(
                    (o for o in data.get("ordenes", []) if int(o.get("NUMERO", -1)) == payload.numero),
                    None,
                )
                if target:
                    target["VERIFICADO_ARYVE"] = verificado_txt
                    for d in data.get("detalle", []):
                        if int(d.get("NUMERO", -1)) == payload.numero:
                            d["VERIFICADO_ARYVE"] = verificado_txt
                    service.guardar_sesion(data)
                    orden_actualizada = target
            drive_sync = _intentar_autosync_drive(orden_actualizada) if orden_actualizada else {"sincronizado": False}
            return orden_actualizada, drive_sync

        orden_actualizada, drive_sync = await asyncio.to_thread(_save_verif)
        if orden_actualizada:
            res["verificado_aryve"] = verificado_txt
            res["orden"] = orden_actualizada
            res["drive_sync"] = drive_sync

    return res


@router.post("/puffy/confirmar-requisicion")
async def puffy_confirmar_requisicion(payload: PuffyConfirmarRequest) -> dict[str, Any]:
    try:
        res = await PuffyService.confirmar_requisicion(accion_id=payload.accion_id, obra=payload.cc)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    folio_final = (res.get("folio") or payload.folio_tentativo or "").strip().upper()

    def _save_folio() -> tuple[dict[str, Any] | None, dict[str, Any]]:
        orden_actualizada = None
        if folio_final:
            with service._lock:
                data = service.cargar_sesion()
                target = next(
                    (o for o in data.get("ordenes", []) if int(o.get("NUMERO", -1)) == payload.numero),
                    None,
                )
                if target:
                    req_actual = str(target.get("REQUISICION_EK10") or "").strip().upper()
                    if req_actual and req_actual != folio_final:
                        comp_actual = str(target.get("COMPLEMENTO") or "").strip().upper()
                        if not comp_actual:
                            target["COMPLEMENTO"] = folio_final
                        elif folio_final not in [c.strip() for c in comp_actual.split(",")]:
                            target["COMPLEMENTO"] = f"{comp_actual}, {folio_final}"
                    else:
                        target["REQUISICION_EK10"] = folio_final
                        target["requi_fija_puffy"] = True
                        PuffyService.guardar_folio_fijo(payload.cc, payload.numero, folio=folio_final, requi_fija=True)

                    # Detectar insumos de esta orden que NO se marcaron en la requisición
                    items_orden = [
                        d for d in data.get("detalle", []) if int(d.get("NUMERO", -1)) == payload.numero
                    ]
                    faltantes: list[str] = []
                    for d in items_orden:
                        if d.get("marcado_listo"):
                            continue
                        cant_val = float(d.get("FALTA_EN_ARYVE") or 0.0) or float(d.get("CANTIDAD") or 0.0)
                        if cant_val <= 0:
                            continue
                        cod = service._a_texto(d.get("INSUMO"))
                        if not cod:
                            continue
                        cant_str = str(int(cant_val)) if cant_val.is_integer() else f"{cant_val:.2f}".rstrip("0").rstrip(".")
                        faltantes.append(f"{cod} falta {cant_str}")

                    if faltantes:
                        target["VERIFICADO_ARYVE"] = "; ".join(faltantes)
                        if not target.get("ORDEN_COMPRA_EK10"):
                            target["ESTADO"] = "REQUISICION INCOMPLETA"
                    else:
                        if str(target.get("VERIFICADO_ARYVE") or "").startswith(("SIN REQUISICION", "1", "2", "3", "4", "5", "6", "7", "8", "9")):
                            target["VERIFICADO_ARYVE"] = ""
                        service.recalcular_estado_orden(target)

                    for d in items_orden:
                        for k in ("ESTADO", "REQUISICION_EK10", "COMPLEMENTO", "VERIFICADO_ARYVE"):
                            if target.get(k) is not None:
                                d[k] = target.get(k)
                    service.guardar_sesion(data)
                    orden_actualizada = target
                else:
                    PuffyService.guardar_folio_fijo(payload.cc, payload.numero, folio=folio_final, requi_fija=True)
        drive_sync = _intentar_autosync_drive(orden_actualizada) if orden_actualizada else {"sincronizado": False}
        return orden_actualizada, drive_sync

    orden_actualizada, drive_sync = await asyncio.to_thread(_save_folio)
    return {
        "ok": True,
        "folio": folio_final,
        "respuesta": res.get("respuesta", ""),
        "orden": orden_actualizada,
        "drive_sync": drive_sync,
    }


@router.get("/exportar-xlsx")
async def exportar_xlsx() -> StreamingResponse:
    raw_bytes, out_name = await asyncio.to_thread(service.generar_xlsx_bytes)
    return StreamingResponse(
        io.BytesIO(raw_bytes),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{out_name}"'},
    )
