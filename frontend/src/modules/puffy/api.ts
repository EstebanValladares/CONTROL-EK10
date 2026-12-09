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

export interface PuffyAccion {
  id?: string | number
  estado?: string
  titulo?: string
  descripcion?: string
  [key: string]: any
}

export interface PuffyMensaje {
  id: number
  rol: 'user' | 'puffy'
  texto: string
  acciones: PuffyAccion[]
  creado_en: string
}

export interface PuffyEstadoResp {
  ok: boolean
  conectado: boolean
  puffy_usuario: string
  perfil: Record<string, any> | null
  mensajes: PuffyMensaje[]
}

export interface PuffyChatResp {
  ok: boolean
  respuesta: string
  acciones: PuffyAccion[]
  usuario_msg: PuffyMensaje
  puffy_msg: PuffyMensaje
}

export function getPuffyEstado(): Promise<PuffyEstadoResp> {
  return requestJson<PuffyEstadoResp>('/puffy/estado')
}

export function postPuffyEntrar(usuario: string, clave: string): Promise<PuffyEstadoResp> {
  return requestJson<PuffyEstadoResp>('/puffy/entrar', {
    method: 'POST',
    body: JSON.stringify({ usuario, clave }),
  })
}

export function postPuffySalir(): Promise<{ ok: boolean; conectado: boolean }> {
  return requestJson('/puffy/salir', { method: 'POST' })
}

export function postPuffyChat(texto: string): Promise<PuffyChatResp> {
  return requestJson<PuffyChatResp>('/puffy/chat', {
    method: 'POST',
    body: JSON.stringify({ texto }),
  })
}

export function postPuffyConfirmarAccion(
  accionId: string | number,
  seleccion: any = null,
): Promise<{ ok: boolean; respuesta: string; puffy_msg: PuffyMensaje }> {
  return requestJson(`/puffy/acciones/${encodeURIComponent(String(accionId))}/confirmar`, {
    method: 'POST',
    body: JSON.stringify({ seleccion }),
  })
}

export function deletePuffyHistorial(): Promise<{ ok: boolean; eliminados: number }> {
  return requestJson('/puffy/historial', { method: 'DELETE' })
}

export function postPuffyNueva(): Promise<{ ok: boolean; mensaje: string }> {
  return requestJson('/puffy/nueva', { method: 'POST' })
}

export interface PuffyApartadosResp {
  ok: boolean
  avisos: {
    no_leidas: number
    avisos: Record<string, any>[]
  }
  acciones: PuffyAccion[]
  notas: Record<string, any>[]
  bitacora: Record<string, any>[]
  actividades: Record<string, any>[]
}

export function getPuffyApartados(): Promise<PuffyApartadosResp> {
  return requestJson<PuffyApartadosResp>('/puffy/apartados')
}

export function postPuffyAvisosLeidas(ids: Array<string | number>): Promise<Record<string, any>> {
  return requestJson('/puffy/avisos/leidas', {
    method: 'POST',
    body: JSON.stringify({ ids }),
  })
}

export function postPuffyCambiarClave(actual: string, nueva: string): Promise<{ ok: boolean; mensaje: string }> {
  return requestJson('/puffy/cambiar-clave', {
    method: 'POST',
    body: JSON.stringify({ actual, nueva }),
  })
}
