const API_BASE = import.meta.env.VITE_API_URL ?? '/api/v1'

export interface Posicion {
  clave: string
  nombre: string
  padre: string
  estatus: string
  area: string
}

export interface PosicionesResponse {
  posiciones: Posicion[]
  ultima_clave: string
  siguiente_clave: string
}

export interface Usuario {
  id: string
  id_aryve: string
  clave: string
  nombres: string
  apellidos: string
  correo_clave: string
  posicion: string
  posicion_clave: string
  area: string
  telefono: string
  vigencia_fin: string
  entorno: string
  activo: boolean
  actualizado_en: string
}

export interface UsuarioCreatePayload {
  nombres: string
  apellidos: string
  correo_clave: string
  posicion: string
  guardar_produccion: boolean
}

export interface PosicionCreatePayload {
  clave: string
  nombre: string
  categoria?: string
  padre: string
  estatus: string
  solo_local: boolean
}

export interface SyncAryveResult {
  ok: boolean
  total_sincronizados: number
  actualizado_en: string
}

export interface CrearAryveProgress {
  job_id: string
  status: 'queued' | 'running' | 'done' | 'error'
  progress: number
  message: string
  result?: Record<string, unknown> | null
  error?: string | null
}

export async function createPosicionAryve(
  payload: PosicionCreatePayload,
): Promise<{ job_id: string; status: string }> {
  const res = await fetch(`${API_BASE}/usuarios/posiciones/crear-aryve`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    credentials: 'include',
    body: JSON.stringify(payload),
  })
  if (!res.ok) {
    const err = await res.json().catch(() => ({}))
    throw new Error(err.detail || `Error iniciando proceso en Aryve (${res.status})`)
  }
  return (await res.json()) as { job_id: string; status: string }
}

export function subscribeCrearPosicionAryve(
  jobId: string,
  onUpdate: (data: CrearAryveProgress) => void,
  onError?: () => void,
): EventSource {
  const source = new EventSource(`${API_BASE}/usuarios/posiciones/crear-aryve/${jobId}/stream`)
  source.onmessage = (event) => {
    const parsed = JSON.parse(event.data) as CrearAryveProgress
    onUpdate(parsed)
    if (parsed.status === 'done' || parsed.status === 'error') {
      source.close()
    }
  }
  source.onerror = () => {
    onError?.()
    source.close()
  }
  return source
}

export async function createUsuarioAryve(
  payload: UsuarioCreatePayload,
): Promise<{ job_id: string; status: string }> {
  const res = await fetch(`${API_BASE}/usuarios/crear-aryve`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    credentials: 'include',
    body: JSON.stringify(payload),
  })
  if (!res.ok) {
    const err = await res.json().catch(() => ({}))
    throw new Error(err.detail || `Error iniciando proceso en Aryve (${res.status})`)
  }
  return (await res.json()) as { job_id: string; status: string }
}

export async function createCompletoAryve(
  posicion: PosicionCreatePayload,
  usuario: UsuarioCreatePayload,
): Promise<{ job_id: string; status: string }> {
  const res = await fetch(`${API_BASE}/usuarios/crear-completo-aryve`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    credentials: 'include',
    body: JSON.stringify({ posicion, usuario }),
  })
  if (!res.ok) {
    const err = await res.json().catch(() => ({}))
    throw new Error(err.detail || `Error iniciando alta completa en Aryve (${res.status})`)
  }
  return (await res.json()) as { job_id: string; status: string }
}

export function subscribeCrearAryve(
  jobId: string,
  onUpdate: (data: CrearAryveProgress) => void,
  onError?: () => void,
): { close: () => void } {
  let closed = false
  let pollTimer: ReturnType<typeof setTimeout> | null = null
  let consecutiveFailures = 0

  const stopAll = () => {
    closed = true
    if (pollTimer !== null) {
      clearTimeout(pollTimer)
      pollTimer = null
    }
    source.close()
  }

  const pollStatus = async () => {
    if (closed) return
    try {
      const res = await fetch(`${API_BASE}/usuarios/crear-aryve/${jobId}`, {
        credentials: 'include',
      })
      if (!res.ok) {
        consecutiveFailures += 1
        if (res.status === 404 || consecutiveFailures >= 8) {
          stopAll()
          onError?.()
          return
        }
      } else {
        consecutiveFailures = 0
        const parsed = (await res.json()) as CrearAryveProgress
        onUpdate(parsed)
        if (parsed.status === 'done' || parsed.status === 'error') {
          stopAll()
          return
        }
      }
    } catch {
      consecutiveFailures += 1
      if (consecutiveFailures >= 8) {
        stopAll()
        onError?.()
        return
      }
    }
    if (!closed) {
      pollTimer = setTimeout(pollStatus, 2500)
    }
  }

  const source = new EventSource(`${API_BASE}/usuarios/crear-aryve/${jobId}/stream`)
  source.onmessage = (event) => {
    if (closed) return
    const parsed = JSON.parse(event.data) as CrearAryveProgress
    onUpdate(parsed)
    if (parsed.status === 'done' || parsed.status === 'error') {
      stopAll()
    }
  }
  source.onerror = () => {
    // Cloud Run / Firebase Hosting cortan streams SSE a los 60s o al cambiar de app en móvil:
    // pasamos automáticamente a polling JSON sin abortar el trabajo en el servidor.
    source.close()
    if (!closed && pollTimer === null) {
      pollTimer = setTimeout(pollStatus, 1000)
    }
  }
  return { close: stopAll }
}

export async function fetchPosiciones(forzar = false): Promise<PosicionesResponse> {
  const res = await fetch(`${API_BASE}/usuarios/posiciones?forzar=${forzar}`, {
    credentials: 'include',
  })
  if (!res.ok) throw new Error(`Error cargando posiciones (${res.status})`)
  return (await res.json()) as PosicionesResponse
}

export async function recalcularPosiciones(): Promise<PosicionesResponse> {
  const res = await fetch(`${API_BASE}/usuarios/posiciones/recalcular`, {
    method: 'POST',
    credentials: 'include',
  })
  if (!res.ok) throw new Error(`Error recalculando posiciones (${res.status})`)
  return (await res.json()) as PosicionesResponse
}

export async function fetchSiguientePosicion(): Promise<{ ultima_clave: string; siguiente_clave: string }> {
  const res = await fetch(`${API_BASE}/usuarios/posiciones/siguiente`, {
    credentials: 'include',
  })
  if (!res.ok) throw new Error(`Error consultando consecutivo (${res.status})`)
  return (await res.json()) as { ultima_clave: string; siguiente_clave: string }
}

export interface ClasificadoresPlantilla {
  puesto: string
  area: string
  total: number
  resumen: Record<string, number>
}

export async function fetchClasificadoresPuesto(
  puesto: string,
  forzar = false,
  timeoutMs = 12000,
): Promise<ClasificadoresPlantilla> {
  const qs = new URLSearchParams({ puesto, forzar: String(forzar) })
  const controller = new AbortController()
  const timer = window.setTimeout(() => controller.abort(), timeoutMs)
  try {
    const res = await fetch(`${API_BASE}/usuarios/posiciones/clasificadores?${qs.toString()}`, {
      credentials: 'include',
      signal: controller.signal,
    })
    if (!res.ok) throw new Error(`Error consultando clasificadores (${res.status})`)
    return (await res.json()) as ClasificadoresPlantilla
  } catch (err) {
    if (err instanceof DOMException && err.name === 'AbortError') {
      throw new Error('Tiempo de espera agotado al consultar clasificadores.')
    }
    throw err
  } finally {
    window.clearTimeout(timer)
  }
}

export async function asignarClasificadoresAryve(
  idAryve: string,
  puesto: string,
): Promise<{ job_id: string; status: string }> {
  const res = await fetch(`${API_BASE}/usuarios/clasificadores/asignar-aryve`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    credentials: 'include',
    body: JSON.stringify({ id_aryve: idAryve, puesto }),
  })
  if (!res.ok) {
    const err = await res.json().catch(() => ({}))
    throw new Error(err.detail || `Error iniciando clasificadores (${res.status})`)
  }
  return (await res.json()) as { job_id: string; status: string }
}

export async function createPosicion(payload: PosicionCreatePayload): Promise<Posicion> {
  const res = await fetch(`${API_BASE}/usuarios/posiciones`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    credentials: 'include',
    body: JSON.stringify(payload),
  })
  if (!res.ok) {
    const err = await res.json().catch(() => ({}))
    throw new Error(err.detail || `Error creando posición (${res.status})`)
  }
  return (await res.json()) as Posicion
}

export async function fetchUsuarios(): Promise<Usuario[]> {
  const res = await fetch(`${API_BASE}/usuarios`, {
    credentials: 'include',
  })
  if (!res.ok) throw new Error(`Error cargando usuarios (${res.status})`)
  return (await res.json()) as Usuario[]
}

export async function createUsuario(payload: UsuarioCreatePayload): Promise<Usuario> {
  const res = await fetch(`${API_BASE}/usuarios`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    credentials: 'include',
    body: JSON.stringify(payload),
  })
  if (!res.ok) {
    const err = await res.json().catch(() => ({}))
    throw new Error(err.detail || `Error creando usuario (${res.status})`)
  }
  return (await res.json()) as Usuario
}

export async function updateUsuario(
  uid: string,
  payload: Partial<UsuarioCreatePayload>,
): Promise<Usuario> {
  const res = await fetch(`${API_BASE}/usuarios/${encodeURIComponent(uid)}`, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    credentials: 'include',
    body: JSON.stringify(payload),
  })
  if (!res.ok) {
    const err = await res.json().catch(() => ({}))
    throw new Error(err.detail || `Error actualizando usuario (${res.status})`)
  }
  return (await res.json()) as Usuario
}

export async function syncUsuariosAryve(): Promise<SyncAryveResult> {
  const res = await fetch(`${API_BASE}/usuarios/sincronizar-aryve`, {
    method: 'POST',
    credentials: 'include',
  })
  if (!res.ok) {
    const err = await res.json().catch(() => ({}))
    throw new Error(err.detail || `Error sincronizando con Aryve (${res.status})`)
  }
  return (await res.json()) as SyncAryveResult
}

export interface PadrePosicionOption {
  id: number
  clave: string
  nombre: string
  categoria?: string
}

export interface PosicionDetalleAryve {
  id_posicion: number
  clave: string
  nombre: string
  id_padre: number | null
  padre_clave: string
  padre_nombre: string
  categoria: string
  estatus: string
  padres_disponibles: PadrePosicionOption[]
}

export async function fetchPosicionDetalleAryve(params: {
  clave?: string
  id_posicion?: number
}): Promise<PosicionDetalleAryve> {
  const qs = new URLSearchParams()
  if (params.clave) qs.set('clave', params.clave)
  if (params.id_posicion) qs.set('id_posicion', String(params.id_posicion))
  const res = await fetch(`${API_BASE}/usuarios/posiciones/detalle?${qs.toString()}`, {
    credentials: 'include',
  })
  if (!res.ok) {
    const err = await res.json().catch(() => ({}))
    throw new Error(err.detail || `Error consultando posición (${res.status})`)
  }
  return (await res.json()) as PosicionDetalleAryve
}

export async function actualizarPadrePosicionAryve(payload: {
  id_posicion: number
  id_padre: number | null
}): Promise<{
  ok: boolean
  id_posicion: number
  clave: string
  nombre: string
  id_padre: number | null
  padre_clave: string
  padre_nombre: string
}> {
  const res = await fetch(`${API_BASE}/usuarios/posiciones/padre`, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    credentials: 'include',
    body: JSON.stringify(payload),
  })
  if (!res.ok) {
    const err = await res.json().catch(() => ({}))
    throw new Error(err.detail || `Error guardando padre (${res.status})`)
  }
  return (await res.json()) as {
    ok: boolean
    id_posicion: number
    clave: string
    nombre: string
    id_padre: number | null
    padre_clave: string
    padre_nombre: string
  }
}
