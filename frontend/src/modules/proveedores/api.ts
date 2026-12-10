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

export interface OcEk10Item {
  id_oc: number | null
  folio: string
  fecha: string
  tipo_documento: { clave: string; nombre: string }
  estatus: { clave: string; nombre: string }
  total: number
  subtotal: number
  moneda: string
  centro_costo: { id: number | null; clave: string; nombre: string }
  compania: { id: number | null; clave: string; nombre: string; rfc: string }
  empresa_ek9_sugerida: string
  proveedor: {
    id: number | null
    clave: string
    nombre: string
    nombre_completo: string
    rfc: string
    curp: string
    domicilio: string
    clave_ek9: string
    email: string
    telefono: string
  }
  solicitante: string
  comprador: string
}

export interface ConsultarOcEk10Resp {
  ok: boolean
  mensaje: string
  oc: OcEk10Item | null
  coincidencias: OcEk10Item[]
  total_en_obra?: number
}

export interface Ek9ProveedorItem {
  empresa: string
  empresa_nombre: string
  numpro: string
  nombre: string
  nomcorto: string
  rfc: string
  curp: string
  direccion: string
  ciudad: string
  cp: string
  estatus: string
  estatus_raw: string
  email: string
  telefono: string
  persona_fisica: boolean
  id_ek10: string
}

export interface BuscarProveedoresEk9Resp {
  ok: boolean
  total: number
  items: Ek9ProveedorItem[]
  errores: string[]
}

export function consultarOcEk10(
  obra: string,
  oc: string,
  idCentroCosto?: number | null,
): Promise<ConsultarOcEk10Resp> {
  const params = new URLSearchParams()
  if (obra.trim()) params.set('obra', obra.trim())
  if (oc.trim()) params.set('oc', oc.trim())
  if (idCentroCosto) params.set('id_centro_costo', String(idCentroCosto))
  return requestJson<ConsultarOcEk10Resp>(`/proveedores/oc-ek10?${params.toString()}`)
}

export function buscarProveedoresEk9(
  empresa: string,
  q: string,
  limit = 50,
): Promise<BuscarProveedoresEk9Resp> {
  const params = new URLSearchParams({
    empresa,
    q: q.trim(),
    limit: String(limit),
  })
  return requestJson<BuscarProveedoresEk9Resp>(`/proveedores/ek9?${params.toString()}`)
}

export interface GuardarMapeoPayload {
  obra_clave: string
  folio_oc: string
  compania_clave: string
  compania_nombre: string
  ek10_prov_id: number | null
  ek10_prov_clave: string
  ek10_prov_nombre: string
  ek10_prov_rfc: string
  ek9_empresa: string
  ek9_numpro: string
  ek9_nombre: string
  ek9_rfc: string
}

export function guardarMapeoOcEk9(
  payload: GuardarMapeoPayload,
): Promise<{ ok: boolean; mensaje: string; actualizado_en: string }> {
  return requestJson('/proveedores/mapear', {
    method: 'POST',
    body: JSON.stringify(payload),
  })
}
