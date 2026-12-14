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
}

export interface FilaKontrol {
  fila: number
  id_asignacion: number | null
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
  suministros_negativos?: SuministroNegativo[]
  flags: string[]
}

export interface TarjetaKontrol {
  id_wbs: number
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
  monto_negativo: number
  filas: FilaKontrol[]
}

export interface EscanearPptoKontrolResponse {
  ok: boolean
  obra: ObraKontrol
  fecha_escaneo: string
  duracion_segundos: number
  resumen: {
    total_tarjetas_wbs: number
    total_con_kontrol: number
    total_fraccionadas: number
    total_anomalias: number
    total_suministros_negativos?: number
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

export async function iniciarEscaneoPptoKontrol(
  claveObra: string,
  forzar = false,
): Promise<{ job_id: string; status: string; progress: number; message: string }> {
  const qs = new URLSearchParams({
    clave_obra: claveObra.trim(),
    forzar: forzar ? 'true' : 'false',
  })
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
