from __future__ import annotations

import asyncio
import copy
import unicodedata
from typing import Any

from app.modules.usuarios.automation.aryve_http import AryveHttpSession, _enc

_HEAVY_POS_KEYS = (
    "TipoDocumentosList",
    "TipoDocumentosJ",
    "TipoProcesosList",
    "TipoProcesosJ",
    "TipoEspecialidadesList",
    "TipoEspecialidadesJ",
    "TipoMovimientosList",
    "TipoMovimientosJ",
    "TipoAlmacenList",
    "TipoAlmacenJ",
    "TipoCuentaBancariaList",
    "TipoCuentaBancariaJ",
)


def normalizar_texto(texto: str | None) -> str:
    if not texto:
        return ""
    sin_acentos = unicodedata.normalize("NFKD", str(texto)).encode("ASCII", "ignore").decode("utf-8")
    return " ".join(sin_acentos.strip().upper().split())


def es_usuario_protegido(nombre_usuario: str, protegidos_norm: set[str]) -> bool:
    nom = normalizar_texto(nombre_usuario)
    if not nom:
        return False
    return any(p in nom or nom in p for p in protegidos_norm if p)


def _extraer_nombre_usuario(pos_row: dict[str, Any]) -> str:
    pos = pos_row.get("posicion") if isinstance(pos_row.get("posicion"), dict) else {}
    usr = pos.get("Usuario") if isinstance(pos.get("Usuario"), dict) else {}
    nombre_comp = usr.get("NombreCompleto")
    if nombre_comp:
        return str(nombre_comp).strip()
    partes = [usr.get("Nombre"), usr.get("Apellidos")]
    unido = " ".join(str(p).strip() for p in partes if p)
    if unido:
        return unido
    return str(pos_row.get("Nombre") or pos.get("Nombre") or "").strip()


async def listar_proyectos(aryve_user: str, aryve_pass: str, search: str = "") -> list[dict[str, Any]]:
    async with AryveHttpSession(aryve_user=aryve_user, aryve_pass=aryve_pass) as api:
        res = await api.post_json("base/soc/SOCProyectos/allPost/", {"activos": 1})
        items = res if isinstance(res, list) else []
        q = normalizar_texto(search)
        salida: list[dict[str, Any]] = []
        for p in items:
            if not isinstance(p, dict):
                continue
            clave = str(p.get("Clave") or "").strip()
            nombre = str(p.get("Nombre") or "").strip()
            if q and q not in normalizar_texto(f"{clave} {nombre}"):
                continue
            salida.append(
                {
                    "ID": p.get("ID"),
                    "Clave": clave,
                    "Nombre": nombre,
                    "Observaciones": p.get("Observaciones"),
                    "IdClasificador": p.get("IdClasificador"),
                    "Clasificador": p.get("Clasificador"),
                    "Estatus": p.get("Estatus"),
                    "Version": p.get("Version"),
                    "_raw": p,
                }
            )
        return salida


async def obtener_posiciones_proyecto(
    aryve_user: str,
    aryve_pass: str,
    id_proyecto: int,
) -> list[dict[str, Any]]:
    async with AryveHttpSession(aryve_user=aryve_user, aryve_pass=aryve_pass) as api:
        raw = await api.get_json(
            f"base/soc/SOCProyectoPosicion/Get/GetPosicionesProyecto/{_enc({'IdProyecto': id_proyecto, 'activos': 1})}"
        )
        items = raw if isinstance(raw, list) else []
        salida: list[dict[str, Any]] = []
        for row in items:
            if not isinstance(row, dict):
                continue
            pos = row.get("posicion") if isinstance(row.get("posicion"), dict) else {}
            salida.append(
                {
                    "id": row.get("ID"),
                    "id_posicion": row.get("IdPosicion") or pos.get("ID"),
                    "id_proyecto": row.get("IdProyecto") or id_proyecto,
                    "posicion_clave": str(pos.get("Clave") or row.get("Clave") or "").strip(),
                    "posicion_nombre": str(pos.get("Nombre") or row.get("Nombre") or "").strip(),
                    "usuario_nombre": _extraer_nombre_usuario(row),
                    "cantidad_permisos_procesos": int(row.get("CantidadPermisosProcesos") or 0),
                    "cantidad_procesos": int(row.get("CantidadProcesos") or 0),
                    "_raw": row,
                }
            )
        return salida


async def depurar_permisos_proyectos(
    aryve_user: str,
    aryve_pass: str,
    *,
    proyectos: list[str | int],
    usuarios_protegidos: list[str],
) -> dict[str, Any]:
    if not proyectos:
        raise RuntimeError("Debes indicar al menos un proyecto u obra para depurar.")

    protegidos_norm = {normalizar_texto(u) for u in usuarios_protegidos if normalizar_texto(u)}

    async with AryveHttpSession(aryve_user=aryve_user, aryve_pass=aryve_pass) as api:
        todos_raw = await api.post_json("base/soc/SOCProyectos/allPost/", {"activos": 1})
        todos = todos_raw if isinstance(todos_raw, list) else []

        por_id = {int(p["ID"]): p for p in todos if isinstance(p, dict) and p.get("ID")}
        por_clave = {
            normalizar_texto(p.get("Clave")): p
            for p in todos
            if isinstance(p, dict) and p.get("Clave")
        }

        resultados_proyectos: list[dict[str, Any]] = []
        total_depurados = 0
        total_omitidos = 0
        total_ya_no = 0
        total_errores = 0

        for ref in proyectos:
            proy = None
            if isinstance(ref, int) or (isinstance(ref, str) and ref.strip().isdigit()):
                proy = por_id.get(int(ref))
            if not proy:
                ref_norm = normalizar_texto(str(ref))
                proy = por_clave.get(ref_norm)
                if not proy and ref_norm:
                    for p in todos:
                        if ref_norm in normalizar_texto(f"{p.get('Clave')} {p.get('Nombre')}"):
                            proy = p
                            break

            if not proy:
                total_errores += 1
                resultados_proyectos.append(
                    {
                        "referencia": str(ref),
                        "encontrado": False,
                        "error": f"No se encontró el proyecto '{ref}' en Aryve.",
                        "usuarios": [],
                    }
                )
                continue

            pid = int(proy["ID"])
            pos_raw = await api.get_json(
                f"base/soc/SOCProyectoPosicion/Get/GetPosicionesProyecto/{_enc({'IdProyecto': pid, 'activos': 1})}"
            )
            posiciones = pos_raw if isinstance(pos_raw, list) else []
            usuarios_res: list[dict[str, Any]] = []

            for row in posiciones:
                if not isinstance(row, dict):
                    continue
                pos_obj = row.get("posicion") if isinstance(row.get("posicion"), dict) else {}
                id_pos = int(row.get("IdPosicion") or pos_obj.get("ID") or 0)
                usuario_nom = _extraer_nombre_usuario(row)
                if not id_pos:
                    continue

                if es_usuario_protegido(usuario_nom, protegidos_norm):
                    total_omitidos += 1
                    usuarios_res.append(
                        {
                            "id_posicion": id_pos,
                            "usuario": usuario_nom or pos_obj.get("Clave") or str(id_pos),
                            "estado": "protegido",
                            "detalle": "Omitido (usuario protegido)",
                        }
                    )
                    continue

                try:
                    q = _enc({"activos": 1, "IdPosicion": id_pos, "IdProyecto": pid})
                    procs, docs, perms = await asyncio.gather(
                        api.get_json(f"base/soc/ProcesosOpcionesPosiciones/Get/GetAll/{q}"),
                        api.get_json(f"base/soc/ProyectoPermisoDocumentos/Get/GetAll/{q}"),
                        api.get_json(f"base/soc/ProyectoPermisos/Get/GetAll/{q}"),
                    )
                    procs_list = procs if isinstance(procs, list) else []
                    docs_list = docs if isinstance(docs, list) else []
                    perms_list = perms if isinstance(perms, list) else []

                    tiene_si = any(bool(pr.get("Permitir")) for pr in procs_list if isinstance(pr, dict))
                    if not tiene_si:
                        total_ya_no += 1
                        usuarios_res.append(
                            {
                                "id_posicion": id_pos,
                                "usuario": usuario_nom or str(id_pos),
                                "estado": "ya_en_no",
                                "detalle": "Ya tenía permisos de proceso en NO",
                            }
                        )
                        continue

                    procs_actualizados = []
                    for pr in procs_list:
                        if isinstance(pr, dict):
                            cp = copy.deepcopy(pr)
                            cp["Permitir"] = False
                            procs_actualizados.append(cp)

                    save_payload = {
                        "ID": pos_obj.get("ID") or id_pos,
                        "Clave": pos_obj.get("Clave") or row.get("Clave"),
                        "Nombre": pos_obj.get("Nombre") or row.get("Nombre"),
                        "Estatus": pos_obj.get("Estatus") or row.get("Estatus"),
                        "Version": pos_obj.get("Version") or row.get("Version"),
                        "IdProyecto": pid,
                        "ListaPermisos": perms_list,
                        "ListaPermisosDocumentos": docs_list,
                        "ListaPermisosProcesos": procs_actualizados,
                        "ListaPermisosMovimientos": [],
                        "ListaPermisosAlmacen": [],
                        "ListaPermisosCuentasBancarias": [],
                    }
                    await api.put_json("base/soc/ProyectoPermisos/Get/SavePermisos/", save_payload)
                    total_depurados += 1
                    usuarios_res.append(
                        {
                            "id_posicion": id_pos,
                            "usuario": usuario_nom or str(id_pos),
                            "estado": "depurado",
                            "detalle": "Permisos de proceso actualizados a NO",
                        }
                    )
                except Exception as exc:
                    total_errores += 1
                    usuarios_res.append(
                        {
                            "id_posicion": id_pos,
                            "usuario": usuario_nom or str(id_pos),
                            "estado": "error",
                            "detalle": str(exc),
                        }
                    )

            resultados_proyectos.append(
                {
                    "id_proyecto": pid,
                    "clave": proy.get("Clave"),
                    "nombre": proy.get("Nombre"),
                    "encontrado": True,
                    "usuarios": usuarios_res,
                }
            )

        return {
            "ok": True,
            "resumen": {
                "proyectos_procesados": len(resultados_proyectos),
                "depurados": total_depurados,
                "protegidos": total_omitidos,
                "ya_en_no": total_ya_no,
                "errores": total_errores,
            },
            "proyectos": resultados_proyectos,
        }


async def desasignar_posiciones_proyecto(
    aryve_user: str,
    aryve_pass: str,
    *,
    id_proyecto: int,
    ids_posiciones: list[int],
) -> dict[str, Any]:
    if not ids_posiciones:
        raise RuntimeError("Selecciona al menos un usuario/posición para desasignar.")
    objetivo = {int(x) for x in ids_posiciones}

    async with AryveHttpSession(aryve_user=aryve_user, aryve_pass=aryve_pass) as api:
        todos_raw = await api.post_json("base/soc/SOCProyectos/allPost/", {"activos": 1})
        todos = todos_raw if isinstance(todos_raw, list) else []
        proy = next((p for p in todos if isinstance(p, dict) and int(p.get("ID") or 0) == id_proyecto), None)
        if not proy:
            raise RuntimeError(f"No se encontró el proyecto ID {id_proyecto} en Aryve.")

        pos_raw, cc_raw = await asyncio.gather(
            api.get_json(
                f"base/soc/SOCProyectoPosicion/Get/GetPosicionesProyecto/{_enc({'IdProyecto': id_proyecto, 'activos': 1})}"
            ),
            api.post_json(
                "base/soc/CentroDeCostos/GetBP/BuscarCentrosCosto/",
                {"parametros": {"search": "", "activos": 1, "IdProyecto": id_proyecto}},
            ),
            return_exceptions=True,
        )

        posiciones_in = pos_raw if isinstance(pos_raw, list) else []
        centros_in = cc_raw if isinstance(cc_raw, list) else []

        posiciones_out: list[dict[str, Any]] = []
        removidos = 0
        for row in posiciones_in:
            if not isinstance(row, dict):
                continue
            item = copy.deepcopy(row)
            for k in _HEAVY_POS_KEYS:
                item[k] = None
            id_pos = int(item.get("IdPosicion") or (item.get("posicion") or {}).get("ID") or 0)
            row_id = int(item.get("ID") or 0)
            if id_pos in objetivo or row_id in objetivo:
                item["_eliminado"] = True
                item.pop("_modificado", None)
                item.pop("_nuevo", None)
                removidos += 1
            else:
                item.pop("_eliminado", None)
                item.pop("_modificado", None)
                item.pop("_nuevo", None)
            posiciones_out.append(item)

        if removidos == 0:
            raise RuntimeError("Ninguna de las posiciones seleccionadas está asignada al proyecto.")

        payload = {
            "ID": proy.get("ID"),
            "Clave": proy.get("Clave"),
            "Nombre": proy.get("Nombre"),
            "Observaciones": proy.get("Observaciones"),
            "IdClasificador": proy.get("IdClasificador") or (proy.get("Clasificador") or {}).get("ID"),
            "Clasificador": proy.get("Clasificador"),
            "Estatus": proy.get("Estatus"),
            "Version": proy.get("Version"),
            "posiciones": posiciones_out,
            "centrosdecosto": centros_in,
        }
        await api.put_json("base/soc/SOCProyectos/Get/SaveProyecto", payload)
        return {
            "ok": True,
            "id_proyecto": id_proyecto,
            "removidos": removidos,
            "mensaje": f"Se desasignaron {removidos} posición(es) del proyecto {proy.get('Clave')}.",
        }
