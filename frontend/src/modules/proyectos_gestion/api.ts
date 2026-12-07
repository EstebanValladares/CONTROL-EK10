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

export interface ProyectoItem {
  ID: number
  Clave: string
  Nombre: string
  Observaciones?: string
}

export interface PosicionProyectoItem {
  id: number
  id_posicion: number
  id_proyecto: number
  posicion_clave: string
  posicion_nombre: string
  usuario_nombre: string
  cantidad_permisos_procesos: number
  cantidad_procesos: number
}

export interface DepurarPermisosResp {
  ok: boolean
  resumen: {
    proyectos_procesados: number
    depurados: number
    protegidos: number
    ya_en_no: number
    errores: number
  }
  proyectos: Array<{
    id_proyecto?: number
    clave?: string
    nombre?: string
    referencia?: string
    encontrado: boolean
    error?: string
    usuarios: Array<{
      id_posicion: number
      usuario: string
      estado: 'depurado' | 'protegido' | 'ya_en_no' | 'error'
      detalle: string
    }>
  }>
}

export function fetchProyectos(search = ''): Promise<{ items: ProyectoItem[] }> {
  return requestJson<{ items: ProyectoItem[] }>(
    `/proyectos-gestion/proyectos?search=${encodeURIComponent(search)}`,
  )
}

export function fetchPosicionesProyecto(
  idProyecto: number,
): Promise<{ items: PosicionProyectoItem[] }> {
  return requestJson<{ items: PosicionProyectoItem[] }>(
    `/proyectos-gestion/proyectos/${idProyecto}/posiciones`,
  )
}

export function depurarPermisosProyectos(payload: {
  proyectos: Array<string | number>
  usuarios_protegidos: string[]
}): Promise<DepurarPermisosResp> {
  return requestJson<DepurarPermisosResp>('/proyectos-gestion/depurar-permisos', {
    method: 'POST',
    body: JSON.stringify(payload),
  })
}

export function desasignarPosicionesProyecto(
  idProyecto: number,
  idsPosiciones: number[],
): Promise<{ ok: boolean; removidos: number; mensaje: string }> {
  return requestJson<{ ok: boolean; removidos: number; mensaje: string }>(
    `/proyectos-gestion/proyectos/${idProyecto}/desasignar`,
    {
      method: 'POST',
      body: JSON.stringify({ ids_posiciones: idsPosiciones }),
    },
  )
}
