const API_BASE = import.meta.env.VITE_API_URL ?? '/api/v1'

export interface MapeoResumen {
  ok: boolean
  total_lotes: number
  total_ccs: number
  total_ek10: number
  catalogo_ccs: string[]
  fecha_sincronizacion: string
  fecha_sincronizacion_ek10: string
  ek09_red_disponible: boolean
}

export interface MapeoLoteRow {
  cc: string
  manzana: string
  lote: string
  no_int: string
  id_lote_ek: number
  clave_lote: string
  calle: string
  fraccionamiento: string
  modelo: string
  estatus: string
  ek10_id: number | null
  ek10_id_enk: string
  ek10_clave: string
  ek10_manzana: string
  ek10_lote: string
  ek10_no_int: string
  ek10_info_enk: string
  ek10_homologado: boolean
  ek10_coincide_id: boolean
}

export interface MapeoLotesResponse {
  ok: boolean
  total: number
  limite: number
  offset: number
  registros: MapeoLoteRow[]
}

export async function fetchMapeoResumen(): Promise<MapeoResumen> {
  const res = await fetch(`${API_BASE}/mapeo/resumen`, { credentials: 'include' })
  if (!res.ok) throw new Error(`Error cargando resumen de mapeo (${res.status})`)
  return (await res.json()) as MapeoResumen
}

export async function fetchMapeoLotes(params: {
  cc?: string
  manzana?: string
  lote?: string
  no_int?: string
  id_lote_ek?: string
  busqueda?: string
  limite?: number
  offset?: number
}): Promise<MapeoLotesResponse> {
  const qs = new URLSearchParams()
  if (params.cc?.trim()) qs.set('cc', params.cc.trim())
  if (params.manzana?.trim()) qs.set('manzana', params.manzana.trim())
  if (params.lote?.trim()) qs.set('lote', params.lote.trim())
  if (params.no_int?.trim()) qs.set('no_int', params.no_int.trim())
  if (params.id_lote_ek?.trim()) qs.set('id_lote_ek', params.id_lote_ek.trim())
  if (params.busqueda?.trim()) qs.set('busqueda', params.busqueda.trim())
  qs.set('limite', String(params.limite ?? 50))
  qs.set('offset', String(params.offset ?? 0))

  const res = await fetch(`${API_BASE}/mapeo/lotes?${qs.toString()}`, { credentials: 'include' })
  if (!res.ok) throw new Error(`Error consultando lotes (${res.status})`)
  return (await res.json()) as MapeoLotesResponse
}

export async function syncMapeoFuentes(): Promise<{ ok: boolean; mensaje?: string }> {
  const res = await fetch(`${API_BASE}/mapeo/sincronizar`, {
    method: 'POST',
    credentials: 'include',
  })
  const data = await res.json().catch(() => ({}))
  if (!res.ok) throw new Error(data.detail || `Error sincronizando (${res.status})`)
  return data
}
