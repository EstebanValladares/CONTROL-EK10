import { useAuthStore } from '../login/store'

const API_BASE = import.meta.env.VITE_API_URL ?? '/api/v1'

export interface ChatEscribiendoUser {
  usuario_id: string
  nombre: string
}

export interface ChatGeneralInfo {
  canal: string
  total_mensajes: number
  no_leidos?: number
  escribiendo?: ChatEscribiendoUser[]
  ultimo_texto: string
  ultimo_remitente: string
  hora_corta: string
}

export interface ChatUsuarioItem {
  usuario_id: string
  nombre: string
  rol: string
  en_linea: boolean
  ultima_actividad: number
  fecha_conexion: string
  canal: string
  no_leidos: number
  escribiendo?: boolean
  ultimo_texto: string
  ultimo_timestamp: number
  hora_corta: string
  ultimo_es_mio: boolean
}

export interface ChatUsuariosResponse {
  ok: boolean
  general: ChatGeneralInfo
  total_en_linea: number
  usuarios: ChatUsuarioItem[]
}

export interface ChatReplyRef {
  id: number
  remitente_nombre: string
  texto: string
}

export interface ChatMensaje {
  id: number
  canal: string
  remitente_id: string
  remitente_nombre: string
  remitente_rol: string
  destinatario_id: string
  destinatario_nombre: string
  texto: string
  timestamp: number
  fecha_hora: string
  hora_corta: string
  leido: boolean
  reply_to?: ChatReplyRef | null
}

export interface ChatMensajesResponse {
  ok: boolean
  canal: string
  mensajes: ChatMensaje[]
  escribiendo?: ChatEscribiendoUser[]
}

export interface ChatResumenResponse {
  ok: boolean
  total_no_leidos: number
  dm_no_leidos?: number
  general_no_leidos?: number
  en_linea: number
}

function buildHeaders(withJson = false): Record<string, string> {
  const headers: Record<string, string> = {}
  if (withJson) {
    headers['Content-Type'] = 'application/json'
  }
  const auth = useAuthStore()
  const bearer =
    auth.token || localStorage.getItem('ek10_token') || sessionStorage.getItem('ek10_token') || ''
  if (bearer) {
    headers['Authorization'] = `Bearer ${bearer}`
  }
  return headers
}

async function chatFetch<T>(path: string, init: RequestInit = {}): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    ...init,
    credentials: 'include',
    headers: {
      ...buildHeaders(Boolean(init.body)),
      ...(init.headers as Record<string, string> | undefined),
    },
  })
  const data = await res.json().catch(() => ({}))
  if (!res.ok) {
    throw new Error(data.detail || `Error HTTP ${res.status}`)
  }
  return data as T
}

export function postChatPresencia(): Promise<{ ok: boolean }> {
  return chatFetch('/chat/presencia', { method: 'POST' })
}

export function postChatEscribiendo(payload: {
  canal: string
  activo: boolean
  destinatario_id?: string
}): Promise<{ ok: boolean }> {
  return chatFetch('/chat/escribiendo', {
    method: 'POST',
    body: JSON.stringify(payload),
  })
}

export function postChatOffline(): Promise<{ ok: boolean }> {
  return chatFetch('/chat/offline', { method: 'POST' })
}

export function fetchChatResumen(): Promise<ChatResumenResponse> {
  return chatFetch('/chat/resumen')
}

export function fetchChatUsuarios(): Promise<ChatUsuariosResponse> {
  return chatFetch('/chat/usuarios')
}

export function fetchChatMensajes(
  canal: string,
  desdeId = 0,
  limite = 120,
): Promise<ChatMensajesResponse> {
  const params = new URLSearchParams({
    canal,
    desde_id: String(desdeId),
    limite: String(limite),
  })
  return chatFetch(`/chat/mensajes?${params.toString()}`)
}

export function postEnviarMensaje(payload: {
  canal: string
  texto: string
  destinatario_id?: string
  destinatario_nombre?: string
  reply_to_id?: number | null
  reply_to_nombre?: string
  reply_to_texto?: string
}): Promise<{ ok: boolean; mensaje: ChatMensaje }> {
  return chatFetch('/chat/enviar', {
    method: 'POST',
    body: JSON.stringify(payload),
  })
}

export function deleteChatMensaje(msgId: number): Promise<{ ok: boolean; id: number; canal: string }> {
  return chatFetch(`/chat/mensajes/${msgId}`, { method: 'DELETE' })
}

export function postVaciarChat(canal: string): Promise<{ ok: boolean; eliminados: number }> {
  return chatFetch('/chat/eliminar', {
    method: 'POST',
    body: JSON.stringify({ canal }),
  })
}

export function fetchChatTema(): Promise<{ ok: boolean; tema_id: string }> {
  return chatFetch('/chat/tema')
}

export function putChatTema(temaId: string): Promise<{ ok: boolean; tema_id: string }> {
  return chatFetch('/chat/tema', {
    method: 'PUT',
    body: JSON.stringify({ tema_id: temaId }),
  })
}
