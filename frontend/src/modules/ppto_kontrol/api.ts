import { useAuthStore } from '../login/store'

const API_BASE = import.meta.env.VITE_API_URL ?? '/api/v1'

export interface ObraKontrol {
  id_obra: number
  clave: string
  nombre: string
  id_tipo_wbs?: number | null
}

export interface SuministroNegativo {
  id: number | null
  clave: string
  nombre: string
  unidad: string
  cantidad: number
  importe: number
  tipo_insumo?: number
  es_tipo_1?: boolean
}

export interface FilaKontrol {
  fila: number
  id_asignacion: number | null
  id_tabulador?: number | null
  origen: string
  tipo_kontrol: string
  cantidad: number
  precio_unitario: number
  suministro_unitario: number
  importe_tope: number
  costo_asignado: number
  costo_por_asignar: number
  total_suministros?: number
  suministros_negativos_count?: number
  suministros_negativos_tipo1_count?: number
  suministros_negativos?: SuministroNegativo[]
  flags: string[]
}

export interface TarjetaKontrol {
  id_wbs: number
  id_tabulador?: number | null
  codigo: string
  clave: string
  nombre: string
  frente: string
  partida: string
  filas_count: number
  fraccionada: boolean
  tiene_anomalia: boolean
  motivos: string[]
  total_suministros_negativos?: number
  total_suministros_negativos_tipo1?: number
  monto_negativo: number
  filas: FilaKontrol[]
}

export interface EscanearPptoKontrolResponse {
  ok: boolean
  es_incremental?: boolean
  desde?: string | null
  hasta?: string | null
  registros_api_count?: number
  id_tabulador?: number | null
  obra: ObraKontrol
  fecha_escaneo: string
  duracion_segundos: number
  resumen: {
    total_tarjetas_wbs: number
    total_tarjetas_auditadas?: number
    total_con_kontrol: number
    total_fraccionadas: number
    total_anomalias: number
    total_suministros_negativos?: number
    total_suministros_negativos_tipo1?: number
    monto_negativo_total: number
  }
  tarjetas: TarjetaKontrol[]
}

function authHeaders(): Record<string, string> {
  const auth = useAuthStore()
  return auth.token ? { Authorization: `Bearer ${auth.token}` } : {}
}

export async function fetchObrasKontrol(forzar = false): Promise<ObraKontrol[]> {
  const res = await fetch(`${API_BASE}/ppto-kontrol/obras?forzar=${forzar ? 'true' : 'false'}`, {
    headers: authHeaders(),
    credentials: 'include',
  })
  if (!res.ok) {
    const err = await res.json().catch(() => ({}))
    throw new Error(err.detail || `Error HTTP ${res.status}`)
  }
  const data = await res.json()
  return data.obras ?? []
}

export interface EscanearJobStatus {
  job_id: string
  status: 'running' | 'done' | 'error'
  progress: number
  procesadas?: number
  total?: number
  message: string
  result?: EscanearPptoKontrolResponse | null
  error?: string | null
}

export interface RegistroKontrolNuevo {
  IdRegistroKontrol: number
  IdTarjeta: number
  IdObra: number
}

export interface NovedadesKontrolResponse {
  ok: boolean
  desde?: string | null
  hasta?: string | null
  total_coincidencias?: number | null
  paginas_leidas?: number
  hay_mas?: boolean
  ultimo_id?: number
  registros: RegistroKontrolNuevo[]
}

export async function fetchNovedadesKontrol(
  desde?: string,
  hasta?: string,
): Promise<NovedadesKontrolResponse> {
  const qs = new URLSearchParams()
  if (desde) qs.set('desde', desde)
  if (hasta) qs.set('hasta', hasta)
  qs.set('_t', String(Date.now()))
  const res = await fetch(`${API_BASE}/ppto-kontrol/novedades?${qs.toString()}`, {
    headers: authHeaders(),
    credentials: 'include',
    cache: 'no-store',
  })
  if (!res.ok) {
    const err = await res.json().catch(() => ({}))
    throw new Error(err.detail || `Error HTTP ${res.status}`)
  }
  return res.json()
}

export async function iniciarEscaneoPptoKontrol(
  claveObra: string,
  forzar = false,
  opts?: { desde?: string; hasta?: string; incremental?: boolean },
): Promise<{ job_id: string; status: string; progress: number; message: string }> {
  const qs = new URLSearchParams({
    clave_obra: claveObra.trim(),
    forzar: forzar ? 'true' : 'false',
    incremental: opts?.incremental === false ? 'false' : 'true',
  })
  if (opts?.desde) qs.set('desde', opts.desde)
  if (opts?.hasta) qs.set('hasta', opts.hasta)
  const res = await fetch(`${API_BASE}/ppto-kontrol/escanear/iniciar?${qs.toString()}`, {
    method: 'POST',
    headers: authHeaders(),
    credentials: 'include',
  })
  if (!res.ok) {
    const err = await res.json().catch(() => ({}))
    throw new Error(err.detail || `Error HTTP ${res.status}`)
  }
  return res.json()
}

export async function consultarEstadoEscaneoPptoKontrol(jobId: string): Promise<EscanearJobStatus> {
  const res = await fetch(`${API_BASE}/ppto-kontrol/escanear/estado/${encodeURIComponent(jobId)}`, {
    headers: authHeaders(),
    credentials: 'include',
  })
  if (!res.ok) {
    const err = await res.json().catch(() => ({}))
    throw new Error(err.detail || `Error HTTP ${res.status}`)
  }
  return res.json()
}

export async function escanearPptoKontrol(claveObra: string): Promise<EscanearPptoKontrolResponse> {
  const qs = new URLSearchParams({ clave_obra: claveObra.trim() })
  const res = await fetch(`${API_BASE}/ppto-kontrol/escanear?${qs.toString()}`, {
    headers: authHeaders(),
    credentials: 'include',
  })
  if (!res.ok) {
    const err = await res.json().catch(() => ({}))
    throw new Error(err.detail || `Error HTTP ${res.status}`)
  }
  return res.json()
}

export interface InsumoCorregido {
  id_wbs: number
  codigo: string
  tarjeta_nombre: string
  clave: string
  nombre: string
  fecha?: string
}

export interface ResumenDiaObra {
  clave: string
  nombre?: string
  fecha: string
  fecha_escaneo?: string
  duracion_segundos?: number
  total_tarjetas: number
  total_fraccionadas: number
  tarjetas_con_negativos: number
  total_suministros_negativos: number
  total_corregidos?: number
  nuevos: number
  resueltos: number
}

export async function fetchCarteraHistorial(): Promise<{ obras: ResumenDiaObra[]; total_negativos: number }> {
  const res = await fetch(`${API_BASE}/ppto-kontrol/historial/cartera`, { headers: authHeaders(), credentials: 'include' })
  if (!res.ok) throw new Error(`Error HTTP ${res.status}`)
  return res.json()
}

export async function fetchHistorialObra(clave: string, dias = 30): Promise<ResumenDiaObra[]> {
  const res = await fetch(`${API_BASE}/ppto-kontrol/historial/${encodeURIComponent(clave)}?dias=${dias}`, {
    headers: authHeaders(),
    credentials: 'include',
  })
  if (!res.ok) throw new Error(`Error HTTP ${res.status}`)
  return (await res.json()).serie ?? []
}

export interface DetalleGuardado extends ResumenDiaObra {
  id_obra?: number | null
  id_tabulador?: number | null
  detalle: {
    id_wbs: number
    codigo: string
    nombre: string
    negativos: {
      fila: number
      id_asignacion?: number | null
      id_tabulador?: number | null
      tipo_kontrol: string
      id: number | null
      clave: string
      nombre: string
      cantidad: number
      importe: number
    }[]
  }[]
  corregidos?: InsumoCorregido[]
}

export async function fetchDetalleGuardado(clave: string): Promise<DetalleGuardado | null> {
  const res = await fetch(`${API_BASE}/ppto-kontrol/historial/${encodeURIComponent(clave)}/detalle`, {
    headers: authHeaders(),
    credentials: 'include',
  })
  if (res.status === 404) return null
  if (!res.ok) throw new Error(`Error HTTP ${res.status}`)
  return res.json()
}

export interface ObjetivoLimpieza {
  id_wbs: number
  id_asignacion?: number | null
  fila?: number | null
  id_tabulador?: number | null
  codigo?: string
  nombre?: string
  negativos_antes?: number | null
}

export interface LimpiarAsignacionResponse {
  ok: boolean
  verificado?: boolean
  id_wbs: number
  id_asignacion: number
  http_status: number
  suministros_guardados: number
  negativos_antes: number
  negativos_despues: number | null
  resueltos: number
  duracion_segundos: number
}

export interface LimpiarObraResponse {
  ok: boolean
  total: number
  limpiadas: number
  fallidas: number
  negativos_resueltos: number
  negativos_restantes: number | null
  duracion_segundos: number
  detalles: Array<LimpiarAsignacionResponse & { codigo?: string; nombre?: string; error?: string }>
}

export interface LimpiarJobStatus {
  job_id: string
  status: 'running' | 'done' | 'error'
  progress: number
  procesadas?: number
  total?: number
  message: string
  result?: LimpiarObraResponse | null
  error?: string | null
}

export async function limpiarAsignacionNegativos(
  payload: Omit<ObjetivoLimpieza, 'codigo' | 'nombre'> & { id_obra?: number | null },
): Promise<LimpiarAsignacionResponse> {
  const res = await fetch(`${API_BASE}/ppto-kontrol/limpiar/asignacion`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', ...authHeaders() },
    credentials: 'include',
    body: JSON.stringify(payload),
  })
  if (!res.ok) {
    const err = await res.json().catch(() => ({}))
    throw new Error(err.detail || `Error HTTP ${res.status}`)
  }
  return res.json()
}

export async function iniciarLimpiezaObra(
  idObra: number | null | undefined,
  claveObra: string,
  objetivos: ObjetivoLimpieza[],
): Promise<{ job_id: string; status: string; progress: number; message: string }> {
  const res = await fetch(`${API_BASE}/ppto-kontrol/limpiar/iniciar`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', ...authHeaders() },
    credentials: 'include',
    body: JSON.stringify({ id_obra: idObra ?? null, clave_obra: claveObra, objetivos }),
  })
  if (!res.ok) {
    const err = await res.json().catch(() => ({}))
    throw new Error(err.detail || `Error HTTP ${res.status}`)
  }
  return res.json()
}

export async function consultarEstadoLimpieza(jobId: string): Promise<LimpiarJobStatus> {
  const res = await fetch(`${API_BASE}/ppto-kontrol/limpiar/estado/${encodeURIComponent(jobId)}`, {
    headers: authHeaders(),
    credentials: 'include',
  })
  if (!res.ok) {
    const err = await res.json().catch(() => ({}))
    throw new Error(err.detail || `Error HTTP ${res.status}`)
  }
  return res.json()
}

// ── Programación de escaneos automáticos ──

export interface ObraProgramada {
  clave: string
  nombre: string
  id_obra?: number | null
}

export type EstadoObraProgramadaTipo = 'pendiente' | 'escaneando' | 'completado' | 'error'

export interface EstadoObraProgramada {
  estado: EstadoObraProgramadaTipo
  progreso: number
  mensaje?: string
  negativos?: number
  tarjetas_anomalia?: number
  duracion_segundos?: number
  hora_fin?: string
  actualizado_en?: string
  error?: string
}

export interface EjecucionProgramada {
  en_curso: boolean
  origen: string
  iniciada_en: string
  terminada_en: string
  hora_objetivo: string
  total: number
  completadas: number
  errores: number
  obra_actual: string | null
}

export interface ProgramacionPptoKontrol {
  activo: boolean
  obras: ObraProgramada[]
  horas: string[]
  dias: number[]
  estado_obras: Record<string, EstadoObraProgramada>
  ejecucion: EjecucionProgramada
  hora_servidor: string
  fecha_servidor: string
  proxima_ejecucion: { fecha: string; hora: string; etiqueta: string } | null
  actualizado_en: string
}

export async function fetchProgramacionPptoKontrol(): Promise<ProgramacionPptoKontrol> {
  const res = await fetch(`${API_BASE}/ppto-kontrol/programacion`, {
    headers: authHeaders(),
    credentials: 'include',
  })
  if (!res.ok) {
    const err = await res.json().catch(() => ({}))
    throw new Error(err.detail || `Error HTTP ${res.status}`)
  }
  return res.json()
}

export async function guardarProgramacionPptoKontrol(payload: {
  activo: boolean
  obras: ObraProgramada[]
  horas: string[]
  dias: number[]
}): Promise<ProgramacionPptoKontrol> {
  const res = await fetch(`${API_BASE}/ppto-kontrol/programacion`, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json', ...authHeaders() },
    credentials: 'include',
    body: JSON.stringify(payload),
  })
  if (!res.ok) {
    const err = await res.json().catch(() => ({}))
    throw new Error(err.detail || `Error HTTP ${res.status}`)
  }
  return res.json()
}

export async function ejecutarProgramacionAhora(): Promise<ProgramacionPptoKontrol> {
  const res = await fetch(`${API_BASE}/ppto-kontrol/programacion/ejecutar`, {
    method: 'POST',
    headers: authHeaders(),
    credentials: 'include',
  })
  if (!res.ok) {
    const err = await res.json().catch(() => ({}))
    throw new Error(err.detail || `Error HTTP ${res.status}`)
  }
  return res.json()
}

export async function detenerProgramacionAhora(): Promise<ProgramacionPptoKontrol> {
  const res = await fetch(`${API_BASE}/ppto-kontrol/programacion/detener`, {
    method: 'POST',
    headers: authHeaders(),
    credentials: 'include',
  })
  if (!res.ok) {
    const err = await res.json().catch(() => ({}))
    throw new Error(err.detail || `Error HTTP ${res.status}`)
  }
  return res.json()
}

export async function generarExplosionObra(payload: {
  id_obra?: number | null
  clave_obra: string
}): Promise<{ ok: boolean; clave: string; id_obra: number; id_tabulador: number; duracion_segundos: number }> {
  const res = await fetch(`${API_BASE}/ppto-kontrol/explosion`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', ...authHeaders() },
    credentials: 'include',
    body: JSON.stringify(payload),
  })
  if (!res.ok) {
    const err = await res.json().catch(() => ({}))
    throw new Error(err.detail || `Error HTTP ${res.status}`)
  }
  return res.json()
}

export async function fetchTelemetriaPptoKontrol(): Promise<{
  hilos?: { scan_workers_config?: number; activos?: number; max_hilos?: number }
  estado_salud?: string
}> {
  const res = await fetch(`${API_BASE}/ppto-kontrol/telemetria?ultimos_eventos=10`, {
    headers: authHeaders(),
    credentials: 'include',
  })
  if (!res.ok) throw new Error(`Error HTTP ${res.status}`)
  return res.json()
}

export async function actualizarHilosEscaneo(scanWorkers: number): Promise<number> {
  const res = await fetch(`${API_BASE}/ppto-kontrol/telemetria/config`, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json', ...authHeaders() },
    credentials: 'include',
    body: JSON.stringify({ scan_workers: scanWorkers }),
  })
  if (!res.ok) throw new Error(`Error HTTP ${res.status}`)
  const data = await res.json()
  return Number(data?.hilos?.scan_workers_config ?? scanWorkers)
}
