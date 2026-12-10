"""Servicio HTTP directo para asignar permisos de Proyecto/Obra por Posición en Aryve."""
from __future__ import annotations

import copy
import json
from typing import Any

from app.modules.orden_compra.service import buscar_centros_costo
from app.modules.usuarios.automation.aryve_http import AryveHttpSession, _BASE_URL


def _limpiar_posicion_para_sp(pos: dict[str, Any], id_pp: int, es_nueva: bool = False) -> dict[str, Any]:
    out = copy.deepcopy(pos)
    out["IdPosicionProyecto"] = id_pp
    out["Transferir"] = True
    out["PosicionEditar"] = True
    out["PosicionVista"] = True
    if es_nueva:
        out["_modificado"] = True
    # Evitar payloads gigantes con listas internas innecesarias si vienen nulas/pesadas
    for k in ("TipoDocumentosJ", "TipoProcesosJ", "TipoEspecialidadesJ", "TipoMovimientosJ", "TipoAlmacenJ", "TipoCuentaBancariaJ"):
        if k in out:
            out[k] = None
    return out


async def asignar_permiso_proyecto_aryve(
    aryve_user: str,
    aryve_pass: str,
    usuario_id: str = "",
    usuario_nombre: str = "",
    posicion_clave: str = "",
    posicion_nombre: str = "",
    obra_id: int | None = None,
    id_proyecto: int | None = None,
    obra_clave: str = "",
) -> dict[str, Any]:
    """Verifica si la posición ya tiene acceso al proyecto en Aryve y si no, la agrega vía SavePermisosBySP."""
    proy_id = id_proyecto
    if not proy_id and obra_clave:
        ccs = await buscar_centros_costo(aryve_user, aryve_pass, obra_clave)
        obra_up = obra_clave.strip().upper()
        match_cc = next((c for c in ccs if str(c.get("Clave") or "").strip().upper() == obra_up), None) or (ccs[0] if ccs else None)
        if match_cc:
            proy_id = match_cc.get("IdProyecto") or match_cc.get("ID")

    if not proy_id:
        raise ValueError(f"No se encontró IdProyecto para la obra '{obra_clave or obra_id}'.")

    async with AryveHttpSession(aryve_user, aryve_pass) as api:
        assert api.client is not None
        # 1. Consultar posiciones actuales del proyecto y catálogo de posiciones
        existentes_raw = await api.post_json(
            "base/soc/SOCProyectoPosicion/GetBP/GetAll/",
            {"parametros": {"IdProyecto": int(proy_id)}},
        )
        existentes = existentes_raw if isinstance(existentes_raw, list) else []

        posiciones_raw = await api.post_json(
            "base/kontrol/Posiciones/GetBP/GetAll/",
            {"parametros": {}},
        )
        posiciones = posiciones_raw if isinstance(posiciones_raw, list) else []

        # 2. Localizar la posición objetivo
        pos_clave_up = posicion_clave.strip().upper()
        pos_nom_up = posicion_nombre.strip().upper()
        u_id_int = int(usuario_id) if str(usuario_id).strip().isdigit() else None
        u_nom_up = usuario_nombre.strip().upper()

        pos_obj = None
        if pos_clave_up:
            pos_obj = next((p for p in posiciones if str(p.get("Clave") or "").strip().upper() == pos_clave_up), None)
        if pos_obj is None and u_id_int is not None:
            pos_obj = next((p for p in posiciones if p.get("IdUsuario") == u_id_int), None)
        if pos_obj is None and pos_nom_up:
            pos_obj = next(
                (
                    p
                    for p in posiciones
                    if str(p.get("Nombre") or "").strip().upper() == pos_nom_up
                    and (not u_nom_up or u_nom_up in str((p.get("Usuario") or {}).get("NombreCompleto") or "").upper())
                ),
                None,
            )
        if pos_obj is None:
            raise LookupError(
                f"No se encontró la posición '{posicion_clave or posicion_nombre}' en Aryve."
            )

        pos_id = int(pos_obj["ID"])
        pos_clave_real = str(pos_obj.get("Clave") or posicion_clave)
        pos_nom_real = str(pos_obj.get("Nombre") or posicion_nombre)

        # 3. Verificar si ya está asignada en el proyecto
        ya_asignada = next((x for x in existentes if int(x.get("IdPosicion") or 0) == pos_id), None)
        if ya_asignada and ya_asignada.get("editar") and ya_asignada.get("vista"):
            return {
                "ok": True,
                "ya_existia": True,
                "id_proyecto": int(proy_id),
                "id_posicion": pos_id,
                "mensaje": f"{pos_clave_real} ({pos_nom_real}) ya tenía acceso a {obra_clave or proy_id}.",
            }

        # 4. Preparar payload para SavePermisosBySP/
        payload_items: list[dict[str, Any]] = []
        for ex in existentes:
            ex_copy = copy.deepcopy(ex)
            if int(ex_copy.get("IdPosicion") or 0) == pos_id:
                ex_copy["editar"] = True
                ex_copy["vista"] = True
                ex_copy["_modificado"] = True
            else:
                ex_copy["_modificado"] = False
            ex_copy["_nuevo"] = False
            ex_copy["Transferir"] = True
            if "CentrosDeCosto" not in ex_copy or ex_copy["CentrosDeCosto"] is None:
                ex_copy["CentrosDeCosto"] = ""
            payload_items.append(ex_copy)

        if not ya_asignada:
            nuevo_item = {
                "ID": -1,
                "IdProyecto": int(proy_id),
                "IdPosicion": pos_id,
                "posicion": _limpiar_posicion_para_sp(pos_obj, -1, es_nueva=True),
                "editar": True,
                "vista": True,
                "_modificado": True,
                "_nuevo": True,
                "Transferir": True,
                "CentrosDeCosto": "",
            }
            payload_items.append(nuevo_item)

        headers = {
            **api._headers,
            "x-ek-page-id": "SCCOProyectos",
            "content-type": "text/plain;charset=UTF-8",
        }
        url_save = f"{_BASE_URL}/base/soc/SOCProyectoPosicion/Get/SavePermisosBySP/"
        res_save = await api.client.put(
            url_save,
            content=json.dumps(payload_items, ensure_ascii=False),
            headers=headers,
        )
        if api._requiere_relogin(res_save):
            await api._login_fresco()
            headers = {
                **api._headers,
                "x-ek-page-id": "SCCOProyectos",
                "content-type": "text/plain;charset=UTF-8",
            }
            res_save = await api.client.put(
                url_save,
                content=json.dumps(payload_items, ensure_ascii=False),
                headers=headers,
            )
        res_save.raise_for_status()

    return {
        "ok": True,
        "ya_existia": False,
        "id_proyecto": int(proy_id),
        "id_posicion": pos_id,
        "mensaje": f"Permiso guardado en EK10: {pos_clave_real} ({pos_nom_real}) → {obra_clave or proy_id}",
    }


async def listar_permisos_proyecto_aryve(
    aryve_user: str,
    aryve_pass: str,
    obra_clave: str = "",
    id_proyecto: int | None = None,
) -> dict[str, Any]:
    """Consulta en vivo las posiciones asignadas a un Proyecto/Obra en Aryve."""
    proy_id = id_proyecto
    if not proy_id and obra_clave:
        ccs = await buscar_centros_costo(aryve_user, aryve_pass, obra_clave)
        obra_up = obra_clave.strip().upper()
        match_cc = next((c for c in ccs if str(c.get("Clave") or "").strip().upper() == obra_up), None) or (ccs[0] if ccs else None)
        if match_cc:
            proy_id = match_cc.get("IdProyecto") or match_cc.get("ID")

    if not proy_id:
        return {"ok": False, "id_proyecto": None, "items": [], "mensaje": "Obra sin IdProyecto."}

    async with AryveHttpSession(aryve_user, aryve_pass) as api:
        raw = await api.post_json(
            "base/soc/SOCProyectoPosicion/GetBP/GetAll/",
            {"parametros": {"IdProyecto": int(proy_id)}},
        )

    rows = raw if isinstance(raw, list) else []
    items: list[dict[str, Any]] = []
    for r in rows:
        pos = r.get("posicion") if isinstance(r.get("posicion"), dict) else {}
        usr = pos.get("Usuario") if isinstance(pos.get("Usuario"), dict) else {}
        items.append(
            {
                "id_pp": r.get("ID"),
                "id_posicion": int(r.get("IdPosicion") or pos.get("ID") or 0),
                "clave_posicion": str(pos.get("Clave") or r.get("Clave") or "").strip(),
                "nombre_posicion": str(pos.get("Nombre") or r.get("Nombre") or "").strip(),
                "usuario_id": pos.get("IdUsuario") or usr.get("ID"),
                "usuario_nombre": str(usr.get("NombreCompleto") or usr.get("Nombre") or "").strip(),
                "editar": bool(r.get("editar")),
                "vista": bool(r.get("vista")),
            }
        )

    items.sort(key=lambda x: (x["usuario_nombre"] or x["nombre_posicion"]).upper())
    return {"ok": True, "id_proyecto": int(proy_id), "total": len(items), "items": items}
