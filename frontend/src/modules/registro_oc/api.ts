export type SemaforoEstado = 'GUARDADO' | 'EDITADO' | 'SOLICITUD_ELIMINAR' | 'ELIMINADO' | 'ENVIADO'
export type NivelLogger = 'OK' | 'ADVERTENCIA' | 'ERROR'

export interface AuditoriaEvento {
  id: number
  empresa: string
  centro_costos: string
  numero_oc: number
  usuario_id: number | null
  usuario_nombre: string
  usuario_rol: string
  estado_semaforo: SemaforoEstado
  accion: string
  rubro: string
  importe_programado: number
  concepto: string
  archivos_cantidad: number
  archivos_nombres: string[]
  archivos_faltantes: number
  registros_capturados: number
  registros_totales: number
  detalle_cambio: string | null
  payload_json?: string | null
  nivel?: NivelLogger
  http_status?: number
  duracion_ms?: number | null
  ip_origen?: string | null
  mensaje_error?: string | null
  origen_tecnico?: string | null
  fecha_hora: string
}

export interface AuditoriaResumen {
  guardados: number
  editados: number
  solicitudes_eliminar?: number
  eliminados: number
  enviados: number
  errores?: number
  advertencias?: number
  confirmados?: number
  total: number
}

export interface AuditoriaResponse {
  status: 'ok' | 'error'
  datos: AuditoriaEvento[]
  resumen: AuditoriaResumen
  usuarios: string[]
  ultimo_id: number
  mensaje?: string
}

export interface FiltrosAuditoria {
  q?: string
  usuario?: string
  estado?: string
  nivel?: string
  fecha?: string
  since_id?: number
  limit?: number
}

const AUDIT_BASE_URL =
  (import.meta.env.VITE_CONTROL_PAGOS_API_URL as string | undefined)?.replace(/\/$/, '') ||
  'https://apps.grupovelas.com/control_pagos'

export async function fetchAuditoriaSeguimiento(filtros: FiltrosAuditoria = {}): Promise<AuditoriaResponse> {
  const params = new URLSearchParams()
  if (filtros.q) params.set('q', filtros.q)
  if (filtros.usuario) params.set('usuario', filtros.usuario)
  if (filtros.estado) params.set('estado', filtros.estado)
  if (filtros.nivel) params.set('nivel', filtros.nivel)
  if (filtros.fecha) params.set('fecha', filtros.fecha)
  if (filtros.since_id && filtros.since_id > 0) params.set('since_id', String(filtros.since_id))
  if (filtros.limit) params.set('limit', String(filtros.limit))

  const url = `${AUDIT_BASE_URL}/api/auditoria${params.toString() ? `?${params.toString()}` : ''}`
  const res = await fetch(url, {
    headers: { Accept: 'application/json' },
  })

  if (!res.ok) {
    throw new Error(`HTTP ${res.status}`)
  }

  const contentType = res.headers.get('content-type') || ''
  if (!contentType.includes('application/json')) {
    throw new Error('El servidor aún no expone /api/auditoria en JSON')
  }

  return (await res.json()) as AuditoriaResponse
}

export interface DiaEvolucion {
  fecha: string
  total: number
  guardados: number
  editados: number
  eliminados: number
  enviados: number
  errores: number
  advertencias: number
  buenos: number
  monto_programado: number
}

export interface UsuarioEvolucion {
  usuario_nombre: string
  total: number
  enviados: number
  eliminados: number
  errores: number
}

export interface EvolucionResponse {
  status: 'ok' | 'error'
  dias: DiaEvolucion[]
  por_usuario: UsuarioEvolucion[]
  mensaje?: string
}

export async function fetchAuditoriaEvolucion(
  dias = 7,
  usuario?: string,
  fechaFin?: string
): Promise<EvolucionResponse> {
  const params = new URLSearchParams({ dias: String(dias) })
  if (usuario) params.set('usuario', usuario)
  if (fechaFin) params.set('fecha_fin', fechaFin)

  const url = `${AUDIT_BASE_URL}/api/auditoria/evolucion?${params.toString()}`
  const res = await fetch(url, { headers: { Accept: 'application/json' } })
  if (!res.ok) throw new Error(`HTTP ${res.status}`)

  const contentType = res.headers.get('content-type') || ''
  if (!contentType.includes('application/json')) {
    throw new Error('El servidor aún no expone /api/auditoria/evolucion en JSON')
  }

  return (await res.json()) as EvolucionResponse
}
