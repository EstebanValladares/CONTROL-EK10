"""Motor de telemetría en vivo, Circuit Breaker y control adaptativo para PptoKontrol."""
from __future__ import annotations

from collections import deque
from datetime import datetime, timezone
import threading
import time
from typing import Any


class CircuitoAbiertoError(RuntimeError):
    """Se lanza cuando el Circuit Breaker bloquea nuevas peticiones hacia Aryve."""


class LoteAbortadoError(RuntimeError):
    """Se lanza cuando el operador aborta el lote desde la app o panel de control."""


class PptoKontrolTelemetria:
    """Estado thread-safe de red, hilos, latencia, Circuit Breaker y eventos en vivo."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._latencias_ms: deque[float] = deque(maxlen=60)
        self._timestamps_req: deque[float] = deque(maxlen=200)
        self._eventos: deque[dict[str, Any]] = deque(maxlen=120)
        self._baseline_muestras: list[float] = []
        self._baseline_ms: float | None = None

        # Configuración de protección estricta (corta al primer síntoma)
        self.pausa_base_escaneo_s: float = 0.30
        self.pausa_base_limpieza_s: float = 0.65
        self.pausa_max_s: float = 5.0
        self.umbral_degradado_ms: float = 1200.0
        self.umbral_critico_ms: float = 2200.0
        self.umbral_errores_consecutivos: int = 1
        self.latencias_degradadas_consecutivas_max: int = 2
        self.cooldown_circuito_s: float = 60.0
        self._degradadas_consecutivas: int = 0
        self.scan_workers_config: int = 1  # 1..3 hilos configurables para escaneo (limpieza siempre 1)

        # Estado de ejecución en vivo
        self._hilos_activos: int = 0
        self._max_hilos: int = 1
        self._en_espera_cola: int = 0
        self._operacion_actual: str = "inactivo"  # inactivo | escaneo | limpieza
        self._obra_actual: str = ""
        self._progreso_actual: int = 0
        self._progreso_total: int = 0

        # Estado de salud / Circuit Breaker
        self._errores_consecutivos: int = 0
        self._circuito_abierto: bool = False
        self._circuito_abierto_manual: bool = False
        self._circuito_abierto_en: float = 0.0
        self._motivo_circuito: str = ""
        self._pausa_lote_manual: bool = False
        self._abortar_lote: bool = False

        # Contadores acumulados
        self._total_peticiones: int = 0
        self._exitosas_2xx: int = 0
        self._errores_http: int = 0
        self._timeouts: int = 0
        self._errores_conexion: int = 0
        self._saves_put_enviados: int = 0
        self._omitidas_sin_tipo1: int = 0
        self._ultima_latencia_ms: float = 0.0
        self._ultimo_status_http: int | None = None
        self._ultimo_error: str = ""
        self._ultimo_evento_ts: str = ""
        self._seq: int = 0

    def _ahora_iso(self) -> str:
        return datetime.now(timezone.utc).isoformat()

    def _agregar_evento_locked(
        self,
        *,
        tipo: str,
        metodo: str,
        endpoint: str,
        status_http: int | None = None,
        latencia_ms: float | None = None,
        referencia: str = "",
        detalle: str = "",
    ) -> None:
        self._seq += 1
        ts = self._ahora_iso()
        self._ultimo_evento_ts = ts
        self._eventos.append(
            {
                "seq": self._seq,
                "ts": ts,
                "tipo": tipo,  # ok | warn | error | info | control
                "metodo": metodo,
                "endpoint": endpoint,
                "status_http": status_http,
                "latencia_ms": round(latencia_ms, 1) if latencia_ms is not None else None,
                "referencia": referencia,
                "detalle": detalle,
            }
        )

    def iniciar_lote(self, operacion: str, obra: str, total: int, max_hilos: int = 1) -> None:
        with self._lock:
            self._operacion_actual = operacion
            self._obra_actual = obra
            self._progreso_actual = 0
            self._progreso_total = total
            self._max_hilos = max_hilos
            self._abortar_lote = False
            self._agregar_evento_locked(
                tipo="info",
                metodo="JOB",
                endpoint=operacion,
                referencia=obra,
                detalle=f"Iniciado ({total} elementos, {max_hilos} hilo)",
            )

    def actualizar_progreso(self, actual: int, total: int | None = None) -> None:
        with self._lock:
            self._progreso_actual = actual
            if total is not None:
                self._progreso_total = total

    def finalizar_lote(self, detalle: str = "Finalizado") -> None:
        with self._lock:
            obra = self._obra_actual
            op = self._operacion_actual
            self._operacion_actual = "inactivo"
            self._hilos_activos = 0
            self._en_espera_cola = 0
            self._agregar_evento_locked(
                tipo="info",
                metodo="JOB",
                endpoint=op,
                referencia=obra,
                detalle=detalle,
            )
        self._guardar_resumen_dia_best_effort(obra, op)

    def _guardar_resumen_dia_best_effort(self, obra: str, operacion: str) -> None:
        try:
            from datetime import timedelta
            from app.core.firebase_client import FirebaseClient

            db = FirebaseClient.get_db()
            if db is None or FirebaseClient.is_quota_exceeded():
                return
            fecha = (datetime.now(timezone.utc) - timedelta(hours=6)).strftime("%Y-%m-%d")
            snap = self.snapshot(modulo_pausado=False, ultimos_eventos=1)
            red = snap["red"]
            cont = snap["contadores"]
            doc_ref = db.collection("telemetria_pk_dias").document(fecha)
            prev = doc_ref.get()
            prev_data = prev.to_dict() if prev.exists else {}
            obras_prev = set(prev_data.get("obras") or [])
            if obra:
                obras_prev.add(obra)
            decaidas = int(prev_data.get("decaidas") or 0) + (
                1 if snap["estado_salud"] in ("DEGRADADO", "CRITICO", "CIRCUIT_OPEN") else 0
            )
            doc_ref.set({
                "fecha": fecha,
                "p50_ms": red["p50_ms"],
                "p95_ms": red["p95_ms"],
                "baseline_ms": red["baseline_ms"] or 0,
                "total_peticiones": cont["total_peticiones"],
                "exitosas_2xx": cont["exitosas_2xx"],
                "errores": cont["errores_http"] + cont["timeouts"] + cont["errores_conexion"],
                "decaidas": decaidas,
                "obras": sorted(obras_prev),
                "obras_count": len(obras_prev),
                "ultima_operacion": operacion,
            })
        except Exception:
            pass

    @staticmethod
    def obtener_calendario_dias(dias: int = 60) -> list[dict[str, Any]]:
        """Combina telemetría diaria y resúmenes de auditoria_pk/*/dias para el calendario."""
        from datetime import timedelta
        from app.core.firebase_client import FirebaseClient

        db = FirebaseClient.get_db()
        if db is None:
            return []

        desde = (datetime.now(timezone.utc) - timedelta(hours=6, days=max(1, dias))).strftime("%Y-%m-%d")
        mapa: dict[str, dict[str, Any]] = {}

        # 1. Resúmenes de auditorías guardadas por obra/día
        try:
            for doc in db.collection("auditoria_pk").stream():
                clave = doc.id
                for d_doc in doc.reference.collection("dias").where("fecha", ">=", desde).stream():
                    d = d_doc.to_dict() or {}
                    f = str(d.get("fecha") or "")
                    if not f:
                        continue
                    entry = mapa.setdefault(
                        f,
                        {
                            "fecha": f,
                            "obras": [],
                            "obras_count": 0,
                            "tiempo_total_s": 0.0,
                            "total_negativos": 0,
                            "resueltos": 0,
                            "p50_ms": 0.0,
                            "p95_ms": 0.0,
                            "total_peticiones": 0,
                            "exitosas_2xx": 0,
                            "errores": 0,
                            "decaidas": 0,
                        },
                    )
                    if clave not in entry["obras"]:
                        entry["obras"].append(clave)
                    entry["obras_count"] = len(entry["obras"])
                    entry["tiempo_total_s"] = round(
                        entry["tiempo_total_s"] + float(d.get("duracion_segundos") or 0.0), 1
                    )
                    entry["total_negativos"] += int(d.get("total_suministros_negativos") or 0)
                    entry["resueltos"] += int(d.get("resueltos") or 0)
        except Exception:
            pass

        # 2. Enriquecer con telemetría de red si existe para ese día
        try:
            for t_doc in db.collection("telemetria_pk_dias").where("fecha", ">=", desde).stream():
                td = t_doc.to_dict() or {}
                f = str(td.get("fecha") or "")
                if not f:
                    continue
                entry = mapa.setdefault(
                    f,
                    {
                        "fecha": f,
                        "obras": td.get("obras") or [],
                        "obras_count": int(td.get("obras_count") or 0),
                        "tiempo_total_s": 0.0,
                        "total_negativos": 0,
                        "resueltos": 0,
                    },
                )
                entry["p50_ms"] = float(td.get("p50_ms") or 0.0)
                entry["p95_ms"] = float(td.get("p95_ms") or 0.0)
                entry["total_peticiones"] = int(td.get("total_peticiones") or 0)
                entry["exitosas_2xx"] = int(td.get("exitosas_2xx") or 0)
                entry["errores"] = int(td.get("errores") or 0)
                entry["decaidas"] = int(td.get("decaidas") or 0)
        except Exception:
            pass

        out = list(mapa.values())
        out.sort(key=lambda x: x["fecha"])
        return out

    def esperar_permiso_peticion(self) -> None:
        """Verifica Circuit Breaker, aborto y pausa manual antes de enviar cualquier petición."""
        while True:
            with self._lock:
                if self._abortar_lote:
                    raise LoteAbortadoError("Lote abortado por el operador.")

                if self._circuito_abierto:
                    transcurrido = time.time() - self._circuito_abierto_en
                    if not self._circuito_abierto_manual and transcurrido >= self.cooldown_circuito_s:
                        self._circuito_abierto = False
                        self._errores_consecutivos = 0
                        self._motivo_circuito = ""
                        self._agregar_evento_locked(
                            tipo="info",
                            metodo="BREAKER",
                            endpoint="auto-reset",
                            detalle="Cooldown completado; circuito cerrado nuevamente.",
                        )
                    else:
                        restante = max(0, int(self.cooldown_circuito_s - transcurrido))
                        raise CircuitoAbiertoError(
                            f"Circuit Breaker abierto ({self._motivo_circuito}). "
                            + ("Reactiva manualmente." if self._circuito_abierto_manual else f"Espera {restante}s o resetea.")
                        )

                if not self._pausa_lote_manual:
                    return

            time.sleep(0.35)

    def enter_hilo(self) -> None:
        with self._lock:
            self._hilos_activos += 1

    def exit_hilo(self) -> None:
        with self._lock:
            self._hilos_activos = max(0, self._hilos_activos - 1)

    def registrar_omitida_tipo1(self, referencia: str) -> None:
        with self._lock:
            self._omitidas_sin_tipo1 += 1
            self._agregar_evento_locked(
                tipo="info",
                metodo="SKIP",
                endpoint="SaveSuministros",
                referencia=referencia,
                detalle="Omitida: sin insumos negativos Tipo 1",
            )

    def registrar_peticion(
        self,
        *,
        metodo: str,
        endpoint: str,
        latencia_ms: float,
        status_http: int | None = None,
        referencia: str = "",
        es_timeout: bool = False,
        error_msg: str = "",
        es_save_put: bool = False,
    ) -> None:
        ahora = time.time()
        with self._lock:
            self._total_peticiones += 1
            self._timestamps_req.append(ahora)
            self._ultima_latencia_ms = latencia_ms
            self._ultimo_status_http = status_http

            es_ok = status_http is not None and 200 <= status_http < 400 and not es_timeout and not error_msg
            if es_ok:
                self._exitosas_2xx += 1
                self._errores_consecutivos = 0
                self._latencias_ms.append(latencia_ms)
                if es_save_put:
                    self._saves_put_enviados += 1
                if self._baseline_ms is None:
                    self._baseline_muestras.append(latencia_ms)
                    if len(self._baseline_muestras) >= 5:
                        self._baseline_ms = sum(self._baseline_muestras) / len(self._baseline_muestras)

                tipo_ev = "warn" if latencia_ms >= self.umbral_degradado_ms else "ok"
                nota = "Latencia alta en Aryve" if tipo_ev == "warn" else ""
                self._agregar_evento_locked(
                    tipo=tipo_ev,
                    metodo=metodo,
                    endpoint=endpoint,
                    status_http=status_http,
                    latencia_ms=latencia_ms,
                    referencia=referencia,
                    detalle=nota,
                )

                ratio_actual = (latencia_ms / self._baseline_ms) if self._baseline_ms else 1.0
                if latencia_ms >= self.umbral_degradado_ms or ratio_actual >= 3.0:
                    self._degradadas_consecutivas += 1
                    if self.scan_workers_config > 1:
                        self.scan_workers_config -= 1
                        self._max_hilos = self.scan_workers_config
                        self._agregar_evento_locked(
                            tipo="warn",
                            metodo="AUTO",
                            endpoint="hilos",
                            status_http=status_http,
                            latencia_ms=latencia_ms,
                            referencia=referencia,
                            detalle=f"Auto-ajuste: hilos bajados a {self.scan_workers_config} por latencia ({latencia_ms:.0f} ms)",
                        )
                else:
                    self._degradadas_consecutivas = 0

                if latencia_ms >= self.umbral_critico_ms:
                    self._abrir_circuito_locked(
                        f"Latencia crítica ({latencia_ms:.0f} ms >= {self.umbral_critico_ms:.0f} ms)",
                        manual=True,
                    )
                elif self._degradadas_consecutivas >= self.latencias_degradadas_consecutivas_max:
                    self._abrir_circuito_locked(
                        f"Degradación sostenida ({latencia_ms:.0f} ms, {ratio_actual:.1f}x baseline)",
                        manual=True,
                    )
            else:
                self._errores_consecutivos += 1
                if es_timeout:
                    self._timeouts += 1
                elif status_http is not None and status_http >= 400:
                    self._errores_http += 1
                else:
                    self._errores_conexion += 1
                self._ultimo_error = error_msg or f"HTTP {status_http}"

                self._agregar_evento_locked(
                    tipo="error",
                    metodo=metodo,
                    endpoint=endpoint,
                    status_http=status_http,
                    latencia_ms=latencia_ms,
                    referencia=referencia,
                    detalle=self._ultimo_error[:180],
                )

                if self._errores_consecutivos >= self.umbral_errores_consecutivos:
                    self._abrir_circuito_locked(
                        f"Corte preventivo al primer fallo ({self._ultimo_error[:80]})",
                        manual=True,
                    )

    def _abrir_circuito_locked(self, motivo: str, manual: bool = False) -> None:
        self._circuito_abierto = True
        self._circuito_abierto_manual = manual
        self._circuito_abierto_en = time.time()
        self._motivo_circuito = motivo
        self._agregar_evento_locked(
            tipo="control",
            metodo="BREAKER",
            endpoint="OPEN",
            detalle=f"Circuit Breaker abierto: {motivo}",
        )

    def calcular_pausa_adaptativa_s(self, es_limpieza: bool = False) -> float:
        with self._lock:
            base = self.pausa_base_limpieza_s if es_limpieza else self.pausa_base_escaneo_s
            lat = self._ultima_latencia_ms
            if lat <= 0:
                return base
            if lat >= self.umbral_degradado_ms:
                factor = min(6.0, lat / max(300.0, self._baseline_ms or 400.0))
                return min(self.pausa_max_s, round(base * factor, 2))
            if self._baseline_ms and lat >= self._baseline_ms * 2.0:
                return min(self.pausa_max_s, round(base * 2.0, 2))
            return base

    # ── Controles remotos (Android / Web) ──

    def pausar_lote(self) -> None:
        with self._lock:
            self._pausa_lote_manual = True
            self._agregar_evento_locked(
                tipo="control",
                metodo="CTRL",
                endpoint="pausar",
                detalle="Lote pausado manualmente",
            )

    def reanudar_lote(self) -> None:
        with self._lock:
            self._pausa_lote_manual = False
            self._agregar_evento_locked(
                tipo="control",
                metodo="CTRL",
                endpoint="reanudar",
                detalle="Lote reanudado manualmente",
            )

    def abortar_lote(self) -> None:
        with self._lock:
            self._abortar_lote = True
            self._pausa_lote_manual = False
            self._agregar_evento_locked(
                tipo="control",
                metodo="CTRL",
                endpoint="abortar",
                detalle="Aborto de emergencia solicitado",
            )

    def abrir_circuito_manual(self, motivo: str = "Kill switch manual") -> None:
        with self._lock:
            self._abrir_circuito_locked(motivo, manual=True)

    def resetear_circuito(self) -> None:
        with self._lock:
            self._circuito_abierto = False
            self._circuito_abierto_manual = False
            self._errores_consecutivos = 0
            self._degradadas_consecutivas = 0
            self._motivo_circuito = ""
            self._agregar_evento_locked(
                tipo="control",
                metodo="BREAKER",
                endpoint="RESET",
                detalle="Circuit Breaker reseteado manualmente",
            )

    def get_scan_workers(self) -> int:
        with self._lock:
            return max(1, min(3, int(self.scan_workers_config)))

    def actualizar_config(
        self,
        *,
        pausa_base_escaneo_s: float | None = None,
        pausa_base_limpieza_s: float | None = None,
        umbral_degradado_ms: float | None = None,
        umbral_critico_ms: float | None = None,
        umbral_errores_consecutivos: int | None = None,
        scan_workers: int | None = None,
    ) -> None:
        with self._lock:
            if pausa_base_escaneo_s is not None:
                self.pausa_base_escaneo_s = max(0.05, min(10.0, float(pausa_base_escaneo_s)))
            if pausa_base_limpieza_s is not None:
                self.pausa_base_limpieza_s = max(0.1, min(10.0, float(pausa_base_limpieza_s)))
            if umbral_degradado_ms is not None:
                self.umbral_degradado_ms = max(200.0, float(umbral_degradado_ms))
            if umbral_critico_ms is not None:
                self.umbral_critico_ms = max(500.0, float(umbral_critico_ms))
            if umbral_errores_consecutivos is not None:
                self.umbral_errores_consecutivos = max(1, int(umbral_errores_consecutivos))
            if scan_workers is not None:
                self.scan_workers_config = max(1, min(3, int(scan_workers)))
                if self._operacion_actual == "escaneo":
                    self._max_hilos = self.scan_workers_config

    def snapshot(self, modulo_pausado: bool = True, ultimos_eventos: int = 30) -> dict[str, Any]:
        ahora = time.time()
        with self._lock:
            lats = sorted(self._latencias_ms)
            n = len(lats)
            p50 = lats[n // 2] if n else 0.0
            p95 = lats[min(n - 1, int(n * 0.95))] if n else 0.0
            prom = (sum(lats) / n) if n else 0.0

            req_1m = sum(1 for ts in self._timestamps_req if (ahora - ts) <= 60.0)
            req_10s = sum(1 for ts in self._timestamps_req if (ahora - ts) <= 10.0)

            ratio_deg = (p50 / self._baseline_ms) if (self._baseline_ms and p50 > 0) else 1.0

            if modulo_pausado:
                salud = "PAUSADO"
            elif self._circuito_abierto:
                salud = "CIRCUIT_OPEN"
            elif self._errores_consecutivos > 0 or p95 >= self.umbral_critico_ms:
                salud = "CRITICO"
            elif p50 >= self.umbral_degradado_ms or ratio_deg >= 2.2:
                salud = "DEGRADADO"
            else:
                salud = "SALUDABLE"

            cooldown_restante = 0
            if self._circuito_abierto and not self._circuito_abierto_manual:
                cooldown_restante = max(0, int(self.cooldown_circuito_s - (ahora - self._circuito_abierto_en)))

            base_pausa = (
                self.pausa_base_limpieza_s
                if self._operacion_actual == "limpieza"
                else self.pausa_base_escaneo_s
            )

            return {
                "estado_salud": salud,
                "modulo_pausado": modulo_pausado,
                "circuit_breaker": {
                    "abierto": self._circuito_abierto,
                    "manual": self._circuito_abierto_manual,
                    "motivo": self._motivo_circuito,
                    "errores_consecutivos": self._errores_consecutivos,
                    "umbral_errores": self.umbral_errores_consecutivos,
                    "cooldown_restante_s": cooldown_restante,
                },
                "lote": {
                    "operacion": self._operacion_actual,
                    "obra": self._obra_actual,
                    "progreso": self._progreso_actual,
                    "total": self._progreso_total,
                    "pausado_manual": self._pausa_lote_manual,
                    "abortando": self._abortar_lote,
                },
                "hilos": {
                    "activos": self._hilos_activos,
                    "max_hilos": self._max_hilos,
                    "en_espera": self._en_espera_cola,
                    "scan_workers_config": self.scan_workers_config,
                },
                "red": {
                    "baseline_ms": round(self._baseline_ms, 1) if self._baseline_ms else None,
                    "ultima_latencia_ms": round(self._ultima_latencia_ms, 1),
                    "promedio_ms": round(prom, 1),
                    "p50_ms": round(p50, 1),
                    "p95_ms": round(p95, 1),
                    "ratio_degradacion": round(ratio_deg, 2),
                    "req_ultimo_minuto": req_1m,
                    "req_por_seg": round(req_10s / 10.0, 2),
                    "pausa_base_s": base_pausa,
                    "umbral_degradado_ms": self.umbral_degradado_ms,
                    "umbral_critico_ms": self.umbral_critico_ms,
                },
                "contadores": {
                    "total_peticiones": self._total_peticiones,
                    "exitosas_2xx": self._exitosas_2xx,
                    "errores_http": self._errores_http,
                    "timeouts": self._timeouts,
                    "errores_conexion": self._errores_conexion,
                    "saves_put_enviados": self._saves_put_enviados,
                    "omitidas_sin_tipo1": self._omitidas_sin_tipo1,
                    "ultimo_status_http": self._ultimo_status_http,
                    "ultimo_error": self._ultimo_error,
                },
                "eventos": list(self._eventos)[-ultimos_eventos:],
                "ultimo_evento_ts": self._ultimo_evento_ts,
            }


TELEMETRIA = PptoKontrolTelemetria()
