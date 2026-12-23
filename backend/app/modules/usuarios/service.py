import asyncio
import json
import re
import time
from pathlib import Path
from typing import Any
import httpx

from app.core.aryve_client import get_aryve_credentials
from app.core.firebase_client import FirebaseClient, sanitizar_doc_id
from app.core.sqlite_store import get_sqlite_conn, init_sqlite_schema
from app.modules.usuarios.schemas import (
    PosicionCreateRequest,
    PosicionOut,
    PosicionesListResponse,
    SyncAryveResponse,
    UsuarioCreateRequest,
    UsuarioOut,
    UsuarioUpdateRequest,
)

COLECCION_POSICIONES = "POSICIONES"
COLECCION_USUARIOS = "USUARIOS"

# Directorio local de caché fuera de app/ (evita quemar lecturas gratuitas de Firestore)
DATA_USUARIOS_DIR = Path(__file__).resolve().parents[3] / "data" / "usuarios"
CACHE_POSICIONES_FILE = DATA_USUARIOS_DIR / "posiciones_cache.json"
CACHE_USUARIOS_FILE = DATA_USUARIOS_DIR / "usuarios_cache.json"

# Caché O(1) en RAM (TTL 6 horas; se invalida al crear/editar/sincronizar)
_cache_posiciones: dict[str, PosicionOut] = {}
_cache_max_numero: int = 0
_cache_posiciones_ts: float = 0.0
_cache_usuarios: list[UsuarioOut] = []
_cache_usuarios_ts: float = 0.0
_last_sync_aryve_ts: float = 0.0
_last_sync_aryve_res: SyncAryveResponse | None = None
_last_recalc_pos_ts: float = 0.0
_CACHE_TTL_SECONDS = 60.0 * 60 * 6
_COOLDOWN_SYNC_SECONDS = 60.0
_COOLDOWN_RECALC_SECONDS = 30.0


def _leer_json_cache(path: Path) -> Any:
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None


def _escribir_json_cache(path: Path, data: Any) -> None:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    except Exception:
        pass


def _extraer_num_pos(clave: str) -> int:
    match = re.search(r"POS-(\d+)", str(clave or "").upper())
    return int(match.group(1)) if match else 0


def _calcular_claves_pos(posiciones: list[PosicionOut], meta_max: int = 0) -> tuple[str, str]:
    max_num = meta_max
    for pos in posiciones:
        max_num = max(max_num, _extraer_num_pos(pos.clave))
    if max_num <= 0:
        return "POS-1000", "POS-1001"
    return f"POS-{max_num:04d}", f"POS-{max_num + 1:04d}"


async def listar_posiciones(forzar: bool = False) -> PosicionesListResponse:
    global _cache_posiciones, _cache_max_numero, _cache_posiciones_ts
    ahora = time.time()

    if not forzar and _cache_posiciones and (ahora - _cache_posiciones_ts) < _CACHE_TTL_SECONDS:
        lista = sorted(_cache_posiciones.values(), key=lambda p: p.clave)
        ultima, siguiente = _calcular_claves_pos(lista, _cache_max_numero)
        return PosicionesListResponse(
            posiciones=lista,
            ultima_clave=ultima,
            siguiente_clave=siguiente,
        )

    # Si no se fuerza y existe caché en disco, usarlo sin gastar cuota de Firestore
    if not forzar and not _cache_posiciones:
        disco = _leer_json_cache(CACHE_POSICIONES_FILE)
        if isinstance(disco, dict) and disco.get("posiciones"):
            lista_d = [PosicionOut(**p) for p in disco["posiciones"]]
            _cache_posiciones = {p.clave: p for p in lista_d}
            _cache_max_numero = int(disco.get("max_numero") or 0)
            _cache_posiciones_ts = ahora
            ultima, siguiente = _calcular_claves_pos(lista_d, _cache_max_numero)
            return PosicionesListResponse(
                posiciones=sorted(lista_d, key=lambda p: p.clave),
                ultima_clave=ultima,
                siguiente_clave=siguiente,
            )

    def _fetch() -> tuple[list[PosicionOut], int]:
        db = FirebaseClient.get_db()
        if db is None:
            return [], 0
        resultados: list[PosicionOut] = []
        meta_max = 0
        try:
            for doc in db.collection(COLECCION_POSICIONES).stream(timeout=10.0):
                d: dict[str, Any] = doc.to_dict() or {}
                if doc.id == "META_CONSECUTIVO":
                    meta_max = max(
                        int(d.get("max_numero") or 0),
                        _extraer_num_pos(str(d.get("ultima_clave") or "")),
                    )
                    continue
                clave = str(
                    d.get("clave_posicion_cloud")
                    or d.get("clave")
                    or d.get("codigo")
                    or doc.id
                ).strip().upper()
                nombre = str(d.get("nombre") or doc.id).strip().upper()
                resultados.append(
                    PosicionOut(
                        clave=clave,
                        nombre=nombre,
                        padre=str(d.get("padre") or "").strip().upper(),
                        estatus=str(d.get("estatus") or "ACTIVO").strip().upper(),
                        area=str(d.get("area_organizacion") or d.get("area") or "").strip(),
                    )
                )
        except Exception as exc:
            FirebaseClient.mark_quota_exceeded(exc)
            print(f"[Posiciones] Aviso leyendo Firestore (usando caché si existe): {exc}")
            return [], 0
        FirebaseClient.clear_quota_exceeded()
        return resultados, meta_max

    lista, meta_max = await asyncio.to_thread(_fetch)
    if lista:
        _cache_posiciones = {p.clave: p for p in lista}
        _cache_max_numero = meta_max
        _cache_posiciones_ts = time.time()
        _escribir_json_cache(
            CACHE_POSICIONES_FILE,
            {"max_numero": meta_max, "posiciones": [p.model_dump() for p in lista]},
        )
    elif _cache_posiciones:
        lista = list(_cache_posiciones.values())
        meta_max = _cache_max_numero
    else:
        disco = _leer_json_cache(CACHE_POSICIONES_FILE)
        if isinstance(disco, dict) and disco.get("posiciones"):
            lista = [PosicionOut(**p) for p in disco["posiciones"]]
            meta_max = int(disco.get("max_numero") or 0)

    lista_ordenada = sorted(lista, key=lambda p: p.clave)
    ultima, siguiente = _calcular_claves_pos(lista_ordenada, meta_max)
    return PosicionesListResponse(
        posiciones=lista_ordenada,
        ultima_clave=ultima,
        siguiente_clave=siguiente,
    )


async def crear_posicion(data: PosicionCreateRequest) -> PosicionOut:
    global _cache_max_numero, _cache_posiciones_ts
    clave_clean = data.clave.strip().upper()
    nombre_clean = data.nombre.strip().upper()
    padre_clean = data.padre.strip().upper()
    estatus_clean = data.estatus.strip().upper() or "ACTIVO"
    num_pos = _extraer_num_pos(clave_clean)

    posicion = PosicionOut(
        clave=clave_clean,
        nombre=nombre_clean,
        padre=padre_clean,
        estatus=estatus_clean,
    )

    if not data.solo_local:
        ahora = time.strftime("%Y-%m-%d %H:%M:%S")
        doc_payload = {
            "clave_posicion_cloud": clave_clean,
            "clave": clave_clean,
            "nombre": nombre_clean,
            "padre": padre_clean,
            "estatus": estatus_clean,
            "actualizado_en": ahora,
        }

        def _save() -> None:
            try:
                db = FirebaseClient.get_db()
                if db is None:
                    return
                col = db.collection(COLECCION_POSICIONES)
                col.document(sanitizar_doc_id(nombre_clean)).set(doc_payload, merge=True)
                if num_pos > _cache_max_numero:
                    col.document("META_CONSECUTIVO").set(
                        {
                            "ultima_clave": clave_clean,
                            "max_numero": num_pos,
                            "ultima_posicion_nombre": nombre_clean,
                            "actualizado_en": ahora,
                        },
                        merge=True,
                    )
            except Exception as exc:
                FirebaseClient.mark_quota_exceeded(exc)
                print(f"[Posiciones] Aviso guardando en Firestore (posible 429): {exc}")

        await asyncio.to_thread(_save)

    _cache_posiciones[clave_clean] = posicion
    _cache_max_numero = max(_cache_max_numero, num_pos)
    _cache_posiciones_ts = time.time()
    _escribir_json_cache(
        CACHE_POSICIONES_FILE,
        {"max_numero": _cache_max_numero, "posiciones": [p.model_dump() for p in _cache_posiciones.values()]},
    )
    return posicion


async def obtener_siguiente_consecutivo_rapido() -> dict[str, str]:
    """Lee SOLO 1 documento (POSICIONES/META_CONSECUTIVO) para sincronizar consecutivo entre usuarios."""
    global _cache_max_numero

    def _read_meta() -> int:
        try:
            db = FirebaseClient.get_db()
            if db is None:
                return 0
            snap = db.collection(COLECCION_POSICIONES).document("META_CONSECUTIVO").get(timeout=6.0)
            FirebaseClient.clear_quota_exceeded()
            if snap.exists:
                d = snap.to_dict() or {}
                return max(
                    int(d.get("max_numero") or 0),
                    _extraer_num_pos(str(d.get("ultima_clave") or "")),
                )
        except Exception as exc:
            FirebaseClient.mark_quota_exceeded(exc)
        return 0

    meta_num = await asyncio.to_thread(_read_meta)
    if meta_num > _cache_max_numero:
        _cache_max_numero = meta_num
        if _cache_posiciones:
            _escribir_json_cache(
                CACHE_POSICIONES_FILE,
                {
                    "max_numero": _cache_max_numero,
                    "posiciones": [p.model_dump() for p in _cache_posiciones.values()],
                },
            )

    lista = list(_cache_posiciones.values())
    ultima, siguiente = _calcular_claves_pos(lista, _cache_max_numero)
    return {"ultima_clave": ultima, "siguiente_clave": siguiente}


def _upsert_usuarios_sqlite(registros: list[tuple[str, dict[str, Any]]]) -> int:
    init_sqlite_schema()
    rows = [
        (
            doc_id,
            str(p.get("id_aryve") or ""),
            str(p.get("clave") or ""),
            str(p.get("nombres") or ""),
            str(p.get("apellidos") or ""),
            str(p.get("correo_clave") or doc_id),
            str(p.get("posicion") or ""),
            str(p.get("posicion_clave") or ""),
            str(p.get("area") or ""),
            str(p.get("telefono") or ""),
            str(p.get("vigencia_fin") or ""),
            str(p.get("estatus") or "ACTIVO"),
            str(p.get("entorno") or "PROD"),
            1 if (
                str(p.get("estatus") or "").strip().lower() not in ("inactivo", "inactivos", "baja")
                if str(p.get("estatus") or "").strip()
                else p.get("activo", True)
            ) else 0,
            str(p.get("actualizado_en") or ""),
        )
        for doc_id, p in registros
    ]
    with get_sqlite_conn() as conn:
        # Eliminar filas duplicadas previas con mismo id_aryve pero distinto id (ej. id numérico legado)
        pares_con_aryve = [(doc_id, str(p.get("id_aryve") or "").strip()) for doc_id, p in registros if str(p.get("id_aryve") or "").strip()]
        if pares_con_aryve:
            conn.executemany(
                "DELETE FROM usuarios WHERE id_aryve = ? AND id != ?",
                [(id_ary, doc_id) for doc_id, id_ary in pares_con_aryve],
            )
        conn.executemany(
            """
            INSERT INTO usuarios (
                id, id_aryve, clave, nombres, apellidos, correo_clave,
                posicion, posicion_clave, area, telefono, vigencia_fin,
                estatus, entorno, activo, actualizado_en
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET
                id_aryve=excluded.id_aryve,
                clave=excluded.clave,
                nombres=excluded.nombres,
                apellidos=excluded.apellidos,
                correo_clave=excluded.correo_clave,
                posicion=excluded.posicion,
                posicion_clave=excluded.posicion_clave,
                area=excluded.area,
                telefono=excluded.telefono,
                vigencia_fin=excluded.vigencia_fin,
                estatus=excluded.estatus,
                entorno=excluded.entorno,
                activo=excluded.activo,
                actualizado_en=excluded.actualizado_en;
            """,
            rows,
        )
        conn.commit()
    return len(rows)


def _leer_usuarios_sqlite() -> list[UsuarioOut]:
    init_sqlite_schema()
    with get_sqlite_conn() as conn:
        rows = conn.execute("SELECT * FROM usuarios").fetchall()
    por_clave: dict[str, UsuarioOut] = {}
    sin_aryve: list[UsuarioOut] = []
    for r in rows:
        item = UsuarioOut(
            id=r["id"],
            id_aryve=r["id_aryve"],
            clave=r["clave"],
            nombres=r["nombres"],
            apellidos=r["apellidos"],
            correo_clave=r["correo_clave"],
            posicion=r["posicion"],
            posicion_clave=r["posicion_clave"],
            area=r["area"],
            telefono=r["telefono"],
            vigencia_fin=r["vigencia_fin"],
            entorno=r["entorno"],
            activo=bool(r["activo"]),
            actualizado_en=r["actualizado_en"],
        )
        key = str(item.id_aryve or "").strip()
        if not key:
            sin_aryve.append(item)
            continue
        prev = por_clave.get(key)
        if prev is None:
            por_clave[key] = item
        else:
            # Preferir el registro con correo/clave real (no numérico) o más reciente
            prev_score = (0 if prev.id.isdigit() else 1, prev.actualizado_en or "")
            curr_score = (0 if item.id.isdigit() else 1, item.actualizado_en or "")
            if curr_score >= prev_score:
                por_clave[key] = item

    salida = list(por_clave.values()) + sin_aryve
    salida.sort(key=lambda u: (0, int(u.id_aryve)) if u.id_aryve.isdigit() else (1, u.id_aryve))
    return salida


async def listar_usuarios(forzar: bool = False) -> list[UsuarioOut]:
    """Lee usuarios desde SQLite WAL (0 lecturas a Firestore). Si está vacío, migra 1 vez."""
    global _cache_usuarios, _cache_usuarios_ts

    if not forzar and _cache_usuarios:
        return _cache_usuarios

    lista_sql = await asyncio.to_thread(_leer_usuarios_sqlite)
    if lista_sql and not forzar:
        _cache_usuarios = lista_sql
        _cache_usuarios_ts = time.time()
        return lista_sql

    # Si SQLite aún está vacío, intentar sembrar desde caché JSON local o 1 sola vez desde Firestore
    disco = _leer_json_cache(CACHE_USUARIOS_FILE)
    if isinstance(disco, list) and disco:
        pares = [(str(u.get("id") or u.get("correo_clave")), u) for u in disco if u]
        await asyncio.to_thread(_upsert_usuarios_sqlite, pares)
        lista_sql = await asyncio.to_thread(_leer_usuarios_sqlite)
        _cache_usuarios = lista_sql
        return lista_sql

    def _fetch_firestore_once() -> list[tuple[str, dict[str, Any]]]:
        db = FirebaseClient.get_db()
        if db is None:
            return []
        pares: list[tuple[str, dict[str, Any]]] = []
        try:
            for doc in db.collection(COLECCION_USUARIOS).stream(timeout=10.0):
                d = doc.to_dict() or {}
                estatus_str = str(d.get("estatus") or "").strip().lower()
                if estatus_str:
                    activo = estatus_str not in ("inactivo", "inactivos", "baja", "false", "0")
                else:
                    activo = bool(d.get("activo", True))
                pares.append(
                    (
                        doc.id,
                        {
                            "id_aryve": str(d.get("id_aryve") or d.get("id") or doc.id).strip(),
                            "clave": str(d.get("clave") or "").strip(),
                            "nombres": str(d.get("nombres") or d.get("nombre") or "").strip(),
                            "apellidos": str(d.get("apellidos") or "").strip(),
                            "correo_clave": str(
                                d.get("email") or d.get("correo_clave") or d.get("correo") or doc.id
                            ).strip(),
                            "posicion": str(d.get("puesto") or d.get("posicion") or "").strip(),
                            "posicion_clave": str(
                                d.get("clave_posicion") or d.get("posicion_clave") or ""
                            ).strip(),
                            "area": str(d.get("area_organizacion") or d.get("area") or "").strip(),
                            "telefono": str(d.get("telefono") or "").strip(),
                            "vigencia_fin": str(d.get("vigencia_fin") or "").strip(),
                            "entorno": str(d.get("entorno") or "PROD"),
                            "activo": activo,
                            "actualizado_en": str(
                                d.get("actualizado_en") or d.get("fecha_sincronizacion") or ""
                            ),
                        },
                    )
                )
        except Exception as exc:
            print(f"[Usuarios] Aviso migrando desde Firestore a SQLite: {exc}")
            return []
        return pares

    pares = await asyncio.to_thread(_fetch_firestore_once)
    if pares:
        await asyncio.to_thread(_upsert_usuarios_sqlite, pares)
        lista_sql = await asyncio.to_thread(_leer_usuarios_sqlite)
        _cache_usuarios = lista_sql
        _cache_usuarios_ts = time.time()
        return lista_sql

    return lista_sql


async def crear_usuario(
    data: UsuarioCreateRequest,
    extra: dict[str, Any] | None = None,
) -> UsuarioOut:
    global _cache_usuarios, _cache_usuarios_ts
    extra = extra or {}
    correo_clean = str(extra.get("correo_clave") or data.correo_clave).strip().lower()
    id_aryve = str(extra.get("id_aryve") or "").strip()
    doc_id = sanitizar_doc_id(id_aryve or correo_clean)
    entorno = "PROD" if data.guardar_produccion else "DEV"
    ahora = time.strftime("%Y-%m-%d %H:%M:%S")
    clave = str(extra.get("clave") or correo_clean).strip()

    payload = {
        "id_aryve": id_aryve,
        "clave": clave,
        "nombres": data.nombres.strip().upper(),
        "apellidos": data.apellidos.strip().upper(),
        "correo_clave": correo_clean,
        "posicion": data.posicion.strip().upper(),
        "posicion_clave": str(extra.get("posicion_clave") or "").strip(),
        "area": str(extra.get("area") or "").strip().upper(),
        "telefono": str(extra.get("telefono") or "").strip(),
        "vigencia_fin": str(extra.get("vigencia_fin") or "").strip(),
        "estatus": "Activo",
        "entorno": entorno,
        "activo": True,
        "actualizado_en": ahora,
    }

    await asyncio.to_thread(_upsert_usuarios_sqlite, [(doc_id, payload)])

    def _save_firestore_one() -> None:
        try:
            db = FirebaseClient.get_db()
            if db is None:
                return
            db.collection(COLECCION_USUARIOS).document(doc_id).set(payload, merge=True)
        except Exception as exc:
            FirebaseClient.mark_quota_exceeded(exc)
            print(f"[Usuarios] Aviso guardando 1 usuario en Firestore: {exc}")

    await asyncio.to_thread(_save_firestore_one)

    _cache_usuarios_ts = time.time()
    nuevo = UsuarioOut(id=doc_id, **payload)
    _cache_usuarios = [
        nuevo,
        *[u for u in _cache_usuarios if u.id != doc_id and u.correo_clave.lower() != correo_clean],
    ]
    return nuevo


async def actualizar_usuario(uid: str, data: UsuarioUpdateRequest) -> UsuarioOut | None:
    global _cache_usuarios
    doc_id = sanitizar_doc_id(uid)
    ahora = time.strftime("%Y-%m-%d %H:%M:%S")

    def _update_sqlite() -> UsuarioOut | None:
        init_sqlite_schema()
        with get_sqlite_conn() as conn:
            row = conn.execute("SELECT * FROM usuarios WHERE id = ?", (doc_id,)).fetchone()
            if not row:
                return None
            nombres = data.nombres.strip().upper() if data.nombres is not None else row["nombres"]
            apellidos = data.apellidos.strip().upper() if data.apellidos is not None else row["apellidos"]
            posicion = data.posicion.strip().upper() if data.posicion is not None else row["posicion"]
            entorno = (
                ("PROD" if data.guardar_produccion else "DEV")
                if data.guardar_produccion is not None
                else row["entorno"]
            )
            activo = (1 if data.activo else 0) if data.activo is not None else row["activo"]
            conn.execute(
                """
                UPDATE usuarios
                SET nombres=?, apellidos=?, posicion=?, entorno=?, activo=?, actualizado_en=?
                WHERE id=?
                """,
                (nombres, apellidos, posicion, entorno, activo, ahora, doc_id),
            )
            conn.commit()
            return UsuarioOut(
                id=doc_id,
                id_aryve=row["id_aryve"],
                clave=row["clave"],
                nombres=nombres,
                apellidos=apellidos,
                correo_clave=row["correo_clave"],
                posicion=posicion,
                posicion_clave=row["posicion_clave"],
                area=row["area"],
                telefono=row["telefono"],
                vigencia_fin=row["vigencia_fin"],
                entorno=entorno,
                activo=bool(activo),
                actualizado_en=ahora,
            )

    updated = await asyncio.to_thread(_update_sqlite)
    if updated is not None:
        _cache_usuarios = [updated if u.id == doc_id else u for u in _cache_usuarios]
    return updated


async def sincronizar_usuarios_aryve() -> SyncAryveResponse:
    """Consulta usuarios en vivo desde Aryve (EK10) y los guarda en SQLite WAL (0 cuota Firestore)."""
    global _cache_usuarios, _cache_usuarios_ts, _last_sync_aryve_ts, _last_sync_aryve_res
    ahora_ts = time.time()
    if _last_sync_aryve_res and (ahora_ts - _last_sync_aryve_ts) < _COOLDOWN_SYNC_SECONDS:
        return _last_sync_aryve_res

    user, pwd = get_aryve_credentials()
    if not user or not pwd:
        raise RuntimeError("No hay credenciales EK10_USER / EK10_PASS configuradas en .env.")

    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
        "Referer": "https://suite.ekloud.net:1445/Aryve/",
    }

    async with httpx.AsyncClient(verify=False, timeout=25.0, follow_redirects=True) as client:
        login_res = await client.post(
            "https://suite.ekloud.net:1445/Aryve/kontrol/login/validate",
            data={"username": user, "password": pwd, "returnUrl": "", "msj": ""},
            headers=headers,
        )
        if login_res.status_code != 200 or ".AspNet.ApplicationCookie" not in client.cookies:
            raise RuntimeError(f"Error autenticando en Aryve (HTTP {login_res.status_code}).")

        api_res = await client.post(
            "https://suite.ekloud.net:1445/Aryve/base/kontrol/usuarios/GetBP/GetUsuario",
            json={"parametros": {"IdGrupo": -2}},
            headers=headers,
        )
        if api_res.status_code != 200:
            raise RuntimeError(f"Error consultando usuarios en Aryve (HTTP {api_res.status_code}).")

        raw_users = api_res.json()
        if not isinstance(raw_users, list):
            raise RuntimeError("Respuesta inválida de la API de Aryve.")

    ahora = time.strftime("%Y-%m-%d %H:%M:%S")
    registros: list[tuple[str, dict[str, Any]]] = []

    for u in raw_users:
        uid_raw = str(u.get("ID") or "").strip()
        clave = str(u.get("Clave") or "").strip()
        email = str(u.get("Email") or "").strip().lower()
        doc_key = email or clave.lower() or uid_raw
        if not doc_key:
            continue

        pos_obj = u.get("Posicion")
        pos_nom = str(pos_obj.get("Nombre") or "").strip().upper() if isinstance(pos_obj, dict) else ""
        pos_clave = str(pos_obj.get("Clave") or "").strip().upper() if isinstance(pos_obj, dict) else ""
        area_obj = u.get("AreaOrganizacion")
        area_nom = str(area_obj.get("Nombre") or "").strip().upper() if isinstance(area_obj, dict) else str(area_obj or "").strip().upper()
        est_obj = u.get("Estatus")
        est_nom = str(est_obj.get("Nombre") or "").strip().upper() if isinstance(est_obj, dict) else "ACTIVO"
        activo = not bool(u.get("Bloqueado", False)) and est_nom != "BAJA"

        doc_id = sanitizar_doc_id(doc_key)
        registros.append(
            (
                doc_id,
                {
                    "id_aryve": uid_raw,
                    "clave": clave,
                    "correo_clave": doc_key,
                    "nombres": str(u.get("Nombre") or "").strip().upper(),
                    "apellidos": str(u.get("Apellidos") or "").strip().upper(),
                    "posicion": pos_nom,
                    "posicion_clave": pos_clave,
                    "area": area_nom,
                    "telefono": str(u.get("Telefono") or "").strip(),
                    "vigencia_fin": str(u.get("VigenciaFin") or "").split("T")[0],
                    "estatus": est_nom,
                    "entorno": "PROD",
                    "activo": activo,
                    "actualizado_en": ahora,
                },
            )
        )

    total = await asyncio.to_thread(_upsert_usuarios_sqlite, registros)
    _cache_usuarios = await asyncio.to_thread(_leer_usuarios_sqlite)
    _cache_usuarios_ts = time.time()
    resp = SyncAryveResponse(ok=True, total_sincronizados=total, actualizado_en=ahora)
    _last_sync_aryve_ts = time.time()
    _last_sync_aryve_res = resp
    return resp


async def recalcular_posiciones_en_vivo() -> PosicionesListResponse:
    """
    Sincroniza en vivo con Aryve + Firestore (POSICIONES),
    registra posiciones nuevas y recalcula la última y siguiente clave POS-XXXX.
    Incluye cooldown de 30s para evitar consumo por múltiples clics seguidos.
    """
    global _cache_posiciones, _cache_max_numero, _cache_posiciones_ts, _last_recalc_pos_ts
    ahora_ts = time.time()
    if _cache_posiciones and (ahora_ts - _last_recalc_pos_ts) < _COOLDOWN_RECALC_SECONDS:
        return await listar_posiciones(forzar=False)

    # 1. Intentar traer usuarios/posiciones en vivo desde Aryve
    nuevas_posiciones_aryve: dict[str, dict[str, Any]] = {}
    aryve_max_num = 0
    user, pwd = get_aryve_credentials()
    if user and pwd:
        headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
            "Referer": "https://suite.ekloud.net:1445/Aryve/",
        }
        try:
            async with httpx.AsyncClient(verify=False, timeout=20.0, follow_redirects=True) as client:
                login_res = await client.post(
                    "https://suite.ekloud.net:1445/Aryve/kontrol/login/validate",
                    data={"username": user, "password": pwd, "returnUrl": "", "msj": ""},
                    headers=headers,
                )
                if login_res.status_code == 200 and ".AspNet.ApplicationCookie" in client.cookies:
                    api_res = await client.post(
                        "https://suite.ekloud.net:1445/Aryve/base/kontrol/usuarios/GetBP/GetUsuario",
                        json={"parametros": {"IdGrupo": -2}},
                        headers=headers,
                    )
                    if api_res.status_code == 200 and isinstance(api_res.json(), list):
                        ahora = time.strftime("%Y-%m-%d %H:%M:%S")
                        for u in api_res.json():
                            pos_obj = u.get("Posicion")
                            if not isinstance(pos_obj, dict):
                                continue
                            pos_nom = str(pos_obj.get("Nombre") or "").strip().upper()
                            pos_cve = str(pos_obj.get("Clave") or "").strip().upper()
                            if pos_cve:
                                aryve_max_num = max(aryve_max_num, _extraer_num_pos(pos_cve))
                            if pos_nom and pos_cve:
                                area_obj = u.get("AreaOrganizacion")
                                area_nom = (
                                    str(area_obj.get("Nombre") or "").strip().upper()
                                    if isinstance(area_obj, dict)
                                    else str(area_obj or "").strip().upper()
                                )
                                nuevas_posiciones_aryve[sanitizar_doc_id(pos_nom)] = {
                                    "clave_posicion_cloud": pos_cve,
                                    "clave": pos_cve,
                                    "nombre": pos_nom,
                                    "area_organizacion": area_nom,
                                    "fecha_sincronizacion": ahora,
                                }
        except Exception as exc:
            print(f"[RecalcularPosiciones] Aviso consultando Aryve en vivo: {exc}")

    # 2. Leer Firestore POSICIONES + USUARIOS y subir posiciones nuevas detectadas
    def _sync_firestore() -> int:
        db = FirebaseClient.get_db()
        if db is None:
            return aryve_max_num

        col_pos = db.collection(COLECCION_POSICIONES)
        existentes = {d.id for d in col_pos.stream(timeout=10.0)}
        faltantes = [
            (doc_id, data)
            for doc_id, data in nuevas_posiciones_aryve.items()
            if doc_id not in existentes
        ]
        if faltantes:
            for i in range(0, len(faltantes), 400):
                batch = db.batch()
                for doc_id, data in faltantes[i : i + 400]:
                    batch.set(col_pos.document(doc_id), data, merge=True)
                batch.commit()

        # Revisar también el caché local de USUARIOS sin leer 1,116 docs extra de Firestore
        max_u = aryve_max_num
        for u in _cache_usuarios:
            max_u = max(max_u, _extraer_num_pos(u.posicion_clave))
        return max_u

    max_detectado = await asyncio.to_thread(_sync_firestore)

    # 3. Forzar recarga fresca desde Firestore y actualizar META_CONSECUTIVO si subió
    _cache_posiciones_ts = 0.0
    _last_recalc_pos_ts = time.time()
    res = await listar_posiciones(forzar=True)
    max_total = max(max_detectado, _extraer_num_pos(res.ultima_clave))

    if max_total > _extraer_num_pos(res.ultima_clave):
        ultima_str = f"POS-{max_total:04d}"
        siguiente_str = f"POS-{max_total + 1:04d}"

        def _update_meta() -> None:
            db = FirebaseClient.get_db()
            if db is not None:
                db.collection(COLECCION_POSICIONES).document("META_CONSECUTIVO").set(
                    {
                        "ultima_clave": ultima_str,
                        "max_numero": max_total,
                        "actualizado_en": time.strftime("%Y-%m-%d %H:%M:%S"),
                    },
                    merge=True,
                )

        await asyncio.to_thread(_update_meta)
        _cache_max_numero = max_total
        return PosicionesListResponse(
            posiciones=res.posiciones,
            ultima_clave=ultima_str,
            siguiente_clave=siguiente_str,
        )

    return res
