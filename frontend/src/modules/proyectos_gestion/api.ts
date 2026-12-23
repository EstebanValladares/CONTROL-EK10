import { useAuthStore } from '../login/store'

const API_BASE = import.meta.env.VITE_API_URL ?? '/api/v1'

function authHeaders(extra: Record<string, string> = {}): Record<string, string> {
  const auth = useAuthStore()
  const headers: Record<string, string> = { ...extra }
  if (auth.token) {
    headers.Authorization = `Bearer ${auth.token}`
  }
  return headers
}

async function requestJson<T>(path: string, init: RequestInit = {}): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    credentials: 'include',
    ...init,
    headers: authHeaders({
      'Content-Type': 'application/json',
      ...(init.headers as Record<string, string> | undefined),
    }),
  })
  const data = await res.json().catch(() => ({}))
  if (!res.ok) {
    throw new Error(data.detail || `Error HTTP ${res.status}`)
  }
  return data as T
}

export interface AsignarPermisoPayload {
  usuario_id: string
  usuario_nombre: string
  posicion_clave: string
  posicion_nombre: string
  obra_id: number | null
  id_proyecto: number | null
  obra_clave: string
  obra_nombre: string
}

export function asignarPermisoProyecto(
  payload: AsignarPermisoPayload,
): Promise<{ ok: boolean; ya_existia?: boolean; mensaje: string }> {
  return requestJson('/proyectos-gestion/permisos/asignar', {
    method: 'POST',
    body: JSON.stringify(payload),
  })
}

export interface PermisoProyectoItem {
  id_pp: number | null
  id_posicion: number
  clave_posicion: string
  nombre_posicion: string
  usuario_id: number | null
  usuario_nombre: string
  editar: boolean
  vista: boolean
}

export function listarPermisosProyecto(
  obra: string,
  idProyecto?: number | null,
): Promise<{ ok: boolean; id_proyecto: number | null; total?: number; items: PermisoProyectoItem[]; mensaje?: string }> {
  const params = new URLSearchParams()
  if (obra.trim()) params.set('obra', obra.trim())
  if (idProyecto) params.set('id_proyecto', String(idProyecto))
  return requestJson(`/proyectos-gestion/permisos/lista?${params.toString()}`)
}
