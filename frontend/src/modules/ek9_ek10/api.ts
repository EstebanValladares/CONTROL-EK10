import { useAuthStore } from '../login/store'

const API_BASE = import.meta.env.VITE_API_URL ?? '/api/v1'

export interface Ek9Orden {
  CC: string
  NUMERO: number
  NOMBRE: string
  CLAVE_PROVEEDOR: string
  SUB_TOTAL: number
  IVA: number
  TOTAL: number
  REQUISICION_EK10: string
  COMPLEMENTO: string
  ORDEN_COMPRA_EK10: string
  ESTADO: string
  VERIFICADO_ARYVE: string
  ORIGEN_REQUISICION: string
  marcado_listo: boolean
  notas_usuario: string
  requi_fija_puffy?: boolean
}

export interface Ek9DetalleItem {
  id: number
  CC: string
  NUMERO: number
  INSUMO: string
  DESCRIPCION: string
  FECHA_ENTREGA: string
  CANTIDAD: number
  DISPONIBLE_NIVELES: number
  ADITIVA: number
  PRECIO_EK9: number
  PRECIO_EK10: number | null
  IMPORTE: number
  REQUISICION_EK10: string
  COMPLEMENTO: string
  ORDEN_COMPRA_EK10: string
  ESTADO: string
  VERIFICADO_ARYVE: string
  ORIGEN_REQUISICION: string
  EN_ARYVE: number
  FALTA_EN_ARYVE: number
  ESTATUS_FALTANTE: string
  marcado_listo: boolean
  notas_usuario: string
  partida_seleccionada?: string
  partida_seleccionada_nombre?: string
  partida_seleccionada_por_req?: number | null
}

export interface Ek9SesionResponse {
  ok: boolean
  cargado: boolean
  archivo_nombre: string
  hojas: string[]
  ordenes: Ek9Orden[]
  detalle: Ek9DetalleItem[]
  drive_file_id: string
  drive_url: string
  drive_auto_sync: boolean
  drive_ultimo_sync: string
  drive_ultimo_error: string
}

export interface PresupuestoPartida {
  frente_codigo: string
  frente_nombre: string
  partida_codigo: string
  partida_nombre: string
  nivel: string
  insumo_clave: string
  insumo_nombre: string
  unidad: string
  presupuesto_real: number
  requisitado: number
  comprado: number
  por_requisitar: number
  por_comprar: number
  situacion: string
  cubre: boolean
  diferencia: number
  es_recomendado: boolean
}

export interface PresupuestoConsultaResponse {
  ok: boolean
  obra: string
  insumo: string
  cantidad: number
  total_encontrados: number
  recomendado: PresupuestoPartida | null
  partidas: PresupuestoPartida[]
}

export interface PuffyPrepararResponse {
  ok: boolean
  prompt_enviado: string
  respuesta: string
  accion_id: string | number | null
  folio_tentativo: string
  verificado_aryve_sugerido?: string
  verificado_aryve?: string
  orden?: Ek9Orden
}

export interface PuffyConfirmarResponse {
  ok: boolean
  folio: string
  respuesta: string
  orden?: Ek9Orden
}

export interface DriveEstadoResponse {
  ok: boolean
  client_configurado: boolean
  oauth_autenticado?: boolean
  autenticado: boolean
  service_account_email?: string
  drive_file_id: string
  drive_url: string
  drive_auto_sync: boolean
  drive_ultimo_sync: string
  drive_ultimo_error: string
}

function authHeaders(extra: Record<string, string> = {}): Record<string, string> {
  const headers: Record<string, string> = { ...extra }
  const auth = useAuthStore()
  const bearer =
    auth.token || localStorage.getItem('ek10_token') || sessionStorage.getItem('ek10_token') || ''
  if (bearer) {
    headers['Authorization'] = `Bearer ${bearer}`
  }
  return headers
}

async function ek9Fetch<T>(path: string, init: RequestInit = {}): Promise<T> {
  const isJsonBody = typeof init.body === 'string'
  const res = await fetch(`${API_BASE}${path}`, {
    ...init,
    credentials: 'include',
    headers: authHeaders({
      ...(isJsonBody ? { 'Content-Type': 'application/json' } : {}),
      ...(init.headers as Record<string, string> | undefined),
    }),
  })
  const data = await res.json().catch(() => ({}))
  if (!res.ok) {
    throw new Error(data.detail || `Error HTTP ${res.status}`)
  }
  return data as T
}

export function fetchEk9Estado(): Promise<Ek9SesionResponse> {
  return ek9Fetch('/ek9-ek10/estado')
}

export function postCargarDrive(url: string): Promise<Ek9SesionResponse> {
  return ek9Fetch('/ek9-ek10/drive/cargar', {
    method: 'POST',
    body: JSON.stringify({ url }),
  })
}

export async function postSubirXlsx(file: File): Promise<Ek9SesionResponse> {
  const buffer = await file.arrayBuffer()
  return ek9Fetch('/ek9-ek10/cargar-xlsx', {
    method: 'POST',
    headers: {
      'Content-Type': 'application/octet-stream',
      'X-Filename': encodeURIComponent(file.name),
    },
    body: buffer,
  })
}

export function postLimpiarEk9(): Promise<Ek9SesionResponse> {
  return ek9Fetch('/ek9-ek10/limpiar', { method: 'POST' })
}

export function putActualizarOrden(
  numero: number,
  campos: Partial<Ek9Orden>,
): Promise<{ ok: boolean; orden: Ek9Orden; drive_sync?: { sincronizado?: boolean; hora?: string } }> {
  return ek9Fetch(`/ek9-ek10/ordenes/${numero}`, {
    method: 'PUT',
    body: JSON.stringify(campos),
  })
}

export function putActualizarDetalle(
  itemId: number,
  campos: Partial<Ek9DetalleItem>,
): Promise<{ ok: boolean; detalle: Ek9DetalleItem }> {
  return ek9Fetch(`/ek9-ek10/detalle/${itemId}`, {
    method: 'PUT',
    body: JSON.stringify(campos),
  })
}

export function fetchConsultarPresupuesto(
  obra: string,
  insumo: string,
  cantidad: number,
  forzar = false,
): Promise<PresupuestoConsultaResponse> {
  const params = new URLSearchParams({
    obra,
    insumo,
    cantidad: String(cantidad),
    forzar: forzar ? 'true' : 'false',
  })
  return ek9Fetch(`/ek9-ek10/consultar-presupuesto?${params.toString()}`)
}

export function postPrepararPuffy(payload: {
  numero: number
  obra: string
  items: Array<{ insumo: string; cantidad: number; partida: string }>
  texto_libre?: string
  contratacion?: string
  solicitante?: string
}): Promise<PuffyPrepararResponse> {
  return ek9Fetch('/ek9-ek10/puffy/preparar-requisicion', {
    method: 'POST',
    body: JSON.stringify(payload),
  })
}

export function postConfirmarPuffy(payload: {
  numero: number
  cc: string
  accion_id: string | number
  folio_tentativo?: string
}): Promise<PuffyConfirmarResponse> {
  return ek9Fetch('/ek9-ek10/puffy/confirmar-requisicion', {
    method: 'POST',
    body: JSON.stringify(payload),
  })
}

export function fetchDriveEstado(): Promise<DriveEstadoResponse> {
  return ek9Fetch('/ek9-ek10/drive/estado')
}

export function postDriveConectar(): Promise<{ ok: boolean; autenticado: boolean }> {
  return ek9Fetch('/ek9-ek10/drive/conectar', { method: 'POST' })
}

export function postDriveAutoSync(activo: boolean): Promise<{ ok: boolean; drive_auto_sync: boolean }> {
  return ek9Fetch('/ek9-ek10/drive/auto-sync', {
    method: 'POST',
    body: JSON.stringify({ activo }),
  })
}

export function getExportarXlsxUrl(): string {
  return `${API_BASE}/ek9-ek10/exportar-xlsx`
}
