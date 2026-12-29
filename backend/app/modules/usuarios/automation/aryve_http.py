"""Cliente HTTP directo (sin navegador) para alta de Posiciones, Usuarios y Agentes en Aryve."""
import asyncio
import base64
import json
import re
import threading
import time
import unicodedata
import urllib.parse
from datetime import datetime
from pathlib import Path
from typing import Any, Awaitable, Callable

import httpx

from app.core.aryve_client import get_aryve_credentials
from app.core.firebase_client import FirebaseClient, sanitizar_doc_id
from app.modules.usuarios.automation.selectores import ARYVE_BASE_URL, PATRONES_CLASIFICADORES_OMITIDOS

ProgressCallback = Callable[[int, str], Awaitable[None]]

_BASE_URL = ARYVE_BASE_URL.rstrip("/")
_ESTATUS_ACTIVO = {"ID": 13, "Clave": "A", "Nombre": "Activo"}
_ESTATUS_POS_DISPONIBLE = {"ID": 457, "Clave": "D", "Nombre": "Disponible"}
_IDIOMA_ES_MX = {"ID": 384, "Clave": "es-MX", "Nombre": "Español (México)"}
_TIMEZONE_DEFAULT_MX = {
    "ID": 172,
    "Clave": "Central Standard Time (Mexico)",
    "Nombre": "(UTC-06:00) Guadalajara, Ciudad de México, Monterrey",
}
_PAIS_MX = {"ID": 1}

# Cachés en memoria para respuesta sub-segundo sin re-descargar catálogos fijos en cada alta
_COOKIE_CACHE: dict[str, tuple[float, dict[str, str]]] = {}
_COOKIE_TTL_SECONDS = 20 * 60.0  # 20 min (con auto-renovación transparente si expira antes)
_CATALOG_CACHE: dict[str, tuple[float, Any]] = {}
_CATALOG_TTL_SECONDS = 30 * 60.0  # 30 min para catálogos estáticos de Aryve

# Reglas deterministas de Área Organizacional por familia de puesto (evita caer en ABASTECIMIENTOS)
_REGLAS_AREA_POR_PUESTO: tuple[tuple[tuple[str, ...], str, str], ...] = (
    (("CALL CENTER",), "PROSPDIG", "CALL CENTER"),
    (("LIDER DE VENT", "GERENTE DE VENT"), "LIDER", "LIDER DE VENTAS"),
    (("CONTRALORIA COMERCIAL", "ADMINISTRADOR VENTAS"), "CONTVTAS", "CONTRALORÍA DE VENTAS - COBRANZA"),
    (("ASESOR DE VENT", "ASESOR VENT", "BROKER"), "VENT", "VENTAS"),
    (("POSTVENTA", "POSVENTA", "POST - VENT", "ENTREGAS"), "POST - VTS", "POST - VENTAS"),
    (("TITULACION",), "TITU", "TITULACIÓN"),
    (("CONTRALOR DE OBRA", "CONTROL DE OBRA"), "CONT DE OBRA", "CONTROL DE OBRA"),
    (("RESIDENTE DE OBRA", "ENCARGADO DE OBRA"), "RESID", "RESIDENTE DE OBRA"),
    (("GERENTE DE OBRA", "DIRECTOR DE PLAZA"), "GEREOBRA", "GERENTE DE OBRA"),
    (("OBRA",), "OBRA", "OBRA"),
    (("CAPTURISTA ALMACEN", "ALMACEN"), "ALMA", "ALMACEN"),
    (("COMPRADOR", "ABASTECIMIENTO"), "ABAST", "ABASTECIMIENTOS"),
    (("MARKETING", "MERCADOTECNIA", "ACCOUNT MANAGER"), "MARK", "MARKETING"),
    (("CONTABILIDAD",), "CONTA", "CONTABILIDAD"),
    (("PRESUPUESTO",), "COST Y PPTO", "COSTOS Y PRESPUESTOS"),
    (("PROYECTO",), "PROY", "PROYECTOS"),
    (("SISTEMAS", "ADMINISTRADOR ARYVE", "ADMINISTRADOR EK", "ANALISTA DE DATOS"), "SIST", "SISTEMAS"),
)


def inferir_area_por_puesto(puesto_nombre: str) -> tuple[str, str]:
    """Devuelve (area_clave, area_organizacion) inferida del nombre del puesto si la plantilla no la trae."""
    p = _norm(puesto_nombre)
    if not p:
        return ("", "")
    for patrones, clave, nombre in _REGLAS_AREA_POR_PUESTO:
        if any(pat in p for pat in patrones):
            return (clave, nombre)
    return ("", "")


_PLANTILLA_PUESTO_CACHE: dict[str, dict[str, Any]] = {}
_PLANTILLA_CACHE_MAX = 150
_PLANTILLA_CACHE_PATH = Path(__file__).resolve().parents[4] / "data" / "usuarios" / "plantillas_puesto_cache.json"
_PLANTILLA_DISK_LOADED = False
_PLANTILLA_DISK_LOCK = threading.Lock()
_FALLBACK_FAMILIA_PUESTO: tuple[tuple[str, str], ...] = (
    ("ASESOR DE VENT", "ASESOR DE VENTA"),
    ("BROKER", "BROKER QUERETARO"),
    ("ASESOR CALL CENTER", "ASESOR CALL CENTER QUERETARO"),
    ("LIDER CALL CENTER", "LIDER CALL CENTER TAMPICO"),
    ("LIDER DE VENT", "LIDER DE VENTAS TAMPICO"),
    ("GERENTE DE VENT", "GERENTE DE VENTAS TAMPICO"),
    ("RESIDENTE DE OBRA", "RESIDENTE DE OBRA TAMPICO"),
    ("AUXILIAR DE OBRA", "AUXILIAR DE OBRA"),
    ("CONTRALOR DE OBRA", "CONTRALOR DE OBRA"),
    ("ANALISTA DE TITULACION", "ANALISTA DE TITULACION TAMPICO"),
)


def _cargar_cache_disco_plantillas() -> None:
    global _PLANTILLA_DISK_LOADED
    if _PLANTILLA_DISK_LOADED:
        return
    with _PLANTILLA_DISK_LOCK:
        if _PLANTILLA_DISK_LOADED:
            return
        _PLANTILLA_DISK_LOADED = True
        try:
            if _PLANTILLA_CACHE_PATH.exists():
                raw = json.loads(_PLANTILLA_CACHE_PATH.read_text(encoding="utf-8"))
                if isinstance(raw, dict):
                    for k, v in raw.items():
                        if isinstance(v, dict) and v:
                            _PLANTILLA_PUESTO_CACHE[str(k).strip().upper()] = v
        except Exception as exc:
            print(f"[AryveHTTP] No se pudo leer cache en disco de plantillas: {exc}")


def _guardar_cache_disco_plantillas() -> None:
    with _PLANTILLA_DISK_LOCK:
        try:
            _PLANTILLA_CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
            tmp = _PLANTILLA_CACHE_PATH.with_suffix(".json.tmp")
            tmp.write_text(json.dumps(_PLANTILLA_PUESTO_CACHE, ensure_ascii=False), encoding="utf-8")
            tmp.replace(_PLANTILLA_CACHE_PATH)
        except Exception as exc:
            print(f"[AryveHTTP] No se pudo guardar cache en disco de plantillas: {exc}")


def _guardar_plantilla_en_memoria(nombre_upper: str, datos: dict[str, Any]) -> None:
    if len(_PLANTILLA_PUESTO_CACHE) >= _PLANTILLA_CACHE_MAX and nombre_upper not in _PLANTILLA_PUESTO_CACHE:
        try:
            oldest = next(iter(_PLANTILLA_PUESTO_CACHE))
            _PLANTILLA_PUESTO_CACHE.pop(oldest, None)
        except StopIteration:
            pass
    _PLANTILLA_PUESTO_CACHE[nombre_upper] = datos


async def cargar_plantilla_puesto(puesto_nombre: str, forzar: bool = False) -> dict[str, Any]:
    """Lee la plantilla del puesto (Área, Niveles, Grupos, Clasificadores) con caché en memoria/disco y timeout duro."""
    nombre_upper = (puesto_nombre or "").strip().upper()
    if not nombre_upper:
        return {}

    _cargar_cache_disco_plantillas()
    cached = _PLANTILLA_PUESTO_CACHE.get(nombre_upper)
    if not forzar and cached:
        return cached

    def _fetch() -> dict[str, Any]:
        if FirebaseClient.is_quota_exceeded():
            return {}
        try:
            db = FirebaseClient.get_db()
            if db is None:
                return {}
            col = db.collection("POSICIONES")
            snap = col.document(sanitizar_doc_id(nombre_upper)).get(timeout=7.0)
            datos = (snap.to_dict() or {}) if snap.exists else {}

            tiene_plantilla = bool(
                datos.get("niveles_asignados") or datos.get("grupos") or datos.get("clasificadores")
            )
            if not tiene_plantilla:
                for patron, doc_base in _FALLBACK_FAMILIA_PUESTO:
                    if patron in nombre_upper and doc_base != nombre_upper:
                        snap_base = col.document(sanitizar_doc_id(doc_base)).get(timeout=5.0)
                        if snap_base.exists:
                            base_dict = snap_base.to_dict() or {}
                            datos = {**base_dict, **{k: v for k, v in datos.items() if v}}
                        break
            return datos
        except Exception as exc:
            FirebaseClient.mark_quota_exceeded(exc)
            print(f"[AryveHTTP] Aviso leyendo plantilla de Firestore: {exc}")
            return {}

    res: dict[str, Any] = {}
    try:
        res = await asyncio.wait_for(asyncio.to_thread(_fetch), timeout=9.0)
    except asyncio.TimeoutError:
        print(f"[AryveHTTP] Timeout (>9s) leyendo plantilla de Firestore para '{nombre_upper}'")
        res = {}

    if not res and cached:
        return cached

    if not res.get("area_organizacion") and not res.get("area_clave"):
        cve_inf, nom_inf = inferir_area_por_puesto(nombre_upper)
        if cve_inf:
            res = {**res, "area_clave": cve_inf, "area_organizacion": nom_inf}
    if res:
        _guardar_plantilla_en_memoria(nombre_upper, res)
        if res.get("clasificadores") or res.get("resumen_clasificadores_por_abuelo") or res.get("niveles_asignados"):
            await asyncio.to_thread(_guardar_cache_disco_plantillas)
    return res


def _norm(val: str) -> str:
    limpio = "".join(
        c for c in unicodedata.normalize("NFKD", str(val or "")) if not unicodedata.combining(c)
    )
    return re.sub(r"\s+", " ", limpio).strip().upper()


def _enc(obj: dict[str, Any]) -> str:
    raw = urllib.parse.quote(json.dumps(obj, separators=(",", ":")))
    return base64.b64encode(raw.encode("utf-8")).decode("ascii")


def _slim(obj: dict[str, Any] | None) -> dict[str, Any] | None:
    """Reduce un objeto de catálogo Aryve a sus campos mínimos para no exceder MaxJsonLength de ASP.NET."""
    if not isinstance(obj, dict):
        return None
    out: dict[str, Any] = {}
    for k in ("ID", "Clave", "Nombre", "Version"):
        if k in obj and obj[k] is not None:
            out[k] = obj[k]
    return out


def _slim_clasificador_item(c: dict[str, Any]) -> dict[str, Any]:
    """Solo campos planos requeridos por el modelo C# para no exceder MaxJsonDeserializerMembers (1000)."""
    out: dict[str, Any] = {
        "ID": c.get("ID", -1),
        "IdEntidad": c.get("IdEntidad", -1),
        "ClaveEntidad": c.get("ClaveEntidad", "USUARIOS"),
        "IdTipoClasificador": c.get("IdTipoClasificador"),
        "IdClasificador": c.get("IdClasificador"),
        "IdEstatus": c.get("IdEstatus", _ESTATUS_ACTIVO["ID"]),
        "Estado": c.get("Estado", 1),
    }
    return {k: v for k, v in out.items() if v is not None}


def _slim_nivel_item(n: dict[str, Any]) -> dict[str, Any]:
    out = {
        "ID": n.get("ID", -1),
        "IdCompania": n.get("IdCompania"),
        "IdNivel": n.get("IdNivel"),
        "IdEstatus": n.get("IdEstatus", _ESTATUS_ACTIVO["ID"]),
        "Estado": n.get("Estado", 1),
        "Version": n.get("Version"),
    }
    return {k: v for k, v in out.items() if v is not None}


def _slim_grupo_item(g: dict[str, Any]) -> dict[str, Any]:
    out = {
        "ID": g.get("ID", -1),
        "IdGrupo": g.get("IdGrupo"),
        "IdEstatus": g.get("IdEstatus", _ESTATUS_ACTIVO["ID"]),
        "Estado": g.get("Estado", 1),
        "Version": g.get("Version"),
    }
    return {k: v for k, v in out.items() if v is not None}


def _match_item(items: list[dict[str, Any]], target: str, keys: tuple[str, ...] = ("Nombre", "Clave")) -> dict[str, Any] | None:
    """Busca coincidencia exacta o parcial sin acentos en un catálogo de Aryve."""
    t_norm = _norm(target)
    if not t_norm or not items:
        return None
    for item in items:
        for k in keys:
            if _norm(item.get(k) or "") == t_norm:
                return item
    for item in items:
        for k in keys:
            cand = _norm(item.get(k) or "")
            if cand and (t_norm in cand or cand in t_norm):
                return item
    return None


def _es_clasificador_omitido(nombre_padre: str) -> bool:
    texto = _norm(nombre_padre)
    return any(pat in texto for pat in PATRONES_CLASIFICADORES_OMITIDOS)


def _es_puesto_comisionable_ventas(puesto_nombre: str) -> bool:
    p = _norm(puesto_nombre)
    return any(clave in p for clave in ("ASESOR DE VENT", "LIDER DE VENT", "GERENTE DE VENT"))


def _extraer_padres_e_hijos(clasificadores: dict[str, Any]) -> list[tuple[str, list[str]]]:
    """Desenrolla clasificadores anidados (abuelo -> padre -> hijos) unificando padres repetidos."""
    acumulado: dict[str, list[str]] = {}
    orden: list[str] = []

    def _recorrer(nodo: Any) -> None:
        if not isinstance(nodo, dict):
            return
        for k, v in nodo.items():
            clave_padre = str(k or "").strip()
            if not clave_padre or _es_clasificador_omitido(clave_padre):
                continue
            if isinstance(v, dict):
                _recorrer(v)
            elif isinstance(v, list):
                limpios = [str(x).strip() for x in v if str(x).strip()]
                if limpios:
                    if clave_padre not in acumulado:
                        acumulado[clave_padre] = []
                        orden.append(clave_padre)
                    for item in limpios:
                        if item not in acumulado[clave_padre]:
                            acumulado[clave_padre].append(item)
            elif v:
                val_str = str(v).strip()
                if val_str:
                    if clave_padre not in acumulado:
                        acumulado[clave_padre] = []
                        orden.append(clave_padre)
                    if val_str not in acumulado[clave_padre]:
                        acumulado[clave_padre].append(val_str)

    _recorrer(clasificadores)
    return [(p, acumulado[p]) for p in orden]


def _extraer_id_respuesta(data: Any) -> str:
    """Extrae el ID numérico devuelto por Aryve en un Save (dict, int o str)."""
    if isinstance(data, dict):
        uid = data.get("ID") or data.get("id") or data.get("Id")
        if uid and int(uid) > 0:
            return str(int(uid))
        inner = data.get("Data") or data.get("data") or data.get("entidad")
        if isinstance(inner, dict):
            return _extraer_id_respuesta(inner)
    elif isinstance(data, int) and data > 0:
        return str(data)
    return ""


class AryveHttpSession:
    """Sesión HTTP autenticada con caché de cookie ASP.NET y auto-renovación transparente."""

    def __init__(self, aryve_user: str = "", aryve_pass: str = "") -> None:
        if not aryve_user or not aryve_pass:
            aryve_user, aryve_pass = get_aryve_credentials()
        if not aryve_user or not aryve_pass:
            raise RuntimeError("Faltan credenciales de Aryve (configúralas en tu perfil o en .env).")
        self._user = aryve_user
        self._pass = aryve_pass
        self._headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
            "Referer": f"{_BASE_URL}/",
            "X-Requested-With": "XMLHttpRequest",
        }
        self.client: httpx.AsyncClient | None = None

    async def _login_fresco(self) -> None:
        assert self.client is not None
        self.client.cookies.clear()
        res = await self.client.post(
            f"{_BASE_URL}/kontrol/login/validate",
            data={"username": self._user, "password": self._pass, "returnUrl": "", "msj": ""},
            headers=self._headers,
        )
        if res.status_code != 200 or ".AspNet.ApplicationCookie" not in self.client.cookies:
            raise RuntimeError(f"Error autenticando en Aryve vía HTTP (status {res.status_code}).")
        _COOKIE_CACHE[self._user] = (time.monotonic(), dict(self.client.cookies))

    async def __aenter__(self) -> "AryveHttpSession":
        self.client = httpx.AsyncClient(verify=False, timeout=30.0, follow_redirects=True)
        cached = _COOKIE_CACHE.get(self._user)
        if cached and (time.monotonic() - cached[0]) < _COOKIE_TTL_SECONDS:
            for k, v in cached[1].items():
                self.client.cookies.set(k, v)
            return self
        try:
            await self._login_fresco()
        except Exception:
            await self.client.aclose()
            self.client = None
            raise
        return self

    async def __aexit__(self, *_args: Any) -> None:
        if self.client is not None:
            await self.client.aclose()
            self.client = None

    @staticmethod
    def _requiere_relogin(res: httpx.Response) -> bool:
        if res.status_code in (401, 403):
            return True
        ct = (res.headers.get("content-type") or "").lower()
        if "text/html" in ct and ("login" in str(res.url).lower() or "username" in res.text[:1500].lower()):
            return True
        return False

    async def get_json(self, path: str, use_cache: bool = False) -> Any:
        if use_cache:
            hit = _CATALOG_CACHE.get(path)
            if hit and (time.monotonic() - hit[0]) < _CATALOG_TTL_SECONDS:
                return hit[1]
        assert self.client is not None
        url = f"{_BASE_URL}/{path.lstrip('/')}"
        res = await self.client.get(url, headers=self._headers)
        if self._requiere_relogin(res):
            await self._login_fresco()
            res = await self.client.get(url, headers=self._headers)
        res.raise_for_status()
        data = res.json()
        if use_cache:
            _CATALOG_CACHE[path] = (time.monotonic(), data)
        return data

    async def post_json(self, path: str, payload: dict[str, Any]) -> Any:
        assert self.client is not None
        url = f"{_BASE_URL}/{path.lstrip('/')}"
        res = await self.client.post(url, json=payload, headers=self._headers)
        if self._requiere_relogin(res):
            await self._login_fresco()
            res = await self.client.post(url, json=payload, headers=self._headers)
        res.raise_for_status()
        return res.json()

    async def put_json(self, path: str, payload: dict[str, Any]) -> Any:
        assert self.client is not None
        url = f"{_BASE_URL}/{path.lstrip('/')}"
        res = await self.client.put(url, json=payload, headers=self._headers)
        if self._requiere_relogin(res):
            await self._login_fresco()
            res = await self.client.put(url, json=payload, headers=self._headers)
        if res.status_code >= 400:
            raise RuntimeError(f"Aryve PUT {path} respondió HTTP {res.status_code}: {res.text[:300]}")
        return res.json() if res.text.strip() else {}


async def _crear_posicion_en_sesion(
    api: AryveHttpSession,
    datos: dict[str, Any],
    on_progress: ProgressCallback,
) -> dict[str, Any]:
    clave = str(datos.get("clave") or "").strip().upper()
    nombre = str(datos.get("nombre") or "").strip().upper()
    categoria = str(datos.get("categoria") or nombre).strip().upper()
    padre = str(datos.get("padre") or "").strip().upper()
    estatus = str(datos.get("estatus") or "ACTIVO").strip().upper()

    if not clave or not nombre:
        raise RuntimeError("Clave y Nombre de la posición son obligatorios.")

    await on_progress(30, f"Consultando catálogos para {clave}...")
    cats_task = api.get_json(
        f"base/kontrol/categorias/all/{_enc({'activos': 1, 'PuestoActivo': 1})}", use_cache=True
    )
    padres_task = (
        api.get_json(f"base/kontrol/Posiciones/Get/GetPosicionPadre/{_enc({'activos': 1, 'IdPosicion': 0})}")
        if padre
        else asyncio.sleep(0, result=[])
    )
    cats, padres = await asyncio.gather(cats_task, padres_task)

    cat_obj = _match_item(cats if isinstance(cats, list) else [], categoria) or _match_item(cats if isinstance(cats, list) else [], nombre)
    if not cat_obj and isinstance(cats, list):
        for palabra in categoria.split():
            if len(palabra) >= 3:
                cat_obj = _match_item(cats, palabra)
                if cat_obj:
                    break
    if not cat_obj and isinstance(cats, list) and cats:
        cat_obj = cats[0]

    padre_obj = _match_item(padres if isinstance(padres, list) else [], padre) if padre else None

    payload = {
        "ID": -1,
        "Clave": clave,
        "Nombre": nombre,
        "Padre": _slim(padre_obj),
        "IdPadre": padre_obj.get("ID") if isinstance(padre_obj, dict) else None,
        "Categoria": _slim(cat_obj),
        "IdCategoria": cat_obj.get("ID") if isinstance(cat_obj, dict) else None,
        "Estatus": _ESTATUS_POS_DISPONIBLE,
        "IdEstatus": _ESTATUS_POS_DISPONIBLE["ID"],
        "Version": None,
    }

    await on_progress(45, f"Guardando posición {clave} en Aryve (HTTP)...")
    saved = await api.put_json("base/kontrol/posiciones/save", payload)
    id_pos = _extraer_id_respuesta(saved)

    return {
        "id_posicion": id_pos,
        "clave": clave,
        "nombre": nombre,
        "categoria": categoria,
        "padre": padre,
        "estatus": estatus,
        "modo": "http",
    }


def _seleccionar_posicion_disponible_lista(
    posiciones: list[dict[str, Any]],
    puesto_nom: str,
    clave_preferida: str = "",
    id_preferido: str = "",
) -> dict[str, Any] | None:
    target = _norm(puesto_nom)
    cve_pref = _norm(clave_preferida)
    id_pref = str(id_preferido or "").strip()
    if (not target and not cve_pref and not id_pref) or not posiciones:
        return None

    if id_pref.isdigit():
        for p in posiciones:
            if str(p.get("ID") or "") == id_pref:
                return p
    if cve_pref:
        for p in posiciones:
            if _norm(p.get("Clave") or "") == cve_pref:
                return p

    candidatos: list[tuple[int, int, dict[str, Any]]] = []
    for p in posiciones:
        nom = _norm(p.get("Nombre") or "")
        cve = _norm(p.get("Clave") or "")
        est = p.get("Estatus") if isinstance(p.get("Estatus"), dict) else {}
        est_cve = _norm(est.get("Clave") or "")
        est_nom = _norm(est.get("Nombre") or "")
        disponible = (not est_cve or est_cve == "D" or "DISPONIBLE" in est_nom) and not p.get("IdUsuario")
        if not disponible:
            continue
        if target in nom or target in cve:
            m = re.search(r"POS-(\d+)", cve)
            num = int(m.group(1)) if m else 0
            exacto = 1 if nom == target else 0
            candidatos.append((exacto, num, p))

    if not candidatos:
        return None
    candidatos.sort(key=lambda x: (x[0], x[1]), reverse=True)
    return candidatos[0][2]


async def _construir_clasificadores_payload(
    api: AryveHttpSession,
    clasificadores_cfg: dict[str, Any],
) -> list[dict[str, Any]]:
    pares = _extraer_padres_e_hijos(clasificadores_cfg)
    if not pares:
        return []

    tipos = await api.get_json(
        f"base/kontrol/tiposClasificador/all/{_enc({'activos': 1})}", use_cache=True
    )
    tipos_list = tipos if isinstance(tipos, list) else []

    tareas = []
    tipos_resueltos: list[tuple[dict[str, Any], list[str]]] = []
    for nombre_padre, hijos in pares:
        tipo_obj = _match_item(tipos_list, nombre_padre, keys=("Nombre", "Clave"))
        if not tipo_obj:
            continue
        id_tipo = tipo_obj.get("ID")
        if not id_tipo:
            continue
        tipos_resueltos.append((tipo_obj, hijos))
        tareas.append(
            api.get_json(
                f"base/kontrol/clasificadores/all/{_enc({'idTipoClasificador': int(id_tipo), 'activos': 1})}",
                use_cache=True,
            )
        )

    if not tareas:
        return []

    respuestas = await asyncio.gather(*tareas, return_exceptions=True)
    salida: list[dict[str, Any]] = []
    vistos: set[tuple[int, int]] = set()

    for (tipo_obj, hijos_objetivo), resp in zip(tipos_resueltos, respuestas):
        if isinstance(resp, Exception) or not isinstance(resp, list):
            continue
        id_tipo = int(tipo_obj["ID"])
        for h in hijos_objetivo:
            hijo_obj = _match_item(resp, h, keys=("Nombre", "Clave"))
            if not hijo_obj or not hijo_obj.get("ID"):
                continue
            id_hijo = int(hijo_obj["ID"])
            if (id_tipo, id_hijo) in vistos:
                continue
            vistos.add((id_tipo, id_hijo))
            salida.append(
                {
                    "ID": -1,
                    "IdEntidad": -1,
                    "ClaveEntidad": "USUARIOS",
                    "IdTipoClasificador": id_tipo,
                    "IdClasificador": id_hijo,
                    "IdEstatus": _ESTATUS_ACTIVO["ID"],
                    "Estado": 1,
                }
            )
    return salida


async def _activar_agente_comisionable_http(api: AryveHttpSession, id_usuario: str) -> None:
    uid = int(id_usuario)
    agente = await api.post_json("usuario/agente", {"id": uid})
    if not isinstance(agente, dict):
        return
    agente["Comisionable"] = True
    agente["IdUsuario"] = uid
    if not agente.get("ID"):
        agente["ID"] = -1
    if not agente.get("Estatus"):
        agente["Estatus"] = _ESTATUS_ACTIVO
        agente["IdEstatus"] = _ESTATUS_ACTIVO["ID"]
    await api.put_json("base/scv/agentes/save", agente)


async def _crear_usuario_en_sesion(
    api: AryveHttpSession,
    datos: dict[str, Any],
    puesto_cfg: dict[str, Any],
    on_progress: ProgressCallback,
) -> dict[str, Any]:
    nombres = str(datos.get("nombres") or "").strip().upper()
    apellidos = str(datos.get("apellidos") or "").strip().upper()
    correo_clave = str(datos.get("correo_clave") or "").strip().lower()
    puesto_nom = str(datos.get("posicion") or "").strip().upper()
    guardar_prod = bool(datos.get("guardar_produccion", True))

    clave_usuario = correo_clave
    email_usuario = correo_clave if "@" in correo_clave else f"{correo_clave}@grupovelas.com"
    telefono_usuario = str(datos.get("telefono") or puesto_cfg.get("telefono") or "8100000000").strip()
    hoy_iso = datetime.now().strftime("%Y-%m-%dT12:00:00")
    fin_iso = "2099-12-31T12:00:00"
    fin_str = "31/12/2099"
    area_clave_cfg = str(puesto_cfg.get("area_clave") or "").strip()
    area_org = str(
        puesto_cfg.get("area_organizacion")
        or puesto_cfg.get("area_organizacional")
        or puesto_cfg.get("area")
        or ""
    ).strip()
    if not area_clave_cfg and not area_org:
        area_clave_cfg, area_org = inferir_area_por_puesto(puesto_nom)
    elif not area_clave_cfg:
        area_clave_inf, _ = inferir_area_por_puesto(puesto_nom)
        if area_clave_inf and _norm(area_org) == "VENTAS" and area_clave_inf == "VENT":
            area_clave_cfg = "VENT"

    tz_nom = str(puesto_cfg.get("time_zone") or "").strip()
    pos_id_directo = str(datos.get("posicion_id") or "").strip()
    pos_cve_directa = str(datos.get("posicion_clave") or "").strip().upper()
    tiene_pos_directa = bool(pos_id_directo.isdigit() and pos_cve_directa)

    await on_progress(65, "Cargando catálogos de usuario en Aryve (HTTP)...")
    (
        posiciones,
        areas,
        timezones,
        companias,
        niveles,
        grupos,
    ) = await asyncio.gather(
        asyncio.sleep(0, result=[])
        if tiene_pos_directa
        else api.get_json(f"base/kontrol/Posiciones/Get/GetAllEstatusPosiciones/{_enc({'Usuarios': 1})}"),
        api.get_json("catalogos/get(AREASORGANIZACION)", use_cache=True),
        asyncio.sleep(0, result=[]) if not tz_nom else api.get_json("catalogos/get(TIMEZONE)", use_cache=True),
        api.get_json(f"base/kontrol/companias/all/{_enc({'activos': 1})}", use_cache=True),
        api.get_json(f"base/kontrol/niveles/all/{_enc({'activos': 1})}", use_cache=True),
        api.get_json(f"base/kontrol/gruposUsuario/all/{_enc({'activos': 1})}", use_cache=True),
    )

    if tiene_pos_directa:
        pos_obj: dict[str, Any] | None = {
            "ID": int(pos_id_directo),
            "Clave": pos_cve_directa,
            "Nombre": puesto_nom,
        }
    else:
        pos_obj = _seleccionar_posicion_disponible_lista(
            posiciones if isinstance(posiciones, list) else [],
            puesto_nom,
            clave_preferida=pos_cve_directa,
            id_preferido=pos_id_directo,
        )

    areas_list = areas if isinstance(areas, list) else []
    area_obj = None
    if area_clave_cfg:
        area_obj = _match_item(areas_list, area_clave_cfg, keys=("Clave",))
    if not area_obj and area_org:
        area_obj = _match_item(areas_list, area_org, keys=("Nombre", "Clave"))
    if not area_obj:
        cve_inf, nom_inf = inferir_area_por_puesto(puesto_nom)
        if cve_inf:
            area_obj = _match_item(areas_list, cve_inf, keys=("Clave",)) or _match_item(
                areas_list, nom_inf, keys=("Nombre",)
            )
    if area_obj and not area_org:
        area_org = str(area_obj.get("Nombre") or "").strip().upper()

    tz_obj = (
        _match_item(timezones if isinstance(timezones, list) else [], tz_nom)
        if tz_nom
        else None
    ) or _TIMEZONE_DEFAULT_MX
    idioma_obj = _IDIOMA_ES_MX

    niveles_payload: list[dict[str, Any]] = []
    comp_list = companias if isinstance(companias, list) else []
    niv_list = niveles if isinstance(niveles, list) else []
    for n in puesto_cfg.get("niveles_asignados") or []:
        if not isinstance(n, dict) or not n.get("compania") or not n.get("nivel"):
            continue
        comp_obj = _match_item(comp_list, str(n["compania"]))
        niv_obj = _match_item(niv_list, str(n["nivel"]))
        if comp_obj and niv_obj:
            niveles_payload.append(
                {
                    "ID": -1,
                    "IdCompania": comp_obj["ID"],
                    "IdNivel": niv_obj["ID"],
                    "IdEstatus": _ESTATUS_ACTIVO["ID"],
                    "Estado": 1,
                }
            )

    grupos_payload: list[dict[str, Any]] = []
    grp_list = grupos if isinstance(grupos, list) else []
    for g in puesto_cfg.get("grupos") or []:
        if not g:
            continue
        grp_obj = _match_item(grp_list, str(g))
        if grp_obj:
            grupos_payload.append(
                {
                    "ID": -1,
                    "IdGrupo": grp_obj["ID"],
                    "IdEstatus": _ESTATUS_ACTIVO["ID"],
                    "Estado": 1,
                }
            )

    await on_progress(82, "Resolviendo clasificadores del puesto (HTTP)...")
    clasif_payload = await _construir_clasificadores_payload(
        api, puesto_cfg.get("clasificadores") or {}
    )

    usuario_payload: dict[str, Any] = {
        "ID": -1,
        "Bloqueado": False,
        "Clave": clave_usuario,
        "Nombre": nombres,
        "Apellidos": apellidos,
        "DashBoard": None,
        "Email": email_usuario,
        "VigenciaInicio": hoy_iso,
        "FechaInactivo": None,
        "VigenciaFin": fin_iso,
        "InicioOperaciones": None,
        "Posicion": _slim(pos_obj),
        "IdPosicion": pos_obj.get("ID") if isinstance(pos_obj, dict) else None,
        "AreaOrganizacion": _slim(area_obj),
        "IdAreaOrganizacion": area_obj.get("ID") if isinstance(area_obj, dict) else None,
        "TimeZone": _slim(tz_obj),
        "IdTimeZone": tz_obj.get("ID") if isinstance(tz_obj, dict) else 172,
        "Idioma": _slim(idioma_obj),
        "IdIdioma": idioma_obj.get("ID") if isinstance(idioma_obj, dict) else 384,
        "PaisTelefono": _PAIS_MX,
        "IdPaisTelefono": _PAIS_MX["ID"],
        "Telefono": telefono_usuario,
        "Estatus": _ESTATUS_ACTIVO,
        "IdEstatus": _ESTATUS_ACTIVO["ID"],
        "Niveles": niveles_payload,
        "Delegados": [],
        "Grupos": grupos_payload,
        "Clasificadores": clasif_payload,
        "UsuarioGestor": None,
        "Version": None,
    }

    id_aryve_creado = ""
    if guardar_prod:
        await on_progress(92, "Guardando usuario completo en Aryve (HTTP)...")
        saved = await api.put_json("base/kontrol/usuarios/save", usuario_payload)
        id_aryve_creado = _extraer_id_respuesta(saved)

        if id_aryve_creado and _es_puesto_comisionable_ventas(puesto_nom):
            await on_progress(97, "Activando agente comisionable (HTTP)...")
            try:
                await _activar_agente_comisionable_http(api, id_aryve_creado)
            except Exception as exc:
                print(f"[AryveHTTP] Aviso activando comisionable #{id_aryve_creado}: {exc}")

    return {
        "id_aryve": id_aryve_creado,
        "clave": clave_usuario,
        "nombres": nombres,
        "apellidos": apellidos,
        "correo_clave": email_usuario,
        "posicion": puesto_nom,
        "posicion_clave": str(pos_obj.get("Clave") or "").strip() if isinstance(pos_obj, dict) else "",
        "area": area_org,
        "telefono": telefono_usuario,
        "vigencia_fin": fin_str,
        "niveles_count": len(niveles_payload),
        "grupos_count": len(grupos_payload),
        "clasificadores_count": len(clasif_payload),
        "modo": "http",
    }


async def ejecutar_alta_posicion_http(
    datos: dict[str, Any],
    on_progress: ProgressCallback,
    aryve_user: str = "",
    aryve_pass: str = "",
) -> dict[str, Any]:
    await on_progress(15, "Autenticando en Aryve (HTTP)...")
    async with AryveHttpSession(aryve_user, aryve_pass) as api:
        return await _crear_posicion_en_sesion(api, datos, on_progress)


async def ejecutar_alta_usuario_http(
    datos: dict[str, Any],
    puesto_cfg: dict[str, Any],
    on_progress: ProgressCallback,
    aryve_user: str = "",
    aryve_pass: str = "",
) -> dict[str, Any]:
    await on_progress(20, "Autenticando en Aryve (HTTP)...")
    async with AryveHttpSession(aryve_user, aryve_pass) as api:
        return await _crear_usuario_en_sesion(api, datos, puesto_cfg, on_progress)


async def ejecutar_alta_completa_http(
    pos_datos: dict[str, Any],
    usr_datos: dict[str, Any],
    puesto_cfg: dict[str, Any],
    on_progress: ProgressCallback,
    on_posicion_done: Callable[[dict[str, Any]], Awaitable[None]] | None = None,
    aryve_user: str = "",
    aryve_pass: str = "",
) -> dict[str, Any]:
    await on_progress(15, "Autenticando sesión única en Aryve (HTTP)...")
    async with AryveHttpSession(aryve_user, aryve_pass) as api:
        pos_res = await _crear_posicion_en_sesion(api, pos_datos, on_progress)
        if on_posicion_done is not None:
            await on_posicion_done(pos_res)

        puesto_nom = str(usr_datos.get("posicion") or pos_datos.get("nombre") or "").strip().upper()
        usr_res = await _crear_usuario_en_sesion(
            api,
            {
                **usr_datos,
                "posicion": puesto_nom,
                "posicion_clave": str(pos_res.get("clave") or pos_datos.get("clave") or ""),
                "posicion_id": str(pos_res.get("id_posicion") or ""),
            },
            puesto_cfg,
            on_progress,
        )
        return {"posicion": pos_res, "usuario": usr_res}


async def ejecutar_asignacion_clasificadores_http(
    id_aryve: str,
    puesto: str,
    puesto_cfg: dict[str, Any],
    on_progress: ProgressCallback,
    aryve_user: str = "",
    aryve_pass: str = "",
) -> dict[str, Any]:
    uid_clean = str(id_aryve or "").strip()
    if not uid_clean or not uid_clean.isdigit():
        raise RuntimeError("El usuario seleccionado no tiene un ID de Aryve válido.")

    puesto_nom = str(puesto or "").strip().upper()
    clasificadores_cfg = puesto_cfg.get("clasificadores") or {}
    if not isinstance(clasificadores_cfg, dict) or not clasificadores_cfg:
        raise RuntimeError(f"El puesto '{puesto_nom}' no tiene clasificadores configurados en Firestore.")

    await on_progress(20, f"Cargando usuario #{uid_clean} en Aryve (HTTP)...")
    async with AryveHttpSession(aryve_user, aryve_pass) as api:
        uid_int = int(uid_clean)
        usuario, niveles, grupos, cls_actuales, cls_nuevos = await asyncio.gather(
            api.post_json("base/kontrol/usuarios/id/", {"id": uid_int}),
            api.get_json(f"kontrol/usuarios/niveles/{_enc({'idUsuario': uid_int})}"),
            api.get_json(f"base/kontrol/GruposUsuario/Get/GetGroupsDetailsUser/{_enc({'idUsuario': uid_int})}"),
            api.get_json(f"base/kontrol/catalogoClasificador/Get/GetAllObject/{_enc({'claveEntidad': 'usuarios', 'idEntidad': uid_int})}"),
            _construir_clasificadores_payload(api, clasificadores_cfg),
        )

        if not isinstance(usuario, dict) or not usuario.get("ID"):
            raise RuntimeError(f"No se encontró el usuario #{uid_clean} en Aryve.")

        actuales_list = cls_actuales if isinstance(cls_actuales, list) else []
        existentes = {
            (int(c.get("IdTipoClasificador") or 0), int(c.get("IdClasificador") or 0))
            for c in actuales_list
            if isinstance(c, dict)
        }
        combinados = list(actuales_list)
        nuevos_items: list[dict[str, Any]] = []
        agregados = 0
        for item in cls_nuevos:
            clave_par = (int(item["IdTipoClasificador"]), int(item["IdClasificador"]))
            if clave_par not in existentes:
                existentes.add(clave_par)
                item["IdEntidad"] = uid_int
                combinados.append(item)
                nuevos_items.append(item)
                agregados += 1

        if agregados == 0 and len(actuales_list) > 0:
            return {
                "id_aryve": uid_clean,
                "puesto": puesto_nom,
                "clasificadores_asignados": len(actuales_list),
                "modo": "http",
            }
        if len(combinados) == 0:
            raise RuntimeError(
                f"Ninguno de los clasificadores del puesto existe disponible en Aryve para #{uid_clean}."
            )

        # Allow-list mínima para no exceder el límite de tamaño del cuerpo HTTP en ASP.NET
        _FIELDS_KEEP = (
            "ID",
            "Bloqueado",
            "Clave",
            "Nombre",
            "Apellidos",
            "Email",
            "VigenciaInicio",
            "FechaInactivo",
            "VigenciaFin",
            "InicioOperaciones",
            "IdPosicion",
            "IdAreaOrganizacion",
            "IdTimeZone",
            "IdIdioma",
            "PaisTelefono",
            "IdPaisTelefono",
            "Telefono",
            "Estatus",
            "IdEstatus",
            "UsuarioGestor",
            "Version",
            "DashBoard",
        )
        usuario_base: dict[str, Any] = {
            k: usuario[k] for k in _FIELDS_KEEP if k in usuario and usuario[k] is not None
        }
        if isinstance(usuario.get("Estatus"), dict):
            usuario_base["Estatus"] = _slim(usuario.get("Estatus"))
        if isinstance(usuario.get("PaisTelefono"), dict):
            usuario_base["PaisTelefono"] = _slim(usuario.get("PaisTelefono"))
        usuario_base["Posicion"] = _slim(usuario.get("Posicion"))
        usuario_base["AreaOrganizacion"] = _slim(usuario.get("AreaOrganizacion"))
        usuario_base["TimeZone"] = _slim(usuario.get("TimeZone"))
        usuario_base["Idioma"] = _slim(usuario.get("Idioma"))
        usuario_base["Niveles"] = [
            _slim_nivel_item(n) for n in (niveles if isinstance(niveles, list) else []) if isinstance(n, dict)
        ]
        usuario_base["Delegados"] = []
        usuario_base["Grupos"] = [
            _slim_grupo_item(g) for g in (grupos if isinstance(grupos, list) else []) if isinstance(g, dict)
        ]

        # Primero intentar enviar la lista combinada slim si no supera un umbral seguro;
        # si Aryve rechaza por tamaño de cuerpo HTTP (400), guardar únicamente los nuevos en lotes.
        def _is_size_error(err: Exception) -> bool:
            msg = str(err).lower()
            return "tamaño permitido" in msg or "tamano permitido" in msg or "maxjsonlength" in msg

        enviado = False
        # ASP.NET limita MaxJsonDeserializerMembers (1000). Cada clasificador slim tiene ~7 campos,
        # por lo que lotes de 80 items (~560 miembros + cabecera usuario) quedan holgados bajo el límite.
        batch_size = 80
        if len(combinados) <= batch_size:
            payload_full = {
                **usuario_base,
                "Clasificadores": [_slim_clasificador_item(c) for c in combinados if isinstance(c, dict)],
            }
            await on_progress(85, f"Guardando {len(combinados)} clasificadores en Aryve (HTTP)...")
            try:
                await api.put_json("base/kontrol/usuarios/save", payload_full)
                enviado = True
            except Exception as exc:
                if not _is_size_error(exc) or not nuevos_items:
                    raise
                print(
                    f"[AsignarClasificadores] Payload completo excedió tamaño ({len(combinados)} items); "
                    f"reintentando con {len(nuevos_items)} nuevos en lotes de {batch_size}."
                )

        if not enviado:
            # Enviar únicamente los clasificadores nuevos (Estado: 1, ID: -1) en lotes pequeños
            # manteniendo Niveles/Grupos actuales para evitar sobrescribirlos.
            total_lotes = (len(nuevos_items) + batch_size - 1) // batch_size
            version_actual = usuario_base.get("Version")
            for idx in range(total_lotes):
                lote = nuevos_items[idx * batch_size : (idx + 1) * batch_size]
                pct = 60 + int(((idx + 1) / max(1, total_lotes)) * 35)
                await on_progress(
                    pct,
                    f"Guardando lote {idx + 1}/{total_lotes} ({len(lote)} nuevos) en Aryve...",
                )
                payload_lote = {
                    **usuario_base,
                    "Clasificadores": [_slim_clasificador_item(c) for c in lote],
                }
                if version_actual is not None:
                    payload_lote["Version"] = version_actual
                resp = await api.put_json("base/kontrol/usuarios/save", payload_lote)
                if isinstance(resp, dict) and resp.get("Version") is not None:
                    version_actual = resp.get("Version")
                else:
                    # EnKontrol puede no devolver Version en el PUT; evitar conflicto optimista en siguiente lote
                    version_actual = None

        return {
            "id_aryve": uid_clean,
            "puesto": puesto_nom,
            "clasificadores_asignados": len(combinados),
            "modo": "http",
        }


_POS_CLAVE_ID_CACHE: dict[str, int] = {}
_POS_CLAVE_ID_CACHE_TS: float = 0.0
_POS_PADRES_CACHE: list[dict[str, Any]] = []
_POS_PADRES_CACHE_TS: float = 0.0


def _extraer_lista_aryve(raw: Any) -> list[dict[str, Any]]:
    if isinstance(raw, list):
        return [x for x in raw if isinstance(x, dict)]
    if isinstance(raw, dict):
        for k in ("Data", "data", "Items", "items"):
            val = raw.get(k)
            if isinstance(val, list):
                return [x for x in val if isinstance(x, dict)]
    return []


async def obtener_detalle_posicion_http(
    clave_posicion: str = "",
    id_posicion: int | None = None,
    aryve_user: str = "",
    aryve_pass: str = "",
) -> dict[str, Any]:
    """Consulta en Aryve la posición actual (incluyendo Padre) y la lista de Padres válidos (con caché rápida)."""
    global _POS_CLAVE_ID_CACHE_TS, _POS_PADRES_CACHE, _POS_PADRES_CACHE_TS
    clave_clean = str(clave_posicion or "").strip().upper()
    ahora = time.monotonic()

    async with AryveHttpSession(aryve_user=aryve_user, aryve_pass=aryve_pass) as api:
        id_pos = int(id_posicion or 0)
        if id_pos <= 0:
            if not clave_clean:
                raise RuntimeError("Se requiere clave o id de posición.")
            if (ahora - _POS_CLAVE_ID_CACHE_TS) < 300.0 and clave_clean in _POS_CLAVE_ID_CACHE:
                id_pos = _POS_CLAVE_ID_CACHE[clave_clean]
            else:
                todas_raw = await api.get_json(
                    f"base/kontrol/Posiciones/Get/GetAllEstatusPosiciones/{_enc({'Usuarios': 1})}"
                )
                todas = _extraer_lista_aryve(todas_raw)
                nuevo_mapa: dict[str, int] = {}
                for item in todas:
                    cve = str(item.get("Clave") or "").strip().upper()
                    iid = int(item.get("ID") or 0)
                    if cve and iid > 0:
                        nuevo_mapa[cve] = iid
                if nuevo_mapa:
                    _POS_CLAVE_ID_CACHE.clear()
                    _POS_CLAVE_ID_CACHE.update(nuevo_mapa)
                    _POS_CLAVE_ID_CACHE_TS = time.monotonic()
                id_pos = _POS_CLAVE_ID_CACHE.get(clave_clean, 0)
            if id_pos <= 0:
                raise RuntimeError(f"No se encontró la posición {clave_clean} en Aryve.")

        necesita_padres = (ahora - _POS_PADRES_CACHE_TS) >= 180.0 or not _POS_PADRES_CACHE
        if necesita_padres:
            pos_raw, padres_raw = await asyncio.gather(
                api.post_json("base/kontrol/posiciones/id", {"id": id_pos}),
                api.get_json(
                    f"base/kontrol/Posiciones/Get/GetPosicionPadre/{_enc({'activos': 1, 'IdPosicion': 0})}"
                ),
            )
            padres_list = _extraer_lista_aryve(padres_raw)
            padres_tmp: list[dict[str, Any]] = []
            for p in padres_list:
                pid = p.get("ID")
                if not pid:
                    continue
                cat = p.get("Categoria") if isinstance(p.get("Categoria"), dict) else {}
                padres_tmp.append(
                    {
                        "id": int(pid),
                        "clave": str(p.get("Clave") or "").strip(),
                        "nombre": str(p.get("Nombre") or "").strip(),
                        "categoria": str(cat.get("Nombre") or "").strip(),
                    }
                )
            padres_tmp.sort(key=lambda x: (x["clave"], x["nombre"]))
            if padres_tmp:
                _POS_PADRES_CACHE = padres_tmp
                _POS_PADRES_CACHE_TS = time.monotonic()
        else:
            pos_raw = await api.post_json("base/kontrol/posiciones/id", {"id": id_pos})

        pos_data = pos_raw if isinstance(pos_raw, dict) else {}
        if not pos_data or not pos_data.get("ID"):
            raise RuntimeError(f"Aryve no devolvió el detalle de la posición #{id_pos}.")

        padre_obj = pos_data.get("Padre") if isinstance(pos_data.get("Padre"), dict) else None
        id_padre = pos_data.get("IdPadre")
        if id_padre is None and padre_obj:
            id_padre = padre_obj.get("ID")

        padres_out = [p for p in _POS_PADRES_CACHE if p["id"] != id_pos]

        cat_pos = pos_data.get("Categoria") if isinstance(pos_data.get("Categoria"), dict) else {}
        est_pos = pos_data.get("Estatus") if isinstance(pos_data.get("Estatus"), dict) else {}

        return {
            "id_posicion": int(pos_data["ID"]),
            "clave": str(pos_data.get("Clave") or clave_clean).strip(),
            "nombre": str(pos_data.get("Nombre") or "").strip(),
            "id_padre": int(id_padre) if id_padre else None,
            "padre_clave": str((padre_obj or {}).get("Clave") or "").strip(),
            "padre_nombre": str((padre_obj or {}).get("Nombre") or "").strip(),
            "categoria": str(cat_pos.get("Nombre") or "").strip(),
            "estatus": str(est_pos.get("Nombre") or "").strip(),
            "padres_disponibles": padres_out,
        }


async def actualizar_padre_posicion_http(
    id_posicion: int,
    id_padre: int | None,
    aryve_user: str = "",
    aryve_pass: str = "",
) -> dict[str, Any]:
    """Actualiza el Padre de una posición existente en Aryve preservando Version, Categoria y Estatus."""
    id_pos = int(id_posicion or 0)
    if id_pos <= 0:
        raise RuntimeError("id_posicion inválido.")

    async with AryveHttpSession(aryve_user=aryve_user, aryve_pass=aryve_pass) as api:
        pos_raw = await api.post_json("base/kontrol/posiciones/id", {"id": id_pos})
        pos_data = dict(pos_raw) if isinstance(pos_raw, dict) else {}
        if not pos_data or not pos_data.get("ID"):
            raise RuntimeError(f"No se pudo cargar la posición #{id_pos} en Aryve.")

        padre_payload: dict[str, Any] | None = None
        id_padre_final: int | None = int(id_padre) if id_padre else None
        if id_padre_final and id_padre_final > 0:
            padres_raw = await api.get_json(
                f"base/kontrol/Posiciones/Get/GetPosicionPadre/{_enc({'activos': 1, 'IdPosicion': id_pos})}"
            )
            padres_list = _extraer_lista_aryve(padres_raw)
            match = next((p for p in padres_list if int(p.get("ID") or 0) == id_padre_final), None)
            if not match:
                raise RuntimeError(f"El padre #{id_padre_final} no es válido para esta posición.")
            padre_payload = _slim(match)
        else:
            id_padre_final = None

        cat_obj = pos_data.get("Categoria") if isinstance(pos_data.get("Categoria"), dict) else None
        est_obj = pos_data.get("Estatus") if isinstance(pos_data.get("Estatus"), dict) else None

        payload = {
            "ID": id_pos,
            "Clave": str(pos_data.get("Clave") or "").strip(),
            "Nombre": str(pos_data.get("Nombre") or "").strip(),
            "Padre": padre_payload,
            "IdPadre": id_padre_final,
            "Categoria": _slim(cat_obj),
            "IdCategoria": pos_data.get("IdCategoria") or (cat_obj.get("ID") if cat_obj else None),
            "Estatus": _slim(est_obj),
            "IdEstatus": pos_data.get("IdEstatus") or (est_obj.get("ID") if est_obj else None),
            "Version": pos_data.get("Version"),
        }
        await api.put_json("base/kontrol/posiciones/save", payload)

        return {
            "ok": True,
            "id_posicion": id_pos,
            "clave": str(pos_data.get("Clave") or "").strip(),
            "nombre": str(pos_data.get("Nombre") or "").strip(),
            "id_padre": id_padre_final,
            "padre_clave": str((padre_payload or {}).get("Clave") or "").strip(),
            "padre_nombre": str((padre_payload or {}).get("Nombre") or "").strip(),
        }
