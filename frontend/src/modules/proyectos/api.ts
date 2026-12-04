const API_BASE = import.meta.env.VITE_API_URL ?? '/api/v1'

export interface NodoInfo {
  id?: string | number
  codigo?: string
  nombre: string
}

export interface InsumoSuperior {
  codigo: string
  requisitado?: number
  comprado?: number
  entradas_oc?: number
  salidas_consumo?: number
}

export interface InsumoReporte {
  clave: string
  nombre: string
  unidad?: string
  tipo_insumo?: string
  ppto?: number
  total?: number
  aditiva?: number
  deductiva?: number
  presupuesto_real?: number
  requisitado?: number
  comprado?: number
  por_requisitar?: number
  por_comprar?: number
  entradas_oc?: number
  por_recibir?: number
  salidas_consumo?: number
  existencia_cc?: number
  superiores?: InsumoSuperior[]
}

export interface PartidaReporte {
  id: string | number
  codigo?: string
  nombre: string
  nivel?: number
  frente?: NodoInfo | null
  leyenda?: string | null
  insumos: InsumoReporte[]
}

export interface ReporteInsumosResponse {
  ok: boolean
  obra: {
    clave: string
    nombre: string
  }
  filtro?: {
    insumo?: string | null
    nombre?: string | null
  }
  faltan_por_suministrar?: boolean
  leyenda?: string | null
  partidas: PartidaReporte[]
  resumen: InsumoReporte[]
}

export interface RequisicionDetalle {
  folio: string
  fecha: string
  solicitante: string
  nodo: { codigo: string }
  pda: string | number
  cantidad: number
  cantidad_comprada: number
  cantidad_pendiente: number
}

export interface OrdenCompraDetalle {
  folio: string
  fecha: string
  proveedor: string
  origen: string
  requisicion?: string | null
  nodo: { codigo: string }
  cantidad: number
}

export interface MovimientosInsumoResponse {
  requisiciones?: RequisicionDetalle[]
  ordenes_compra?: OrdenCompraDetalle[]
  total_requisitado?: number
  total_comprado?: number
  movimientos?: Array<Record<string, unknown>>
  total?: number
}

export async function fetchReporteInsumos(params: {
  obra: string
  insumo?: string
  nombre?: string
}): Promise<ReporteInsumosResponse> {
  const qs = new URLSearchParams({ obra: params.obra.trim().toUpperCase() })
  if (params.insumo?.trim()) qs.set('insumo', params.insumo.trim())
  if (params.nombre?.trim()) qs.set('nombre', params.nombre.trim())

  const res = await fetch(`${API_BASE}/proyectos/reporte-insumos?${qs.toString()}`, {
    credentials: 'include',
  })
  if (!res.ok) {
    const err = await res.json().catch(() => ({}))
    throw new Error(err.detail || `Error consultando reporte (${res.status})`)
  }
  return (await res.json()) as ReporteInsumosResponse
}

export async function fetchMovimientosInsumo(params: {
  obra: string
  insumo: string
  partida?: string
  sin_partida?: string
  superiores?: string
  tipo?: string
}): Promise<MovimientosInsumoResponse> {
  const qs = new URLSearchParams({
    obra: params.obra.trim().toUpperCase(),
    insumo: params.insumo.trim(),
  })
  if (params.tipo) qs.set('tipo', params.tipo)
  if (params.partida) qs.set('partida', params.partida)
  else if (params.sin_partida) qs.set('sin_partida', params.sin_partida)
  if (params.superiores) qs.set('superiores', params.superiores)

  const res = await fetch(`${API_BASE}/proyectos/movimientos-insumo?${qs.toString()}`, {
    credentials: 'include',
  })
  if (!res.ok) {
    const err = await res.json().catch(() => ({}))
    throw new Error(err.detail || `Error consultando movimientos (${res.status})`)
  }
  return (await res.json()) as MovimientosInsumoResponse
}
