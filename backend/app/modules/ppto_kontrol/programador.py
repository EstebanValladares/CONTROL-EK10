"""Programador de escaneos automáticos de PptoKontrol (SQLite + demonio en segundo plano)."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
import json
import threading
import time
from typing import Any

from app.core.sqlite_store import get_sqlite_conn
from app.modules.ppto_kontrol import kontrol_api
from app.modules.ppto_kontrol.service import escanear_ppto_kontrol_sync

_LOCK = threading.RLock()
_STOP_EVENT = threading.Event()
_DAEMON_THREAD: threading.Thread | None = None
_ACTIVE_RUN_THREAD: threading.Thread | None = None

_CONFIG_ID = 1
_DEFAULT_DIAS = [0, 1, 2, 3, 4]  # Lunes a Viernes (0=Lun .. 6=Dom)
_DEFAULT_HORAS = ["09:00", "18:00"]
PROGRAMADOR_PAUSADO = False  # Reactivado con pre-filtrado incremental vía API Kontrol


def _ahora_mx() -> datetime:
    """Hora local de México (UTC-6, sin horario de verano)."""
    return datetime.now(timezone.utc) - timedelta(hours=6)


def _ahora_mx_iso() -> str:
    return _ahora_mx().strftime("%Y-%m-%d %H:%M:%S")


def _init_table() -> None:
    with get_sqlite_conn() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS ppto_kontrol_programacion (
                id INTEGER PRIMARY KEY CHECK (id = 1),
                activo INTEGER NOT NULL DEFAULT 0,
                obras_json TEXT NOT NULL DEFAULT '[]',
                horas_json TEXT NOT NULL DEFAULT '["09:00","18:00"]',
                dias_json TEXT NOT NULL DEFAULT '[0,1,2,3,4]',
                ultima_ejecucion_clave TEXT NOT NULL DEFAULT '',
                estado_obras_json TEXT NOT NULL DEFAULT '{}',
                ejecucion_json TEXT NOT NULL DEFAULT '{}',
                actualizado_en TEXT NOT NULL DEFAULT ''
            );
            """
        )
        row = conn.execute(
            "SELECT id FROM ppto_kontrol_programacion WHERE id = ?",
            (_CONFIG_ID,),
        ).fetchone()
        if row is None:
            conn.execute(
                """
                INSERT INTO ppto_kontrol_programacion (
                    id, activo, obras_json, horas_json, dias_json,
                    ultima_ejecucion_clave, estado_obras_json, ejecucion_json, actualizado_en
                ) VALUES (?, 0, '[]', ?, ?, '', '{}', '{}', ?)
                """,
                (
                    _CONFIG_ID,
                    json.dumps(_DEFAULT_HORAS),
                    json.dumps(_DEFAULT_DIAS),
                    _ahora_mx_iso(),
                ),
            )
        conn.commit()


def _normalizar_horas(horas: list[str]) -> list[str]:
    validas: set[str] = set()
    for raw in horas or []:
        s = str(raw or "").strip()
        parts = s.split(":")
        if len(parts) != 2:
            continue
        try:
            hh = int(parts[0])
            mm = int(parts[1])
        except ValueError:
            continue
        if 0 <= hh <= 23 and 0 <= mm <= 59:
            validas.add(f"{hh:02d}:{mm:02d}")
    return sorted(validas)


def _normalizar_dias(dias: list[int]) -> list[int]:
    validos: set[int] = set()
    for d in dias or []:
        try:
            di = int(d)
        except (TypeError, ValueError):
            continue
        if 0 <= di <= 6:
            validos.add(di)
    return sorted(validos)


def _normalizar_obras(obras: list[dict[str, Any]]) -> list[dict[str, Any]]:
    vistas: set[str] = set()
    out: list[dict[str, Any]] = []
    for o in obras or []:
        if not isinstance(o, dict):
            continue
        clave = str(o.get("clave") or "").strip().upper()
        if not clave or clave in vistas:
            continue
        vistas.add(clave)
        item: dict[str, Any] = {
            "clave": clave,
            "nombre": str(o.get("nombre") or "").strip(),
        }
        if o.get("id_obra") is not None:
            try:
                item["id_obra"] = int(o["id_obra"])
            except (TypeError, ValueError):
                pass
        out.append(item)
    return out


def _leer_fila() -> dict[str, Any]:
    _init_table()
    with get_sqlite_conn() as conn:
        row = conn.execute(
            "SELECT * FROM ppto_kontrol_programacion WHERE id = ?",
            (_CONFIG_ID,),
        ).fetchone()
    if row is None:
        return {
            "activo": False,
            "obras": [],
            "horas": list(_DEFAULT_HORAS),
            "dias": list(_DEFAULT_DIAS),
            "ultima_ejecucion_clave": "",
            "estado_obras": {},
            "ejecucion": {},
            "actualizado_en": "",
        }
    return {
        "activo": bool(row["activo"]),
        "obras": json.loads(row["obras_json"] or "[]"),
        "horas": json.loads(row["horas_json"] or "[]"),
        "dias": json.loads(row["dias_json"] or "[]"),
        "ultima_ejecucion_clave": str(row["ultima_ejecucion_clave"] or ""),
        "estado_obras": json.loads(row["estado_obras_json"] or "{}"),
        "ejecucion": json.loads(row["ejecucion_json"] or "{}"),
        "actualizado_en": str(row["actualizado_en"] or ""),
    }


def _guardar_estado_parcial(
    *,
    ultima_ejecucion_clave: str | None = None,
    estado_obras: dict[str, Any] | None = None,
    ejecucion: dict[str, Any] | None = None,
) -> None:
    _init_table()
    sets: list[str] = []
    params: list[Any] = []
    if ultima_ejecucion_clave is not None:
        sets.append("ultima_ejecucion_clave = ?")
        params.append(ultima_ejecucion_clave)
    if estado_obras is not None:
        sets.append("estado_obras_json = ?")
        params.append(json.dumps(estado_obras, ensure_ascii=False))
    if ejecucion is not None:
        sets.append("ejecucion_json = ?")
        params.append(json.dumps(ejecucion, ensure_ascii=False))
    if not sets:
        return
    params.append(_CONFIG_ID)
    with get_sqlite_conn() as conn:
        conn.execute(
            f"UPDATE ppto_kontrol_programacion SET {', '.join(sets)} WHERE id = ?",
            params,
        )
        conn.commit()


def _calcular_proxima_ejecucion(activo: bool, horas: list[str], dias: list[int], obras: list[dict[str, Any]]) -> dict[str, Any] | None:
    if not activo or not horas or not dias or not obras:
        return None
    ahora = _ahora_mx()
    for offset in range(0, 8):
        dia_dt = ahora + timedelta(days=offset)
        if dia_dt.weekday() not in dias:
            continue
        for hhmm in sorted(horas):
            hh, mm = map(int, hhmm.split(":"))
            candidato = dia_dt.replace(hour=hh, minute=mm, second=0, microsecond=0)
            if candidato > ahora:
                etiqueta = "Hoy" if offset == 0 else ("Mañana" if offset == 1 else candidato.strftime("%d/%m"))
                return {
                    "fecha": candidato.strftime("%Y-%m-%d"),
                    "hora": hhmm,
                    "etiqueta": f"{etiqueta} a las {hhmm}",
                }
    return None


def _run_en_curso() -> bool:
    return _ACTIVE_RUN_THREAD is not None and _ACTIVE_RUN_THREAD.is_alive()


def obtener_programacion() -> dict[str, Any]:
    with _LOCK:
        data = _leer_fila()
        ejecucion = dict(data.get("ejecucion") or {})
        # Si el servidor se reinició en medio de una corrida, corregir bandera en_curso
        if ejecucion.get("en_curso") and not _run_en_curso():
            ejecucion["en_curso"] = False
            ejecucion["terminada_en"] = ejecucion.get("terminada_en") or _ahora_mx_iso()
            _guardar_estado_parcial(ejecucion=ejecucion)

        obras = data["obras"]
        horas = data["horas"]
        dias = data["dias"]
        activo = data["activo"]
        estado_obras = data.get("estado_obras") or {}

        # Asegurar entrada de estado para cada obra seleccionada
        estado_filtrado: dict[str, Any] = {}
        for o in obras:
            cl = o["clave"]
            st = estado_obras.get(cl)
            if isinstance(st, dict):
                if st.get("estado") == "escaneando" and not _run_en_curso():
                    st = {**st, "estado": "pendiente", "progreso": 0, "mensaje": "En espera"}
                estado_filtrado[cl] = st
            else:
                estado_filtrado[cl] = {
                    "estado": "pendiente",
                    "progreso": 0,
                    "mensaje": "En espera",
                }

        ahora = _ahora_mx()
        return {
            "activo": activo,
            "obras": obras,
            "horas": horas,
            "dias": dias,
            "estado_obras": estado_filtrado,
            "ejecucion": {
                "en_curso": _run_en_curso(),
                "origen": ejecucion.get("origen") or "",
                "iniciada_en": ejecucion.get("iniciada_en") or "",
                "terminada_en": ejecucion.get("terminada_en") or "",
                "hora_objetivo": ejecucion.get("hora_objetivo") or "",
                "total": int(ejecucion.get("total") or len(obras)),
                "completadas": int(ejecucion.get("completadas") or 0),
                "errores": int(ejecucion.get("errores") or 0),
                "obra_actual": ejecucion.get("obra_actual") if _run_en_curso() else None,
            },
            "hora_servidor": ahora.strftime("%H:%M"),
            "fecha_servidor": ahora.strftime("%Y-%m-%d"),
            "proxima_ejecucion": _calcular_proxima_ejecucion(activo, horas, dias, obras),
            "actualizado_en": data.get("actualizado_en") or "",
        }


def guardar_programacion(
    *,
    activo: bool,
    obras: list[dict[str, Any]],
    horas: list[str],
    dias: list[int],
) -> dict[str, Any]:
    obras_norm = _normalizar_obras(obras)
    horas_norm = _normalizar_horas(horas)
    dias_norm = _normalizar_dias(dias)

    with _LOCK:
        prev = _leer_fila()
        prev_estados = prev.get("estado_obras") or {}
        nuevos_estados: dict[str, Any] = {}
        for o in obras_norm:
            cl = o["clave"]
            nuevos_estados[cl] = prev_estados.get(cl) or {
                "estado": "pendiente",
                "progreso": 0,
                "mensaje": "En espera",
            }
        now_iso = _ahora_mx_iso()
        with get_sqlite_conn() as conn:
            conn.execute(
                """
                UPDATE ppto_kontrol_programacion
                SET activo = ?, obras_json = ?, horas_json = ?, dias_json = ?,
                    estado_obras_json = ?, actualizado_en = ?
                WHERE id = ?
                """,
                (
                    1 if activo else 0,
                    json.dumps(obras_norm, ensure_ascii=False),
                    json.dumps(horas_norm),
                    json.dumps(dias_norm),
                    json.dumps(nuevos_estados, ensure_ascii=False),
                    now_iso,
                    _CONFIG_ID,
                ),
            )
            conn.commit()
    return obtener_programacion()


def _ejecutar_lote_worker(
    obras: list[dict[str, Any]],
    origen: str,
    hora_objetivo: str,
    aryve_user: str = "",
    aryve_pass: str = "",
) -> None:
    _STOP_EVENT.clear()
    with _LOCK:
        estado_obras: dict[str, Any] = {
            o["clave"]: {
                "estado": "pendiente",
                "progreso": 0,
                "mensaje": "En cola...",
            }
            for o in obras
        }
        ejecucion: dict[str, Any] = {
            "en_curso": True,
            "origen": origen,
            "iniciada_en": _ahora_mx_iso(),
            "terminada_en": "",
            "hora_objetivo": hora_objetivo,
            "total": len(obras),
            "completadas": 0,
            "errores": 0,
            "obra_actual": obras[0]["clave"] if obras else None,
        }
        _guardar_estado_parcial(estado_obras=estado_obras, ejecucion=ejecucion)

    completadas = 0
    errores = 0
    novedades_por_obra: dict[int, set[int]] | None = None
    nuevo_ultimo_id = 0

    if origen == "programado":
        try:
            ids_obj = {int(o["id_obra"]) for o in obras if o.get("id_obra") is not None} or None
            nov = kontrol_api.obtener_novedades_incrementales(obras_objetivo_ids=ids_obj)
            novedades_por_obra = {int(k): set(v) for k, v in (nov.get("por_obra") or {}).items()}
            nuevo_ultimo_id = int(nov.get("nuevo_ultimo_id") or 0)
        except Exception:
            novedades_por_obra = None

    for idx, obra in enumerate(obras):
        if _STOP_EVENT.is_set():
            break

        clave = obra["clave"]
        id_obra = obra.get("id_obra")

        if (
            origen == "programado"
            and novedades_por_obra is not None
            and id_obra is not None
            and int(id_obra) not in novedades_por_obra
        ):
            completadas += 1
            with _LOCK:
                estado_obras[clave] = {
                    "estado": "completado",
                    "progreso": 100,
                    "mensaje": "Sin registros nuevos (0 llamadas a Aryve)",
                    "negativos": 0,
                    "tarjetas_anomalia": 0,
                    "duracion_segundos": 0.0,
                    "hora_fin": _ahora_mx().strftime("%H:%M"),
                    "actualizado_en": _ahora_mx_iso(),
                }
                ejecucion["completadas"] = completadas
                _guardar_estado_parcial(estado_obras=estado_obras, ejecucion=ejecucion)
            continue

        tarjetas_filtro = (
            novedades_por_obra.get(int(id_obra))
            if (origen == "programado" and novedades_por_obra is not None and id_obra is not None)
            else None
        )

        with _LOCK:
            estado_obras[clave] = {
                "estado": "escaneando",
                "progreso": 5,
                "mensaje": f"Escaneando {clave}...",
            }
            ejecucion["obra_actual"] = clave
            _guardar_estado_parcial(estado_obras=estado_obras, ejecucion=ejecucion)

        last_persist = [time.monotonic()]

        def _on_progress(procesadas: int, total: int, msg: str, _cl: str = clave) -> None:
            pct = int((procesadas / total) * 100) if total > 0 else 10
            now_m = time.monotonic()
            # Throttle SQLite writes durante el progreso (máx ~1 vez/seg)
            if now_m - last_persist[0] < 1.0 and pct < 99:
                return
            last_persist[0] = now_m
            with _LOCK:
                estado_obras[_cl] = {
                    "estado": "escaneando",
                    "progreso": min(99, max(5, pct)),
                    "mensaje": msg,
                }
                _guardar_estado_parcial(estado_obras=estado_obras)

        try:
            res = escanear_ppto_kontrol_sync(
                clave_obra=clave,
                id_obra=id_obra,
                aryve_user=aryve_user,
                aryve_pass=aryve_pass,
                forzar=True,
                progress_cb=_on_progress,
                modo_incremental=True,
                tarjetas_filtro_ids=tarjetas_filtro,
            )
            resumen = res.get("resumen") or {}
            completadas += 1
            with _LOCK:
                estado_obras[clave] = {
                    "estado": "completado",
                    "progreso": 100,
                    "mensaje": "Completado",
                    "negativos": int(resumen.get("total_suministros_negativos") or 0),
                    "tarjetas_anomalia": int(resumen.get("total_anomalias") or 0),
                    "duracion_segundos": float(res.get("duracion_segundos") or 0.0),
                    "hora_fin": _ahora_mx().strftime("%H:%M"),
                    "actualizado_en": _ahora_mx_iso(),
                }
                ejecucion["completadas"] = completadas
                _guardar_estado_parcial(estado_obras=estado_obras, ejecucion=ejecucion)
        except Exception as exc:
            errores += 1
            err_text = str(exc) or exc.__class__.__name__
            with _LOCK:
                estado_obras[clave] = {
                    "estado": "error",
                    "progreso": 100,
                    "mensaje": "Error al escanear",
                    "error": err_text[:240],
                    "hora_fin": _ahora_mx().strftime("%H:%M"),
                    "actualizado_en": _ahora_mx_iso(),
                }
                ejecucion["errores"] = errores
                _guardar_estado_parcial(estado_obras=estado_obras, ejecucion=ejecucion)

        # Pequeña pausa cortés entre obras si quedan más
        if idx < len(obras) - 1 and not _STOP_EVENT.is_set():
            time.sleep(1.0)

    if origen == "programado" and nuevo_ultimo_id > 0 and errores == 0 and not _STOP_EVENT.is_set():
        try:
            kontrol_api.guardar_ultimo_id_kontrol(nuevo_ultimo_id)
        except Exception:
            pass

    with _LOCK:
        # Si se detuvo antes de terminar, marcar las pendientes como canceladas/en espera
        if _STOP_EVENT.is_set():
            for o in obras:
                cl = o["clave"]
                if estado_obras.get(cl, {}).get("estado") == "pendiente":
                    estado_obras[cl] = {
                        "estado": "pendiente",
                        "progreso": 0,
                        "mensaje": "Detenido por usuario",
                    }
        ejecucion["en_curso"] = False
        ejecucion["obra_actual"] = None
        ejecucion["terminada_en"] = _ahora_mx_iso()
        _guardar_estado_parcial(estado_obras=estado_obras, ejecucion=ejecucion)


def iniciar_ejecucion_manual(aryve_user: str = "", aryve_pass: str = "") -> dict[str, Any]:
    global _ACTIVE_RUN_THREAD
    with _LOCK:
        if _run_en_curso():
            raise RuntimeError("Ya hay un escaneo programado en curso.")
        data = _leer_fila()
        obras = data.get("obras") or []
        if not obras:
            raise ValueError("Selecciona al menos una obra antes de ejecutar.")
        t = threading.Thread(
            target=_ejecutar_lote_worker,
            args=(obras, "manual", _ahora_mx().strftime("%H:%M"), aryve_user, aryve_pass),
            daemon=True,
            name="pk-programador-manual",
        )
        _ACTIVE_RUN_THREAD = t
        t.start()
    return obtener_programacion()


def detener_ejecucion() -> dict[str, Any]:
    _STOP_EVENT.set()
    return obtener_programacion()


def _loop_demonio(intervalo_seg: int = 20) -> None:
    global _ACTIVE_RUN_THREAD
    while True:
        try:
            if PROGRAMADOR_PAUSADO:
                time.sleep(intervalo_seg)
                continue
            with _LOCK:
                if not _run_en_curso():
                    data = _leer_fila()
                    if data["activo"] and data["obras"] and data["horas"] and data["dias"]:
                        ahora = _ahora_mx()
                        hhmm = ahora.strftime("%H:%M")
                        clave_disparo = f"{ahora.strftime('%Y-%m-%d')} {hhmm}"
                        if (
                            ahora.weekday() in data["dias"]
                            and hhmm in data["horas"]
                            and data["ultima_ejecucion_clave"] != clave_disparo
                        ):
                            _guardar_estado_parcial(ultima_ejecucion_clave=clave_disparo)
                            t = threading.Thread(
                                target=_ejecutar_lote_worker,
                                args=(data["obras"], "programado", hhmm, "", ""),
                                daemon=True,
                                name=f"pk-programador-{hhmm}",
                            )
                            _ACTIVE_RUN_THREAD = t
                            t.start()
        except Exception as exc:
            print(f"[PptoKontrol Programador] Error en demonio: {exc}")
        time.sleep(intervalo_seg)


def iniciar_demonio_programador_pk(intervalo_seg: int = 20) -> None:
    global _DAEMON_THREAD
    _init_table()
    if _DAEMON_THREAD is not None and _DAEMON_THREAD.is_alive():
        return
    _DAEMON_THREAD = threading.Thread(
        target=_loop_demonio,
        args=(intervalo_seg,),
        daemon=True,
        name="pk-programador-daemon",
    )
    _DAEMON_THREAD.start()
