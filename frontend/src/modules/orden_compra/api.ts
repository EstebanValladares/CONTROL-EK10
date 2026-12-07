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

export interface CatalogItem {
  ID: number
  Clave?: string
  Nombre?: string
  NombreCorto?: string
  Rfc?: string
  RFC?: string
  Email?: string
  Descripcion?: string
  [key: string]: any
}

export interface CatalogosIniciales {
  tipos_documento: CatalogItem[]
  labs: CatalogItem[]
  prioridades: CatalogItem[]
  moneda_base: CatalogItem
  fecha_servidor: string
}

export interface RequisicionDetalleItem {
  id: number
  id_requisicion?: number
  folio_requisicion: string
  insumo_clave: string
  insumo_nombre: string
  unidad: string
  cantidad: number
  cantidad_pendiente: number
  cantidad_a_comprar: number
  precio: number
  fecha_requerida?: string
  solicitante?: string
  _raw: Record<string, any>
}

export interface CrearOrdenCompraResp {
  ok: boolean
  folio?: string | null
  id_oc?: number | null
  estado?: number | null
  mensaje: string
}

export function getCatalogos(): Promise<CatalogosIniciales> {
  return requestJson<CatalogosIniciales>('/orden-compra/catalogos')
}

export function buscarCentrosCosto(search = ''): Promise<{ items: CatalogItem[] }> {
  return requestJson<{ items: CatalogItem[] }>(
    `/orden-compra/centros-costo?search=${encodeURIComponent(search)}`,
  )
}

export function getDependenciasCC(
  idCentroCosto: number,
): Promise<{ companias: CatalogItem[]; contrataciones: CatalogItem[] }> {
  return requestJson<{ companias: CatalogItem[]; contrataciones: CatalogItem[] }>(
    `/orden-compra/centro-costo/${idCentroCosto}/dependencias`,
  )
}

export function buscarProveedores(search = ''): Promise<{ items: CatalogItem[] }> {
  return requestJson<{ items: CatalogItem[] }>(
    `/orden-compra/proveedores?search=${encodeURIComponent(search)}`,
  )
}

export function buscarSolicitantes(search = ''): Promise<{ items: CatalogItem[] }> {
  return requestJson<{ items: CatalogItem[] }>(
    `/orden-compra/solicitantes?search=${encodeURIComponent(search)}`,
  )
}

export function buscarRequisiciones(params: {
  id_centro_costo: number
  comercializadora: boolean
  id_contratacion?: number | null
  folio_requisicion?: string
}): Promise<{ items: RequisicionDetalleItem[] }> {
  return requestJson<{ items: RequisicionDetalleItem[] }>('/orden-compra/requisiciones/buscar', {
    method: 'POST',
    body: JSON.stringify(params),
  })
}

export function crearOrdenCompra(payload: {
  centro_costo: CatalogItem
  compania: CatalogItem
  proveedor: CatalogItem
  tipo_proceso: CatalogItem
  solicitante: CatalogItem
  comercializadora: boolean
  contratacion?: CatalogItem | null
  lab?: CatalogItem | null
  prioridad?: CatalogItem | null
  moneda_base?: CatalogItem | null
  tipo_cambio?: number
  fecha?: string
  comentarios?: string
  detalles_seleccionados: RequisicionDetalleItem[]
}): Promise<CrearOrdenCompraResp> {
  return requestJson<CrearOrdenCompraResp>('/orden-compra/crear', {
    method: 'POST',
    body: JSON.stringify(payload),
  })
}
