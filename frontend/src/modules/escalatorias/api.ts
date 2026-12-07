const API_BASE = import.meta.env.VITE_API_URL ?? '/api/v1'

export interface EscalatoriaResumen {
  total_escalatorias: number
  autorizadas: number
  obras_vinculadas: number
  ultima_sincronizacion: string | null
  sincronizando: boolean
}

export interface EscalatoriaInsumoRow {
  id: string
  codigo: string
  nombre: string
  original: number | null
  escalatoria_1: number | null
  escalatoria_2: number | null
  moneda: string
}

export interface EscalatoriaGrupoOC {
  orden_compra: string
  obra: string
  clave_escalatoria: string
  id_escalatoria: number
  es_mes_cerrado: boolean
  motivo_cierre: string
  fecha_autorizacion: string | null
  insumos: EscalatoriaInsumoRow[]
}

export interface EscalatoriaTablaResponse {
  total: number
  grupos_oc: EscalatoriaGrupoOC[]
}

export interface EscalatoriaDetalle {
  id: number
  clave: string
  nombre: string
  estatus_desc: string
  fecha_autorizacion: string | null
  creado_por: string | null
  es_mes_cerrado: boolean
  motivo_cierre: string
  obras: Array<{ proyecto: string; centro_costo: string; obra: string }>
  insumos: Array<{
    clave: string
    nombre: string
    precio: number
    precio_ppto: number
    precio_anterior: number | null
    moneda: string
  }>
}

export async function fetchEscalatoriasResumen(): Promise<EscalatoriaResumen> {
  const res = await fetch(`${API_BASE}/escalatorias/resumen`, { credentials: 'include' })
  if (!res.ok) throw new Error(`Error cargando resumen (${res.status})`)
  return (await res.json()) as EscalatoriaResumen
}

export async function fetchEscalatoriasTabla(params: {
  obra?: string
  folio_oc?: string
  ver_todo?: boolean
}): Promise<EscalatoriaTablaResponse> {
  const qs = new URLSearchParams()
  if (params.obra?.trim()) qs.set('obra', params.obra.trim())
  if (params.folio_oc?.trim()) qs.set('folio_oc', params.folio_oc.trim())
  qs.set('ver_todo', params.ver_todo ? 'true' : 'false')
  const res = await fetch(`${API_BASE}/escalatorias/tabla-insumos?${qs.toString()}`, {
    credentials: 'include',
  })
  if (!res.ok) throw new Error(`Error consultando escalatorias (${res.status})`)
  return (await res.json()) as EscalatoriaTablaResponse
}

export async function fetchEscalatoriaDetalle(id: number): Promise<EscalatoriaDetalle> {
  const res = await fetch(`${API_BASE}/escalatorias/${id}/detalle`, { credentials: 'include' })
  if (!res.ok) throw new Error(`Error cargando detalle (${res.status})`)
  return (await res.json()) as EscalatoriaDetalle
}

export async function syncEscalatoriasEnkontrol(): Promise<{
  ok: boolean
  total_sincronizadas?: number
  mensaje?: string
}> {
  const res = await fetch(`${API_BASE}/escalatorias/sincronizar`, {
    method: 'POST',
    credentials: 'include',
  })
  if (!res.ok) throw new Error(`Error sincronizando (${res.status})`)
  return await res.json()
}
