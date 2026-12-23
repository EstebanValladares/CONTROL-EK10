from __future__ import annotations

import asyncio
import copy
import re
from datetime import datetime, timezone
from typing import Any

from app.modules.usuarios.automation.aryve_http import AryveHttpSession, _BASE_URL, _enc

_POSICION_CACHE: dict[str, int] = {}

_PRIORIDADES_DEFAULT = [
    {"ID": 2857, "Clave": "A", "Nombre": "Alta"},
    {"ID": 2858, "Clave": "M", "Nombre": "Media"},
    {"ID": 2859, "Clave": "B", "Nombre": "Baja"},
]


async def _get_posicion_id(api: AryveHttpSession) -> int:
    key = api._user or "default"
    if key in _POSICION_CACHE:
        return _POSICION_CACHE[key]
    assert api.client is not None
    res = await api.client.get(f"{_BASE_URL}/Kontrol/GetConfiguracionScript", headers=api._headers)
    if api._requiere_relogin(res):
        await api._login_fresco()
        res = await api.client.get(f"{_BASE_URL}/Kontrol/GetConfiguracionScript", headers=api._headers)
    res.raise_for_status()
    m = re.search(r'"PosicionID"\s*:\s*(\d+)', res.text)
    pos_id = int(m.group(1)) if m else 0
    _POSICION_CACHE[key] = pos_id
    return pos_id


_HEAVY_KEYS = {
    "SuministrosList",
    "SuministrosJ",
    "ImpuestosRetenidosList",
    "ImpuestosTrasladadosList",
    "RetencionesAmortizacionesList",
    "CofiguracionList",
    "ObrasList",
    "ClasificadoresList",
    "TiposWBSList",
    "ConfigPptalList",
    "ContratistasList",
    "Roles",
    "Niveles",
    "NivelesJ",
    "Companias",
    "CompaniasJ",
    "Clasificadores",
    "Delegados",
    "Grupos",
    "Dispositivos",
    "Codigos",
    "Foto",
    "Imagen",
    "_desincronizado",
    "_parent",
}


def _compactar_json(obj: Any) -> Any:
    """Elimina nulls y listas pesadas para no exceder MaxJsonLength en ASP.NET."""
    if isinstance(obj, list):
        return [_compactar_json(x) for x in obj]
    if isinstance(obj, dict):
        out: dict[str, Any] = {}
        for k, v in obj.items():
            if v is None or k in _HEAVY_KEYS:
                continue
            out[k] = _compactar_json(v)
        return out
    return obj


def _compactar_entidad_simple(ent: Any, extra_keys: tuple[str, ...] = ()) -> dict[str, Any] | None:
    if not isinstance(ent, dict) or not ent.get("ID"):
        return None
    keep = ("ID", "Clave", "Nombre", "NombreCompleto", "RFC", "Rfc", "CondicionesPago", *extra_keys)
    return {k: ent[k] for k in keep if ent.get(k) is not None}


def _limpiar_cc(cc: Any) -> Any:
    if isinstance(cc, dict):
        for k in ("ObrasList", "ClasificadoresList", "TiposWBSList", "ConfigPptalList"):
            if k in cc:
                cc[k] = None
    return cc


def _limpiar_detalle(det: dict[str, Any]) -> dict[str, Any]:
    for k in (
        "SuministrosList",
        "ImpuestosRetenidosList",
        "ImpuestosTrasladadosList",
        "RetencionesAmortizacionesList",
        "CofiguracionList",
        "_desincronizado",
    ):
        if k in det:
            det[k] = None
    if isinstance(det.get("CentroCosto"), dict):
        _limpiar_cc(det["CentroCosto"])
    return det


def _normalizar_fecha_iso(valor: str | None) -> str:
    if valor:
        v = str(valor).strip()
        if "T" in v:
            return v.split("T")[0] + "T00:00:00"
        if re.match(r"^\d{4}-\d{2}-\d{2}$", v):
            return f"{v}T00:00:00"
    hoy = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    return f"{hoy}T00:00:00"


async def obtener_catalogos_iniciales(aryve_user: str, aryve_pass: str) -> dict[str, Any]:
    async with AryveHttpSession(aryve_user=aryve_user, aryve_pass=aryve_pass) as api:
        tdocs_task = api.get_json(
            f"base/soc/SOCTiposDocumentos/Get/GetAll/{_enc({'activos': 1})}",
            use_cache=True,
        )
        labs_task = api.get_json(
            f"base/soc/LAB/Get/GetAll/{_enc({'activos': 1})}",
            use_cache=True,
        )
        dom_task = api.post_json("base/soc/Dominios/GetBP/GetAll/", {"parametros": {"Principal": True}})
        fecha_task = api.post_json("base/soc/CentroDeCostos/GetBP/GetFechaServidor", {"parametros": {}})

        tdocs, labs, dom, fecha = await asyncio.gather(
            tdocs_task, labs_task, dom_task, fecha_task, return_exceptions=True
        )

        tipos_documento = tdocs if isinstance(tdocs, list) else []
        lab_list = labs if isinstance(labs, list) else []
        dominio = dom[0] if isinstance(dom, list) and dom else {}
        moneda_base = (dominio.get("MonedaBase") if isinstance(dominio, dict) else None) or {
            "ID": 1,
            "Clave": "MXN",
            "Nombre": "1 MXP",
            "MoneySymbol": "$",
        }
        fecha_servidor = (
            fecha.get("Fecha")
            if isinstance(fecha, dict) and fecha.get("Fecha")
            else datetime.now(timezone.utc).isoformat()
        )

        return {
            "tipos_documento": [
                {"ID": d.get("ID"), "Clave": d.get("Clave"), "Nombre": d.get("Nombre")}
                for d in tipos_documento
                if isinstance(d, dict)
            ],
            "labs": [
                {"ID": l.get("ID"), "Clave": l.get("Clave"), "Nombre": l.get("Nombre")}
                for l in lab_list
                if isinstance(l, dict)
            ],
            "prioridades": _PRIORIDADES_DEFAULT,
            "moneda_base": moneda_base,
            "fecha_servidor": fecha_servidor,
        }


async def buscar_centros_costo(aryve_user: str, aryve_pass: str, search: str = "") -> list[dict[str, Any]]:
    async with AryveHttpSession(aryve_user=aryve_user, aryve_pass=aryve_pass) as api:
        pos_id = await _get_posicion_id(api)
        res = await api.post_json(
            "base/soc/CentroDeCostos/GetBP/BuscarCentrosCosto/",
            {
                "parametros": {
                    "search": search.strip(),
                    "activos": 1,
                    "IdPosicion": pos_id,
                    "operacionEspecifica": "CCXPOSICION",
                }
            },
        )
        items = res if isinstance(res, list) else []
        return [
            {
                "ID": c.get("ID"),
                "Clave": c.get("Clave"),
                "Nombre": c.get("Nombre"),
                "NombreCorto": c.get("NombreCorto"),
                "IdProyecto": c.get("IdProyecto"),
                "NivelPresupuesto": c.get("NivelPresupuesto"),
                "TipoPresupuesto": c.get("TipoPresupuesto"),
                "IdPlantillaAutorizacion": c.get("IdPlantillaAutorizacion"),
            }
            for c in items
            if isinstance(c, dict)
        ]


async def obtener_dependencias_cc(aryve_user: str, aryve_pass: str, id_centro_costo: int) -> dict[str, Any]:
    async with AryveHttpSession(aryve_user=aryve_user, aryve_pass=aryve_pass) as api:
        comps_task = api.get_json(
            f"base/soc/CentrosCostoCompanias/Get/GetAll/{_enc({'idCentroCosto': id_centro_costo, 'activos': 1})}"
        )
        cfg_task = api.get_json(
            f"base/soc/ConfigPptal/Get/GetAll/{_enc({'activos': 1, 'IdCentroCosto': id_centro_costo, 'TipoProceso': 'soc$PCompra'})}"
        )
        comps_raw, cfg_raw = await asyncio.gather(comps_task, cfg_task, return_exceptions=True)

        companias: list[dict[str, Any]] = []
        if isinstance(comps_raw, list):
            for c in comps_raw:
                if not isinstance(c, dict):
                    continue
                comp = c.get("Compania") if isinstance(c.get("Compania"), dict) else c
                if comp.get("ID"):
                    companias.append(
                        {
                            "ID": comp.get("ID"),
                            "Clave": comp.get("Clave"),
                            "Nombre": comp.get("Nombre"),
                            "Rfc": comp.get("Rfc"),
                            "_raw": comp,
                        }
                    )

        contrataciones: list[dict[str, Any]] = []
        seen_cont_ids: set[int] = set()
        if isinstance(cfg_raw, list):
            for cfg in cfg_raw:
                if not isinstance(cfg, dict):
                    continue
                obra = cfg.get("Obra")
                wbs = cfg.get("TipoWBS")
                if not isinstance(obra, dict) or not isinstance(wbs, dict):
                    continue
                if not obra.get("ID") or not wbs.get("ID"):
                    continue
                try:
                    conts = await api.post_json(
                        "base/scco/Contratacion/GetBP/GetAll",
                        {
                            "parametros": {
                                "activos": 1,
                                "IdObra": obra["ID"],
                                "IdTipoWBS": wbs["ID"],
                                "OperacionEspecifica": "GET_CONTRATACIONESCOMERCIALIZADORA",
                                "contratoClave": "CT",
                            }
                        },
                    )
                    if isinstance(conts, list):
                        for ct in conts:
                            if isinstance(ct, dict) and ct.get("ID") and ct["ID"] not in seen_cont_ids:
                                seen_cont_ids.add(ct["ID"])
                                contrataciones.append(
                                    {
                                        "ID": ct.get("ID"),
                                        "Clave": ct.get("Clave"),
                                        "Nombre": ct.get("Nombre"),
                                        "Descripcion": ct.get("Descripcion"),
                                        "ContratistaClave": ct.get("ContratistaClave"),
                                        "ContratistaNombre": ct.get("ContratistaNombre"),
                                        "SubContratistaClave": ct.get("SubContratistaClave"),
                                        "SubContratistaNombre": ct.get("SubContratistaNombre"),
                                        "_raw": ct,
                                    }
                                )
                except Exception:
                    continue

        return {"companias": companias, "contrataciones": contrataciones}


async def buscar_proveedores(aryve_user: str, aryve_pass: str, search: str = "") -> list[dict[str, Any]]:
    async with AryveHttpSession(aryve_user=aryve_user, aryve_pass=aryve_pass) as api:
        res = await api.post_json(
            "base/kontrol/Proveedores/search",
            {"search": search.strip(), "limit": 30},
        )
        items = res if isinstance(res, list) else []
        return [
            {
                "ID": p.get("ID"),
                "Clave": p.get("Clave"),
                "Nombre": p.get("NombreCompleto") or p.get("Nombre") or p.get("NombreCorto"),
                "RFC": p.get("RFC") or p.get("Rfc"),
                "CargaAutomatica": bool(p.get("CargaAutomatica")),
                "_raw": p,
            }
            for p in items
            if isinstance(p, dict) and not p.get("CargaAutomatica")
        ]


async def buscar_solicitantes(aryve_user: str, aryve_pass: str, search: str = "") -> list[dict[str, Any]]:
    async with AryveHttpSession(aryve_user=aryve_user, aryve_pass=aryve_pass) as api:
        res = await api.post_json(
            "base/kontrol/usuarios/GetBP/SearchEspecifico",
            {"parametros": {"search": search.strip(), "operacion": 1}},
        )
        items = res if isinstance(res, list) else []
        return [
            {
                "ID": u.get("ID"),
                "Clave": u.get("Clave"),
                "Nombre": u.get("NombreCompleto") or u.get("Nombre"),
                "Email": u.get("Email"),
                "_raw": u,
            }
            for u in items[:40]
            if isinstance(u, dict)
        ]


def _folio_coincide(folio_item: str, filtro: str) -> bool:
    if not filtro:
        return True
    f_clean = filtro.strip().upper().lstrip("#")
    i_clean = (folio_item or "").strip().upper()
    if not f_clean:
        return True
    if f_clean in i_clean:
        return True
    # Comparación numérica por sufijo (ej. "84" vs "481-00000084")
    if f_clean.isdigit():
        num_str = str(int(f_clean))
        digits_in_item = re.findall(r"\d+", i_clean)
        if digits_in_item and str(int(digits_in_item[-1])) == num_str:
            return True
    return False


async def buscar_requisiciones_pendientes(
    aryve_user: str,
    aryve_pass: str,
    *,
    id_centro_costo: int,
    comercializadora: bool = False,
    id_contratacion: int | None = None,
    folio_requisicion: str = "",
    fecha_inicio: str | None = None,
    fecha_fin: str | None = None,
) -> list[dict[str, Any]]:
    async with AryveHttpSession(aryve_user=aryve_user, aryve_pass=aryve_pass) as api:
        pos_id = await _get_posicion_id(api)
        params: dict[str, Any] = {
            "ClaveEstatusAutorizacion": "AUT",
            "IsPendiente": True,
            "OrderCase": "Fecha",
            "IdCentroCostoGeneral": id_centro_costo,
            "OperacionEspecifica": "OCS_MEDIANTE_REQS",
            "IdPosicion": pos_id,
            "ClaveOpcion": "COM",
            "IdCentroCostoPermiso": id_centro_costo,
            "isComercializadora": bool(comercializadora),
        }
        if comercializadora and id_contratacion:
            params["IdContratacion"] = id_contratacion
        if fecha_inicio:
            params["FechaInicio"] = fecha_inicio
        if fecha_fin:
            params["FechaFin"] = fecha_fin

        res = await api.post_json("base/soc/RequisicionesDetalle/GetBP/GetAll/", {"parametros": params})
        items = res if isinstance(res, list) else []

        salida: list[dict[str, Any]] = []
        for d in items:
            if not isinstance(d, dict):
                continue
            req = d.get("Requisicion") if isinstance(d.get("Requisicion"), dict) else {}
            folio = str(req.get("Folio") or d.get("FolioRequisicion") or d.get("Folio") or "").strip()
            if not _folio_coincide(folio, folio_requisicion):
                continue
            ins = d.get("Insumo") if isinstance(d.get("Insumo"), dict) else {}
            um = ins.get("UnidadMedida") if isinstance(ins.get("UnidadMedida"), dict) else {}
            cant_pend = float(d.get("CantidadPendiente") or 0)
            if cant_pend <= 0:
                continue
            salida.append(
                {
                    "id": d.get("ID"),
                    "id_requisicion": d.get("IdRequisicion") or req.get("ID"),
                    "folio_requisicion": folio,
                    "insumo_clave": str(ins.get("Clave") or "").strip(),
                    "insumo_nombre": str(ins.get("Nombre") or d.get("Nombre") or "").strip(),
                    "unidad": str(um.get("Clave") or d.get("ClaveUnidadMedidaENK") or "").strip(),
                    "cantidad": float(d.get("Cantidad") or 0),
                    "cantidad_pendiente": cant_pend,
                    "cantidad_a_comprar": cant_pend,
                    "precio": float(d.get("Precio") or 0),
                    "fecha_requerida": d.get("FechaRequerida"),
                    "solicitante": (req.get("Solicitante") or {}).get("NombreCompleto")
                    if isinstance(req.get("Solicitante"), dict)
                    else None,
                    "_raw": d,
                }
            )
        return salida


def _extraer_folio_oc(resp: Any) -> str | None:
    if not isinstance(resp, dict):
        return None
    for path in (
        ("Folio",),
        ("Item", "Folio"),
        ("OrdenCompra", "Folio"),
        ("Data", "Folio"),
    ):
        cur: Any = resp
        for key in path:
            if isinstance(cur, dict) and key in cur:
                cur = cur[key]
            else:
                cur = None
                break
        if cur:
            return str(cur)
    msg = str(resp.get("Mensaje") or resp.get("Message") or "")
    m = re.search(r"\b\d{2,5}-\d{4,10}\b", msg)
    return m.group(0) if m else None


async def crear_orden_compra_desde_requisiciones(
    aryve_user: str,
    aryve_pass: str,
    *,
    centro_costo: dict[str, Any],
    compania: dict[str, Any],
    proveedor: dict[str, Any],
    tipo_proceso: dict[str, Any],
    solicitante: dict[str, Any],
    comercializadora: bool = True,
    contratacion: dict[str, Any] | None = None,
    lab: dict[str, Any] | None = None,
    prioridad: dict[str, Any] | None = None,
    moneda_base: dict[str, Any] | None = None,
    tipo_cambio: float = 1.0,
    fecha: str | None = None,
    comentarios: str = "",
    detalles_seleccionados: list[dict[str, Any]],
) -> dict[str, Any]:
    if not detalles_seleccionados:
        raise RuntimeError("Debes seleccionar al menos un insumo de requisición.")
    if comercializadora and not (contratacion and contratacion.get("ID")):
        raise RuntimeError("Cuando Comercializadora está activo debes seleccionar una Contratación.")

    async with AryveHttpSession(aryve_user=aryve_user, aryve_pass=aryve_pass) as api:
        fecha_iso = _normalizar_fecha_iso(fecha)
        cc_from_det = None
        for item in detalles_seleccionados:
            raw = item.get("_raw") if isinstance(item.get("_raw"), dict) else item
            if isinstance(raw.get("CentroCosto"), dict) and raw["CentroCosto"].get("ID") == centro_costo.get("ID"):
                cc_from_det = raw["CentroCosto"]
                break
        cc_clean = _limpiar_cc(copy.deepcopy(cc_from_det or centro_costo))

        oc_detalles: list[dict[str, Any]] = []
        for idx, item in enumerate(detalles_seleccionados, start=1):
            raw = item.get("_raw") if isinstance(item.get("_raw"), dict) else item
            det = copy.deepcopy(raw)
            cant_pend = float(det.get("CantidadPendiente") or item.get("cantidad_pendiente") or 0)
            cant_comp = float(item.get("cantidad_a_comprar") or det.get("CantidadAComprar") or cant_pend)
            if cant_comp <= 0:
                raise RuntimeError(f"Cantidad a comprar inválida en partida {idx}.")
            if cant_pend > 0 and cant_comp > cant_pend + 1e-6:
                raise RuntimeError(f"Cantidad a comprar ({cant_comp}) excede la pendiente ({cant_pend}) en partida {idx}.")

            orig_id = int(det.get("ID") or item.get("id") or 0)
            det["IdDetalleOrigen"] = orig_id
            det["ID"] = -abs(orig_id) if orig_id else -idx
            det["Cantidad"] = cant_comp
            det["CantidadAComprar"] = cant_comp
            det["CantidadPendiente"] = None
            det["_nuevo"] = True
            det["Pda"] = idx
            det["PresupuestoValidado"] = None
            det["CantidadValidada"] = None
            det["FechaRequerida"] = _normalizar_fecha_iso(det.get("FechaRequerida"))
            _limpiar_detalle(det)
            oc_detalles.append(det)

        comp_obj = _compactar_entidad_simple(compania)
        prov_obj = _compactar_entidad_simple(proveedor)
        sol_obj = _compactar_entidad_simple(solicitante)
        tp_obj = _compactar_entidad_simple(tipo_proceso)
        lab_obj = _compactar_entidad_simple(lab) or {"ID": 2, "Clave": "LAB-0001", "Nombre": "OBRA"}
        prio_obj = _compactar_entidad_simple(prioridad) or _PRIORIDADES_DEFAULT[1]
        mon_obj = _compactar_entidad_simple(moneda_base, ("MoneySymbol",)) or {
            "ID": 1,
            "Clave": "MXN",
            "Nombre": "1 MXP",
        }
        cont_obj = (
            _compactar_entidad_simple(contratacion, ("IdContratista", "ContratistaClave", "ContratistaNombre"))
            if comercializadora
            else None
        )
        cc_obj = _compactar_json(cc_clean)

        payload: dict[str, Any] = {
            "ID": -1,
            "IsREQExistente": None,
            "Comentarios": comentarios.strip(),
            "Folio": None,
            "Fecha": fecha_iso,
            "TipoOrigen": None,
            "TipoCambio": float(tipo_cambio or 1.0),
            "FechaTipoCambio": fecha_iso,
            "IdLAB": lab_obj.get("ID") if lab_obj else None,
            "LAB": lab_obj,
            "IdSolicitante": sol_obj.get("ID") if sol_obj else None,
            "Solicitante": sol_obj,
            "IdPrioridad": prio_obj.get("ID") if prio_obj else None,
            "Prioridad": prio_obj,
            "IdTipoProceso": tp_obj.get("ID") if tp_obj else None,
            "TipoProceso": tp_obj,
            "IdCentroCosto": cc_obj.get("ID") if isinstance(cc_obj, dict) else None,
            "CentroCosto": cc_obj,
            "IdCompania": comp_obj.get("ID") if comp_obj else None,
            "Compania": comp_obj,
            "IdProveedor": prov_obj.get("ID") if prov_obj else None,
            "Proveedor": prov_obj,
            "IdMonedaBase": mon_obj.get("ID") if mon_obj else None,
            "MonedaBase": mon_obj,
            "IdContratacion": cont_obj.get("ID") if cont_obj else None,
            "Contratacion": cont_obj,
            "Comercializadora": bool(comercializadora),
            "IdEstatus": 13,
            "Estatus": {"ID": 13, "Clave": "A", "Nombre": "Activo"},
            "Estado": 1,
            "Version": "0",
            "Importe": 0,
            "RetencionesAmortizaciones": 0,
            "SubTotal": 0,
            "ImpuestosTrasladados": 0,
            "ImpuestosRetenidos": 0,
            "Total": 0,
            "Descuentos": 0,
            "ImporteBase": 0,
            "RetencionesAmortizacionesBase": 0,
            "SubTotalBase": 0,
            "ImpuestosTrasladadosBase": 0,
            "ImpuestosRetenidosBase": 0,
            "TotalBase": 0,
            "DescuentosBase": 0,
            "OCDetalles": [_compactar_json(d) for d in oc_detalles],
        }
        payload = _compactar_json(payload)

        assert api.client is not None
        url_save = f"{api.client.base_url}base/soc/OrdenesDeCompra/Get/SaveOCMedianteREQs"
        try:
            resp = await api.put_json("base/soc/OrdenesDeCompra/Get/SaveOCMedianteREQs", payload)
        except RuntimeError as exc:
            msg_err = str(exc)
            if "<!DOCTYPE html>" in msg_err or "<html" in msg_err:
                # Extraer detalle limpio del HTML de ASP.NET si es 500
                titulo = re.search(r"<title>(.*?)</title>", msg_err, re.I | re.S)
                stack = re.search(r"<!--\s*(\[NullReferenceException.*?)\s*-->", msg_err, re.S)
                detalle = titulo.group(1).strip() if titulo else msg_err[:300]
                if stack:
                    lineas_st = [l.strip() for l in stack.group(1).splitlines() if l.strip()][:5]
                    detalle = f"{detalle} ({' | '.join(lineas_st)})"
                raise RuntimeError(f"Aryve SaveOCMedianteREQs: {detalle}") from exc
            raise

        # Si Aryve devuelve Estado == 3 (precarga de insumos), consolidamos con SaveOC para guardar en la nube
        if isinstance(resp, dict) and resp.get("Estado") == 3 and isinstance(resp.get("Item"), dict):
            oc_item = copy.deepcopy(resp["Item"])
            oc_item["OCDetalles"] = [_limpiar_detalle(copy.deepcopy(d)) for d in (resp.get("Detalles") or oc_detalles)]
            if isinstance(oc_item.get("CentroCosto"), dict):
                _limpiar_cc(oc_item["CentroCosto"])
            save_payload = {
                "item": oc_item if isinstance(oc_item, str) else __import__("json").dumps(oc_item),
                "idPlantillaAutorizacion": None,
                "claveTipoOrigen": (oc_item.get("TipoOrigen") or {}).get("Clave") or "REQ",
            }
            resp_save = await api.put_json("base/soc/OrdenesDeCompra/GetBP/SaveOC", save_payload)
            folio = _extraer_folio_oc(resp_save) or _extraer_folio_oc(resp)
            return {
                "ok": True,
                "folio": folio,
                "id_oc": (resp_save.get("ID") if isinstance(resp_save, dict) else None) or oc_item.get("ID"),
                "estado": resp_save.get("Estado") if isinstance(resp_save, dict) else resp.get("Estado"),
                "mensaje": (resp_save.get("Mensaje") if isinstance(resp_save, dict) else None)
                or "Orden de Compra creada y guardada correctamente.",
                "raw": resp_save,
            }

        folio = _extraer_folio_oc(resp)
        mensaje = (
            resp.get("Mensaje") or resp.get("Message")
            if isinstance(resp, dict)
            else None
        ) or "Orden de Compra generada correctamente."
        return {
            "ok": True,
            "folio": folio,
            "id_oc": resp.get("ID") if isinstance(resp, dict) else None,
            "estado": resp.get("Estado") if isinstance(resp, dict) else None,
            "mensaje": mensaje,
            "raw": resp,
        }
