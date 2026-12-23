<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import {
  ArrowLeft,
  ArrowLeftRight,
  BarChart3,
  Bot,
  Check,
  CloudDownload,
  Download,
  FileSpreadsheet,
  Link2,
  Loader2,
  Lock,
  MessageSquarePlus,
  RefreshCw,
  Search,
  ShoppingCart,
  Sparkles,
  ThumbsUp,
  Trash2,
  Upload,
  X,
} from 'lucide-vue-next'
import { useAuthStore } from '../../login/store'
import GenerarOcModal from '../components/GenerarOcModal.vue'
import {
  fetchConsultarPresupuesto,
  fetchDriveEstado,
  fetchEk9Estado,
  getExportarXlsxUrl,
  postCargarDrive,
  postConfirmarPuffy,
  postDriveAutoSync,
  postDriveConectar,
  postLimpiarEk9,
  postPrepararPuffy,
  postSubirXlsx,
  putActualizarDetalle,
  putActualizarOrden,
  type Ek9DetalleItem,
  type Ek9Orden,
  type Ek9SesionResponse,
  type PresupuestoConsultaResponse,
  type PresupuestoPartida,
} from '../api'

type FiltroEstado = 'POR_HACER' | 'SIN REQUISICION' | 'COMPLETA' | 'TODOS'

interface ConsultaPresupuestoState {
  abierto: boolean
  cargando: boolean
  error: string
  data: PresupuestoConsultaResponse | null
}

interface PuffyEstadoOrden {
  abierto: boolean
  preparando: boolean
  confirmando: boolean
  error: string
  respuesta: string
  accion_id: string | number | null
  folio_tentativo: string
}

const authStore = useAuthStore()

const cargandoInicial = ref(true)
const cargandoAccion = ref(false)
const archivoCargado = ref(false)
const archivoNombre = ref('')
const driveUrlGuardada = ref('')
const driveUltimoSync = ref('')
const driveAutoSync = ref(false)
const driveOauthConectado = ref(false)
const driveClientConfigurado = ref(false)
const conectandoGoogle = ref(false)
const driveServiceEmail = ref('')
const copiadoEmail = ref(false)

const ordenes = ref<Ek9Orden[]>([])
const detalle = ref<Ek9DetalleItem[]>([])

const driveUrlInput = ref('')
const mostrarDrivePopover = ref(false)
const dragOver = ref(false)
const confirmandoLimpiar = ref(false)
const fileInputRef = ref<HTMLInputElement | null>(null)

const filtroEstado = ref<FiltroEstado>('POR_HACER')
const filtroTexto = ref('')
const ocultarCeros = ref(true)
const vistaMovil = ref<'lista' | 'detalle'>('lista')
const ordenSeleccionadaNum = ref<number | null>(null)

const toastMsg = ref('')
const errorMsg = ref('')

const consultasPresupuesto = ref<Record<number, ConsultaPresupuestoState>>({})
const puffyPorOrden = ref<Record<number, PuffyEstadoOrden>>({})
const puffyModoLibre = ref<Record<number, boolean>>({})
const puffyTextoLibre = ref<Record<number, string>>({})
const editandoOc = ref<Record<number, boolean>>({})
const editandoRequi = ref<Record<number, boolean>>({})
const mostrarRequisExistentes = ref(false)
const mostrarCompExistentes = ref(false)
const mostrarModalOc = ref(false)

let toastTimer: number | null = null

function mostrarToast(msg: string) {
  toastMsg.value = msg
  if (toastTimer !== null) window.clearTimeout(toastTimer)
  toastTimer = window.setTimeout(() => {
    if (toastMsg.value === msg) toastMsg.value = ''
  }, 3200)
}

function fmtMoneda(val: number | null | undefined): string {
  const n = Number(val ?? 0)
  return Number.isNaN(n)
    ? '$0.00'
    : n.toLocaleString('es-MX', { style: 'currency', currency: 'MXN' })
}

function fmtNum(val: number | null | undefined): string {
  if (val === null || val === undefined) return '-'
  const n = Number(val)
  return Number.isNaN(n)
    ? String(val)
    : n.toLocaleString('es-MX', { maximumFractionDigits: 2 })
}

function limpiarInsumoCodigo(val: string | number | null | undefined): string {
  return String(val ?? '').replace(/\.0+$/, '').trim()
}

function aplicarSesion(data: Ek9SesionResponse) {
  archivoCargado.value = Boolean(data.cargado)
  archivoNombre.value = data.archivo_nombre || ''
  driveUrlGuardada.value = data.drive_url || ''
  driveUltimoSync.value = data.drive_ultimo_sync || ''
  driveAutoSync.value = Boolean(data.drive_auto_sync)
  if (data.drive_url && !driveUrlInput.value) {
    driveUrlInput.value = data.drive_url
  }
  ordenes.value = data.ordenes || []
  detalle.value = data.detalle || []

  if (archivoCargado.value && ordenes.value.length > 0) {
    const sigue = ordenes.value.some((o) => o.NUMERO === ordenSeleccionadaNum.value)
    if (!sigue) {
      const primeraPendiente = ordenes.value.find(
        (o) => o.ESTADO !== 'COMPLETA' && Number(o.TOTAL) > 0,
      )
      ordenSeleccionadaNum.value = (primeraPendiente || ordenes.value[0]).NUMERO
    }
  } else {
    ordenSeleccionadaNum.value = null
  }
}

const detallePorNumero = computed(() => {
  const mapa: Record<number, Ek9DetalleItem[]> = {}
  for (const d of detalle.value) {
    if (!mapa[d.NUMERO]) mapa[d.NUMERO] = []
    mapa[d.NUMERO].push(d)
  }
  return mapa
})

const contadores = computed(() => {
  const visibles = ocultarCeros.value
    ? ordenes.value.filter((o) => Number(o.TOTAL) > 0)
    : ordenes.value
  return {
    todas: visibles.length,
    porHacer: visibles.filter((o) => o.ESTADO !== 'COMPLETA' && Number(o.TOTAL) > 0).length,
    sinRequi: visibles.filter((o) => o.ESTADO === 'SIN REQUISICION').length,
    completas: visibles.filter((o) => o.ESTADO === 'COMPLETA').length,
    listas: ordenes.value.filter((o) => o.marcado_listo || o.ESTADO === 'COMPLETA').length,
  }
})

const ordenesFiltradas = computed(() => {
  const q = filtroTexto.value.trim().toLowerCase()
  return ordenes.value.filter((o) => {
    if (ocultarCeros.value && Number(o.TOTAL) === 0) return false
    if (filtroEstado.value === 'POR_HACER') {
      if (o.ESTADO === 'COMPLETA' || Number(o.TOTAL) === 0) return false
    } else if (filtroEstado.value !== 'TODOS') {
      if (o.ESTADO !== filtroEstado.value) return false
    }
    if (!q) return true
    const matchOrd =
      String(o.NUMERO).includes(q) ||
      (o.NOMBRE || '').toLowerCase().includes(q) ||
      (o.REQUISICION_EK10 || '').toLowerCase().includes(q) ||
      (o.ORDEN_COMPRA_EK10 || '').toLowerCase().includes(q)
    if (matchOrd) return true
    const items = detallePorNumero.value[o.NUMERO] || []
    return items.some(
      (d) =>
        limpiarInsumoCodigo(d.INSUMO).toLowerCase().includes(q) ||
        (d.DESCRIPCION || '').toLowerCase().includes(q),
    )
  })
})

const ordenActiva = computed<Ek9Orden | null>(() => {
  if (ordenSeleccionadaNum.value === null) return null
  return ordenes.value.find((o) => o.NUMERO === ordenSeleccionadaNum.value) || null
})

const detalleOrdenActiva = computed<Ek9DetalleItem[]>(() => {
  if (!ordenActiva.value) return []
  return detallePorNumero.value[ordenActiva.value.NUMERO] || []
})

const marcadosEnOrdenActiva = computed(() =>
  detalleOrdenActiva.value.filter((d) => d.marcado_listo),
)

const requisicionesExistentes = computed(() => {
  const mapa = new Map<string, { folio: string; numero: number; proveedor: string }>()
  for (const o of ordenes.value) {
    for (const raw of [o.REQUISICION_EK10, o.COMPLEMENTO]) {
      for (const parte of String(raw || '').split(/[,;\s]+/)) {
        const folio = parte.trim().toUpperCase()
        if (!folio) continue
        if (ordenActiva.value && o.NUMERO === ordenActiva.value.NUMERO) continue
        if (!mapa.has(folio)) {
          mapa.set(folio, { folio, numero: o.NUMERO, proveedor: o.NOMBRE || '' })
        }
      }
    }
  }
  return Array.from(mapa.values())
})

function construirTextoBasePuffy(orden: Ek9Orden): string {
  const obra = (orden.CC || 'EY0').trim().toUpperCase()
  const solicitante = authStore.user?.nombre || 'Yeudiel Esteban Richard Pérez'
  const items = detallePorNumero.value[orden.NUMERO] || []
  const seleccionados = items.filter((d) => d.marcado_listo)
  const fuente = seleccionados.length > 0 ? seleccionados : items

  const lineas = [
    'puedes hacer una requisicion',
    `Obra: ${obra}, contratación MARY EK9_1 y a nombre de ${solicitante}`,
  ]
  for (const d of fuente) {
    const cant = Number(d.FALTA_EN_ARYVE) > 0 ? Number(d.FALTA_EN_ARYVE) : Number(d.CANTIDAD || 0)
    let partida = (d.partida_seleccionada || '').trim()
    if (!partida && d.ESTATUS_FALTANTE) {
      const m = String(d.ESTATUS_FALTANTE).match(/(\d+(?:\.\d+)+)/)
      if (m) partida = m[1]
    }
    const cod = limpiarInsumoCodigo(d.INSUMO)
    if (!cod) continue
    lineas.push(partida ? `${cod}, ${cant}, ${partida}` : `${cod}, ${cant}`)
  }
  return lineas.join('\n')
}

function activarModoTextoLibre(orden: Ek9Orden, activo: boolean) {
  puffyModoLibre.value[orden.NUMERO] = activo
  if (activo && !(puffyTextoLibre.value[orden.NUMERO] || '').trim()) {
    puffyTextoLibre.value[orden.NUMERO] = construirTextoBasePuffy(orden)
  }
}

function prellenarTextoLibre(orden: Ek9Orden) {
  puffyTextoLibre.value[orden.NUMERO] = construirTextoBasePuffy(orden)
}

async function asignarRequiExistente(orden: Ek9Orden, folio: string) {
  mostrarRequisExistentes.value = false
  editandoRequi.value[orden.NUMERO] = false
  orden.REQUISICION_EK10 = folio
  await actualizarOrden(orden, { REQUISICION_EK10: folio })
  mostrarToast(`Requisición ${folio} vinculada a orden #${orden.NUMERO}`)
}

async function asignarCompExistente(orden: Ek9Orden, folio: string) {
  mostrarCompExistentes.value = false
  orden.COMPLEMENTO = folio
  await actualizarOrden(orden, { COMPLEMENTO: folio })
  mostrarToast(`Complemento ${folio} vinculado a orden #${orden.NUMERO}`)
}

async function onOcGeneradaDesdeModal(payload: { folio: string; mensaje: string }) {
  mostrarModalOc.value = false
  if (!ordenActiva.value) return
  if (payload.folio) {
    ordenActiva.value.ORDEN_COMPRA_EK10 = payload.folio
    await actualizarOrden(ordenActiva.value, { ORDEN_COMPRA_EK10: payload.folio })
    mostrarToast(`OC ${payload.folio} generada y asignada a #${ordenActiva.value.NUMERO}`)
  } else {
    mostrarToast(payload.mensaje || 'Orden de Compra generada en Aryve')
  }
}

function badgeEstado(estado: string): { label: string; cls: string } {
  const est = (estado || '').toUpperCase()
  if (est === 'COMPLETA') {
    return { label: 'Completa', cls: 'bg-emerald-50 text-emerald-700 border-emerald-200' }
  }
  if (est === 'SIN ORDEN DE COMPRA') {
    return { label: 'Sin OC', cls: 'bg-amber-50 text-amber-700 border-amber-200' }
  }
  if (est === 'OC INCOMPLETA') {
    return { label: 'OC incompleta', cls: 'bg-rose-50 text-rose-700 border-rose-200' }
  }
  if (est === 'REQUISICION INCOMPLETA') {
    return { label: 'Req. incompleta', cls: 'bg-orange-50 text-orange-700 border-orange-200' }
  }
  return { label: 'Sin requi', cls: 'bg-pink-50 text-pink-700 border-pink-200' }
}

function seleccionarOrden(num: number) {
  ordenSeleccionadaNum.value = num
  mostrarRequisExistentes.value = false
  mostrarCompExistentes.value = false
  vistaMovil.value = 'detalle'
}

async function cargarDesdeDrive() {
  const url = driveUrlInput.value.trim()
  if (!url) {
    errorMsg.value = 'Pega el enlace de Google Drive o Google Sheets.'
    return
  }
  cargandoAccion.value = true
  errorMsg.value = ''
  try {
    const data = await postCargarDrive(url)
    consultasPresupuesto.value = {}
    puffyPorOrden.value = {}
    mostrarDrivePopover.value = false
    aplicarSesion(data)
    mostrarToast(`Cargado desde Drive (${data.ordenes.length} órdenes)`)
  } catch (err) {
    errorMsg.value = err instanceof Error ? err.message : 'No se pudo cargar desde Drive'
  } finally {
    cargandoAccion.value = false
  }
}

async function procesarArchivo(file: File | undefined) {
  if (!file) return
  cargandoAccion.value = true
  errorMsg.value = ''
  try {
    const data = await postSubirXlsx(file)
    consultasPresupuesto.value = {}
    puffyPorOrden.value = {}
    aplicarSesion(data)
    mostrarToast(`Excel "${data.archivo_nombre}" cargado (${data.ordenes.length} órdenes)`)
  } catch (err) {
    errorMsg.value = err instanceof Error ? err.message : 'No se pudo leer el Excel'
  } finally {
    cargandoAccion.value = false
    dragOver.value = false
    if (fileInputRef.value) fileInputRef.value.value = ''
  }
}

function onFileChange(ev: Event) {
  const input = ev.target as HTMLInputElement
  void procesarArchivo(input.files?.[0])
}

function onDropFile(ev: DragEvent) {
  dragOver.value = false
  void procesarArchivo(ev.dataTransfer?.files?.[0])
}

async function limpiarTodo() {
  cargandoAccion.value = true
  errorMsg.value = ''
  try {
    const vacio = await postLimpiarEk9()
    consultasPresupuesto.value = {}
    puffyPorOrden.value = {}
    confirmandoLimpiar.value = false
    aplicarSesion(vacio)
    mostrarToast('Sesión limpiada')
  } catch (err) {
    errorMsg.value = err instanceof Error ? err.message : 'No se pudo limpiar la sesión'
  } finally {
    cargandoAccion.value = false
  }
}

async function actualizarOrden(orden: Ek9Orden, campos: Partial<Ek9Orden>) {
  errorMsg.value = ''
  try {
    const res = await putActualizarOrden(orden.NUMERO, campos)
    Object.assign(orden, res.orden)
    for (const d of detalle.value) {
      if (d.NUMERO === orden.NUMERO) {
        d.ESTADO = res.orden.ESTADO
        d.REQUISICION_EK10 = res.orden.REQUISICION_EK10
        d.ORDEN_COMPRA_EK10 = res.orden.ORDEN_COMPRA_EK10
        d.VERIFICADO_ARYVE = res.orden.VERIFICADO_ARYVE
      }
    }
    if (res.drive_sync?.sincronizado && res.drive_sync.hora) {
      driveUltimoSync.value = res.drive_sync.hora
      mostrarToast(`Orden #${orden.NUMERO} guardada · Drive ✓`)
    } else {
      mostrarToast(`Orden #${orden.NUMERO} actualizada`)
    }
  } catch (err) {
    errorMsg.value = err instanceof Error ? err.message : 'Error guardando orden'
  }
}

async function actualizarDetalle(item: Ek9DetalleItem, campos: Partial<Ek9DetalleItem>) {
  errorMsg.value = ''
  try {
    const res = await putActualizarDetalle(item.id, campos)
    Object.assign(item, res.detalle)
  } catch (err) {
    errorMsg.value = err instanceof Error ? err.message : 'Error guardando insumo'
  }
}

async function marcarTodosOrden(marcar: boolean) {
  const items = detalleOrdenActiva.value
  for (const item of items) {
    if (item.marcado_listo !== marcar) {
      item.marcado_listo = marcar
      void actualizarDetalle(item, { marcado_listo: marcar })
    }
  }
}

async function consultarSaldoInsumo(item: Ek9DetalleItem, forzar = false) {
  const actual = consultasPresupuesto.value[item.id]
  if (!forzar && actual?.abierto && actual.data) {
    actual.abierto = false
    return
  }

  const obra = (item.CC || ordenActiva.value?.CC || 'EY0').trim()
  const insumo = limpiarInsumoCodigo(item.INSUMO)
  const cantidad = Number(item.FALTA_EN_ARYVE) > 0 ? Number(item.FALTA_EN_ARYVE) : Number(item.CANTIDAD || 0)

  consultasPresupuesto.value[item.id] = {
    abierto: true,
    cargando: true,
    error: '',
    data: actual?.data || null,
  }

  try {
    const data = await fetchConsultarPresupuesto(obra, insumo, cantidad, forzar)
    consultasPresupuesto.value[item.id] = {
      abierto: true,
      cargando: false,
      error: '',
      data,
    }
  } catch (err) {
    consultasPresupuesto.value[item.id] = {
      abierto: true,
      cargando: false,
      error: err instanceof Error ? err.message : 'No se pudo consultar Reporte de Insumos',
      data: null,
    }
  }
}

async function elegirPartida(item: Ek9DetalleItem, partida: PresupuestoPartida) {
  const campos = {
    partida_seleccionada: partida.partida_codigo || '',
    partida_seleccionada_nombre: partida.partida_nombre || '',
    partida_seleccionada_por_req: Number(partida.por_requisitar) || 0,
  }
  Object.assign(item, campos)
  if (consultasPresupuesto.value[item.id]) {
    consultasPresupuesto.value[item.id].abierto = false
  }
  await actualizarDetalle(item, campos)
  mostrarToast(`Partida ${partida.partida_codigo} asignada a ${limpiarInsumoCodigo(item.INSUMO)}`)
}

async function quitarPartida(item: Ek9DetalleItem) {
  const campos = {
    partida_seleccionada: '',
    partida_seleccionada_nombre: '',
    partida_seleccionada_por_req: null,
  }
  Object.assign(item, campos)
  await actualizarDetalle(item, campos)
}

async function prepararConPuffy(orden: Ek9Orden) {
  const esModoLibre = Boolean(puffyModoLibre.value[orden.NUMERO])
  const textoLibre = (puffyTextoLibre.value[orden.NUMERO] || '').trim()

  let payloadItems: Array<{ insumo: string; cantidad: number; partida: string }> = []
  if (esModoLibre) {
    if (!textoLibre) {
      errorMsg.value = 'Escribe el texto que quieres enviar a Puffy.'
      return
    }
  } else {
    const itemsMarcados = (detallePorNumero.value[orden.NUMERO] || []).filter((d) => d.marcado_listo)
    if (itemsMarcados.length === 0) {
      errorMsg.value = 'Marca al menos un insumo con el check antes de enviar a Puffy.'
      return
    }

    payloadItems = itemsMarcados.map((d) => {
      const cant = Number(d.FALTA_EN_ARYVE) > 0 ? Number(d.FALTA_EN_ARYVE) : Number(d.CANTIDAD || 0)
      let partida = (d.partida_seleccionada || '').trim()
      if (!partida && d.ESTATUS_FALTANTE) {
        const m = String(d.ESTATUS_FALTANTE).match(/(\d+(?:\.\d+)+)/)
        if (m) partida = m[1]
      }
      return {
        insumo: limpiarInsumoCodigo(d.INSUMO),
        cantidad: cant,
        partida,
      }
    })
  }

  puffyPorOrden.value[orden.NUMERO] = {
    abierto: true,
    preparando: true,
    confirmando: false,
    error: '',
    respuesta: '',
    accion_id: null,
    folio_tentativo: '',
  }
  errorMsg.value = ''

  try {
    const solicitante = authStore.user?.nombre || 'Yeudiel Esteban Richard Pérez'
    const res = await postPrepararPuffy({
      numero: orden.NUMERO,
      obra: orden.CC || 'EY0',
      items: payloadItems,
      texto_libre: esModoLibre ? textoLibre : undefined,
      solicitante,
    })
    puffyPorOrden.value[orden.NUMERO] = {
      abierto: true,
      preparando: false,
      confirmando: false,
      error: '',
      respuesta: res.respuesta || '',
      accion_id: res.accion_id,
      folio_tentativo: res.folio_tentativo || '',
    }
    if (res.verificado_aryve) {
      orden.VERIFICADO_ARYVE = res.verificado_aryve
      for (const d of detalle.value) {
        if (d.NUMERO === orden.NUMERO) d.VERIFICADO_ARYVE = res.verificado_aryve
      }
      mostrarToast(`Puffy reportó saldo pendiente en Orden #${orden.NUMERO}`)
    }
  } catch (err) {
    puffyPorOrden.value[orden.NUMERO] = {
      abierto: true,
      preparando: false,
      confirmando: false,
      error: err instanceof Error ? err.message : 'No se pudo conectar con Puffy',
      respuesta: '',
      accion_id: null,
      folio_tentativo: '',
    }
  }
}

async function confirmarConPuffy(orden: Ek9Orden) {
  const st = puffyPorOrden.value[orden.NUMERO]
  if (!st?.accion_id) return
  st.confirmando = true
  st.error = ''
  errorMsg.value = ''

  try {
    const res = await postConfirmarPuffy({
      numero: orden.NUMERO,
      cc: orden.CC || 'EY0',
      accion_id: st.accion_id,
      folio_tentativo: st.folio_tentativo,
    })
    if (res.orden) {
      Object.assign(orden, res.orden)
    } else if (res.folio) {
      orden.REQUISICION_EK10 = res.folio
      orden.requi_fija_puffy = true
    }
    for (const d of detalle.value) {
      if (d.NUMERO === orden.NUMERO) {
        d.REQUISICION_EK10 = orden.REQUISICION_EK10
        d.COMPLEMENTO = orden.COMPLEMENTO
        d.ESTADO = orden.ESTADO
      }
    }
    st.confirmando = false
    st.abierto = false
    st.accion_id = null
    mostrarToast(`Requisición ${res.folio || ''} confirmada en Puffy`)
  } catch (err) {
    st.confirmando = false
    st.error = err instanceof Error ? err.message : 'No se pudo confirmar en Puffy'
  }
}

function descargarExcel() {
  window.location.href = getExportarXlsxUrl()
}

async function copiarServiceEmail() {
  if (!driveServiceEmail.value) return
  try {
    await navigator.clipboard.writeText(driveServiceEmail.value)
    copiadoEmail.value = true
    window.setTimeout(() => {
      copiadoEmail.value = false
    }, 2000)
  } catch {
    mostrarToast(driveServiceEmail.value)
  }
}

async function toggleAutoSync() {
  const nuevo = !driveAutoSync.value
  try {
    const res = await postDriveAutoSync(nuevo)
    driveAutoSync.value = Boolean(res.drive_auto_sync)
    mostrarToast(driveAutoSync.value ? 'Auto-guardado en Drive activado' : 'Auto-guardado en Drive pausado')
  } catch (err) {
    errorMsg.value = err instanceof Error ? err.message : 'No se pudo cambiar auto-sync'
  }
}

async function conectarGoogle() {
  conectandoGoogle.value = true
  errorMsg.value = ''
  try {
    await postDriveConectar()
    driveOauthConectado.value = true
    mostrarToast('Cuenta de Google conectada correctamente')
  } catch (err) {
    errorMsg.value = err instanceof Error ? err.message : 'No se pudo conectar con Google'
  } finally {
    conectandoGoogle.value = false
  }
}

onMounted(async () => {
  try {
    const [res, drv] = await Promise.all([
      fetchEk9Estado(),
      fetchDriveEstado().catch(() => null),
    ])
    aplicarSesion(res)
    if (drv) {
      driveOauthConectado.value = Boolean(drv.oauth_autenticado)
      driveClientConfigurado.value = Boolean(drv.client_configurado)
      if (drv.service_account_email) {
        driveServiceEmail.value = drv.service_account_email
      }
    }
  } catch (err) {
    errorMsg.value = err instanceof Error ? err.message : 'No se pudo consultar la sesión EK9 - EK10'
  } finally {
    cargandoInicial.value = false
  }
})
</script>

<template>
  <section class="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-6 space-y-5">
    <!-- Toast / Error -->
    <div v-if="toastMsg || errorMsg" class="flex flex-wrap items-center gap-2">
      <div
        v-if="toastMsg"
        class="inline-flex items-center gap-2 px-3.5 py-2 rounded-xl bg-emerald-50 border border-emerald-200 text-emerald-700 text-xs font-semibold shadow-xs"
      >
        <Check class="w-3.5 h-3.5" />
        <span>{{ toastMsg }}</span>
      </div>
      <div
        v-if="errorMsg"
        class="inline-flex items-center gap-2 px-3.5 py-2 rounded-xl bg-rose-50 border border-rose-200 text-rose-700 text-xs font-semibold shadow-xs"
      >
        <span>{{ errorMsg }}</span>
        <button type="button" @click="errorMsg = ''" class="text-rose-500 hover:text-rose-700 cursor-pointer">
          <X class="w-3.5 h-3.5" />
        </button>
      </div>
    </div>

    <!-- Cargando inicial -->
    <div
      v-if="cargandoInicial"
      class="rounded-2xl border border-slate-200 bg-white p-14 flex flex-col items-center justify-center gap-3 text-slate-500 shadow-xs"
    >
      <Loader2 class="w-6 h-6 animate-spin text-indigo-600" />
      <p class="text-xs font-medium">Cargando módulo EK9 - EK10...</p>
    </div>

    <!-- Estado Vacío: Importar desde Drive o Excel -->
    <div
      v-else-if="!archivoCargado"
      class="max-w-2xl mx-auto rounded-3xl border border-slate-200 bg-white p-6 sm:p-8 shadow-sm space-y-6"
    >
      <div class="flex items-start gap-3.5">
        <div class="w-11 h-11 rounded-2xl bg-indigo-50 border border-indigo-100 text-indigo-600 flex items-center justify-center shrink-0">
          <ArrowLeftRight class="w-5 h-5" />
        </div>
        <div>
          <h1 class="text-lg font-extrabold text-slate-900">EK9 → EK10</h1>
          <p class="text-xs text-slate-500 mt-0.5 leading-relaxed">
            Carga tu Excel desde Google Drive o desde tu equipo, consulta saldo disponible por partida y genera requisiciones directo en Puffy.
          </p>
        </div>
      </div>

      <!-- Carga por URL de Drive / Sheets -->
      <form @submit.prevent="cargarDesdeDrive" class="space-y-2.5">
        <div class="flex flex-wrap items-center justify-between gap-2">
          <label class="block text-[11px] font-semibold uppercase tracking-wider text-slate-500">
            Enlace de Google Drive o Google Sheets
          </label>
          <span
            v-if="driveOauthConectado"
            class="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full bg-emerald-50 border border-emerald-200 text-emerald-700 text-[11px] font-semibold"
          >
            <Check class="w-3 h-3" />
            Tu cuenta Google conectada
          </span>
          <button
            v-else
            type="button"
            @click="conectarGoogle"
            :disabled="conectandoGoogle"
            class="px-3 py-1 rounded-xl border border-slate-200 bg-white hover:bg-indigo-50 hover:border-indigo-200 text-slate-700 hover:text-indigo-700 text-[11px] font-semibold inline-flex items-center gap-1.5 cursor-pointer disabled:opacity-60 transition-colors"
          >
            <Loader2 v-if="conectandoGoogle" class="w-3 h-3 animate-spin" />
            <span>Conectar mi Google</span>
          </button>
        </div>
        <div class="flex flex-col sm:flex-row gap-2">
          <div class="relative flex-1">
            <Link2 class="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none" />
            <input
              v-model="driveUrlInput"
              type="text"
              placeholder="https://docs.google.com/spreadsheets/d/..."
              class="w-full pl-9 pr-3 py-2.5 rounded-xl border border-slate-200 bg-slate-50 text-sm text-slate-800 placeholder:text-slate-400 focus:outline-none focus:ring-2 focus:ring-indigo-500/20 focus:border-indigo-400 focus:bg-white"
            />
          </div>
          <button
            type="submit"
            :disabled="cargandoAccion"
            class="px-4 py-2.5 rounded-xl bg-indigo-600 hover:bg-indigo-700 text-white text-xs font-semibold inline-flex items-center justify-center gap-2 transition-colors cursor-pointer disabled:opacity-60 shrink-0"
          >
            <Loader2 v-if="cargandoAccion" class="w-4 h-4 animate-spin" />
            <CloudDownload v-else class="w-4 h-4" />
            <span>Cargar desde Drive</span>
          </button>
        </div>

        <p v-if="!driveOauthConectado && !driveClientConfigurado" class="text-[11px] text-slate-500 leading-snug">
          Para acceder con tu propio correo de Google en archivos privados, coloca tu archivo OAuth en <code class="font-mono text-slate-700">backend/google_oauth_client.json</code> y pulsa <strong>Conectar mi Google</strong>.
        </p>
      </form>

      <div class="flex items-center gap-3">
        <div class="flex-1 h-px bg-slate-200" />
        <span class="text-[11px] font-medium text-slate-400">o bien</span>
        <div class="flex-1 h-px bg-slate-200" />
      </div>

      <!-- Dropzone limpio para .xlsx -->
      <div
        @dragover.prevent="dragOver = true"
        @dragleave.prevent="dragOver = false"
        @drop.prevent="onDropFile"
        @click="fileInputRef?.click()"
        class="rounded-2xl border-2 border-dashed p-6 text-center cursor-pointer transition-colors"
        :class="
          dragOver
            ? 'border-indigo-400 bg-indigo-50/70'
            : 'border-slate-200 bg-slate-50/60 hover:border-indigo-300 hover:bg-slate-50'
        "
      >
        <input
          ref="fileInputRef"
          type="file"
          accept=".xlsx,.xlsm"
          class="hidden"
          @change="onFileChange"
        />
        <div class="w-10 h-10 rounded-xl bg-white border border-slate-200 text-slate-600 flex items-center justify-center mx-auto mb-2.5 shadow-xs">
          <Upload class="w-4 h-4" />
        </div>
        <p class="text-xs font-semibold text-slate-700">Subir archivo .xlsx o arrastrarlo aquí</p>
        <p class="text-[11px] text-slate-400 mt-0.5">Se conservarán las hojas de Órdenes y Detalle</p>
      </div>
    </div>

    <!-- Espacio de Trabajo Limpio -->
    <template v-else>
      <!-- Cabecera compacta -->
      <div class="rounded-2xl border border-slate-200 bg-white p-4 shadow-xs space-y-3">
        <div class="flex flex-wrap items-center justify-between gap-3">
          <div class="flex items-center gap-3 min-w-0">
            <div class="w-9 h-9 rounded-xl bg-indigo-50 text-indigo-600 border border-indigo-100 flex items-center justify-center shrink-0">
              <FileSpreadsheet class="w-4 h-4" />
            </div>
            <div class="min-w-0">
              <div class="flex items-center gap-2 flex-wrap">
                <h1 class="text-sm font-extrabold text-slate-900 truncate">{{ archivoNombre }}</h1>
                <span class="px-2 py-0.5 rounded-full bg-slate-100 text-slate-600 text-[11px] font-semibold">
                  {{ contadores.listas }}/{{ ordenes.length }} listas
                </span>
                <span v-if="driveUltimoSync" class="text-[11px] text-emerald-600 font-medium">
                  Drive · {{ driveUltimoSync }}
                </span>
              </div>
            </div>
          </div>

          <div class="flex items-center gap-2 flex-wrap">
            <button
              type="button"
              @click="mostrarDrivePopover = !mostrarDrivePopover"
              class="px-3 py-1.5 rounded-xl border text-xs font-semibold inline-flex items-center gap-1.5 cursor-pointer transition-colors"
              :class="
                mostrarDrivePopover || driveUrlGuardada
                  ? 'bg-sky-50 border-sky-200 text-sky-700 hover:bg-sky-100'
                  : 'bg-white border-slate-200 text-slate-700 hover:bg-slate-50'
              "
            >
              <Link2 class="w-3.5 h-3.5" />
              <span>Drive</span>
            </button>

            <button
              type="button"
              @click="descargarExcel"
              class="px-3 py-1.5 rounded-xl border border-emerald-200 bg-emerald-50 hover:bg-emerald-100 text-emerald-700 text-xs font-semibold inline-flex items-center gap-1.5 cursor-pointer transition-colors"
            >
              <Download class="w-3.5 h-3.5" />
              <span>Excel</span>
            </button>

            <template v-if="confirmandoLimpiar">
              <button
                type="button"
                @click="limpiarTodo"
                :disabled="cargandoAccion"
                class="px-3 py-1.5 rounded-xl bg-rose-600 hover:bg-rose-700 text-white text-xs font-semibold cursor-pointer"
              >
                Confirmar cambio
              </button>
              <button
                type="button"
                @click="confirmandoLimpiar = false"
                class="px-2.5 py-1.5 rounded-xl bg-slate-100 text-slate-600 text-xs font-medium cursor-pointer"
              >
                Cancelar
              </button>
            </template>
            <button
              v-else
              type="button"
              @click="confirmandoLimpiar = true"
              class="px-3 py-1.5 rounded-xl border border-slate-200 bg-white hover:bg-rose-50 hover:border-rose-200 hover:text-rose-600 text-slate-600 text-xs font-semibold inline-flex items-center gap-1.5 cursor-pointer transition-colors"
            >
              <Trash2 class="w-3.5 h-3.5" />
              <span>Cambiar archivo</span>
            </button>
          </div>
        </div>

        <!-- Popover rápido de Drive -->
        <div
          v-if="mostrarDrivePopover"
          class="pt-3 border-t border-slate-100 space-y-2.5"
        >
          <form @submit.prevent="cargarDesdeDrive" class="flex flex-col sm:flex-row gap-2">
            <input
              v-model="driveUrlInput"
              type="text"
              placeholder="Pega enlace de Google Drive o Google Sheets para recargar..."
              class="flex-1 px-3 py-2 rounded-xl border border-slate-200 bg-slate-50 text-xs text-slate-800 focus:outline-none focus:ring-2 focus:ring-indigo-500/20 focus:border-indigo-400"
            />
            <button
              type="submit"
              :disabled="cargandoAccion"
              class="px-3.5 py-2 rounded-xl bg-indigo-600 hover:bg-indigo-700 text-white text-xs font-semibold inline-flex items-center justify-center gap-1.5 cursor-pointer disabled:opacity-60"
            >
              <Loader2 v-if="cargandoAccion" class="w-3.5 h-3.5 animate-spin" />
              <RefreshCw v-else class="w-3.5 h-3.5" />
              <span>Recargar desde Drive</span>
            </button>
          </form>
          <div class="flex flex-wrap items-center justify-between gap-2 text-[11px] text-slate-600">
            <label v-if="driveUrlGuardada" class="inline-flex items-center gap-1.5 cursor-pointer font-medium">
              <input type="checkbox" :checked="driveAutoSync" @change="toggleAutoSync" class="rounded accent-indigo-600" />
              <span>Auto-guardar cambios en Drive al confirmar Puffy / editar folios</span>
            </label>
            <span v-if="driveOauthConectado" class="text-emerald-700 font-semibold">
              Google OAuth conectado ✓
            </span>
            <button
              v-else
              type="button"
              @click="conectarGoogle"
              :disabled="conectandoGoogle"
              class="text-indigo-600 hover:underline font-semibold cursor-pointer"
            >
              {{ conectandoGoogle ? 'Conectando...' : 'Conectar mi cuenta Google' }}
            </button>
          </div>
        </div>

        <!-- Barra de filtros limpia -->
        <div class="pt-3 border-t border-slate-100 flex flex-wrap items-center justify-between gap-2.5">
          <div class="flex items-center gap-1.5 flex-wrap">
            <button
              v-for="tab in [
                { id: 'POR_HACER', label: 'Por hacer', count: contadores.porHacer },
                { id: 'SIN REQUISICION', label: 'Sin requi', count: contadores.sinRequi },
                { id: 'COMPLETA', label: 'Completas', count: contadores.completas },
                { id: 'TODOS', label: 'Todas', count: contadores.todas },
              ]"
              :key="tab.id"
              type="button"
              @click="filtroEstado = tab.id as FiltroEstado"
              class="px-3 py-1.5 rounded-xl text-xs font-semibold transition-colors cursor-pointer inline-flex items-center gap-1.5 border"
              :class="
                filtroEstado === tab.id
                  ? 'bg-indigo-600 text-white border-indigo-600 shadow-xs'
                  : 'bg-slate-50 text-slate-600 border-slate-200 hover:bg-slate-100'
              "
            >
              <span>{{ tab.label }}</span>
              <span
                class="text-[10px] px-1.5 py-0.2 rounded-full font-mono"
                :class="filtroEstado === tab.id ? 'bg-white/20 text-white' : 'bg-white text-slate-500'"
              >
                {{ tab.count }}
              </span>
            </button>
          </div>

          <div class="flex items-center gap-3 flex-1 sm:flex-initial sm:min-w-[300px]">
            <div class="relative flex-1">
              <Search class="w-3.5 h-3.5 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none" />
              <input
                v-model="filtroTexto"
                type="text"
                placeholder="Buscar #orden, proveedor, insumo..."
                class="w-full pl-8 pr-3 py-1.5 rounded-xl border border-slate-200 bg-slate-50 text-xs text-slate-700 placeholder:text-slate-400 focus:outline-none focus:ring-2 focus:ring-indigo-500/20 focus:border-indigo-400"
              />
            </div>

            <label class="inline-flex items-center gap-1.5 text-xs font-medium text-slate-600 cursor-pointer select-none shrink-0">
              <input v-model="ocultarCeros" type="checkbox" class="rounded accent-indigo-600" />
              <span>Ocultar $0</span>
            </label>
          </div>
        </div>
      </div>

      <!-- Master / Detail limpio -->
      <div class="grid grid-cols-1 lg:grid-cols-12 gap-4 items-start">
        <!-- Lista de Órdenes -->
        <aside
          class="lg:col-span-5 rounded-2xl border border-slate-200 bg-white overflow-hidden shadow-xs"
          :class="vistaMovil === 'lista' ? 'block' : 'hidden lg:block'"
        >
          <div class="max-h-[68vh] overflow-y-auto divide-y divide-slate-100">
            <div
              v-for="o in ordenesFiltradas"
              :key="o.NUMERO"
              @click="seleccionarOrden(o.NUMERO)"
              class="p-3.5 transition-colors cursor-pointer flex items-start gap-3"
              :class="[
                ordenSeleccionadaNum === o.NUMERO ? 'bg-indigo-50/75 border-l-4 border-l-indigo-600' : 'hover:bg-slate-50/90',
                o.marcado_listo ? 'opacity-65' : '',
              ]"
            >
              <button
                type="button"
                @click.stop="actualizarOrden(o, { marcado_listo: !o.marcado_listo })"
                class="mt-0.5 w-5 h-5 rounded-md border flex items-center justify-center shrink-0 transition-colors cursor-pointer"
                :class="
                  o.marcado_listo
                    ? 'bg-emerald-500 border-emerald-500 text-white'
                    : 'bg-white border-slate-300 text-transparent hover:border-emerald-400'
                "
                title="Marcar orden revisada"
              >
                <Check class="w-3 h-3" />
              </button>

              <div class="flex-1 min-w-0 space-y-1.5">
                <div class="flex items-center justify-between gap-2">
                  <div class="flex items-center gap-2 min-w-0">
                    <span class="px-2 py-0.5 rounded-lg bg-slate-900 text-white text-[11px] font-bold font-mono shrink-0">
                      #{{ o.NUMERO }}
                    </span>
                    <span class="text-xs font-bold text-slate-800 truncate" :class="o.marcado_listo ? 'line-through' : ''">
                      {{ o.NOMBRE }}
                    </span>
                  </div>
                  <span class="text-xs font-bold font-mono text-slate-900 shrink-0">
                    {{ fmtMoneda(o.TOTAL) }}
                  </span>
                </div>

                <div class="flex items-center gap-1.5 flex-wrap">
                  <span
                    class="px-2 py-0.5 rounded-full text-[10px] font-semibold border"
                    :class="badgeEstado(o.ESTADO).cls"
                  >
                    {{ badgeEstado(o.ESTADO).label }}
                  </span>
                  <span v-if="o.REQUISICION_EK10" class="text-[10px] font-mono px-1.5 py-0.5 rounded bg-slate-100 text-slate-600">
                    Req {{ o.REQUISICION_EK10 }}
                  </span>
                  <span v-if="o.ORDEN_COMPRA_EK10" class="text-[10px] font-mono px-1.5 py-0.5 rounded bg-slate-100 text-slate-600">
                    OC {{ o.ORDEN_COMPRA_EK10 }}
                  </span>
                  <span class="text-[10px] text-slate-400 ml-auto">
                    {{ (detallePorNumero[o.NUMERO] || []).length }} insumos
                  </span>
                </div>
              </div>
            </div>

            <div v-if="ordenesFiltradas.length === 0" class="p-10 text-center text-xs text-slate-400">
              No hay órdenes que coincidan con ese filtro.
            </div>
          </div>
        </aside>

        <!-- Panel Derecho: Orden seleccionada -->
        <section
          class="lg:col-span-7 rounded-2xl border border-slate-200 bg-white p-4 sm:p-5 space-y-4 shadow-xs"
          :class="vistaMovil === 'detalle' ? 'block' : 'hidden lg:block'"
        >
          <template v-if="ordenActiva">
            <!-- Header Orden -->
            <div class="flex items-start justify-between gap-3 pb-3.5 border-b border-slate-100">
              <div class="min-w-0 space-y-1">
                <button
                  type="button"
                  @click="vistaMovil = 'lista'"
                  class="lg:hidden inline-flex items-center gap-1 text-xs font-semibold text-indigo-600 mb-1"
                >
                  <ArrowLeft class="w-3.5 h-3.5" />
                  <span>Volver a órdenes</span>
                </button>
                <div class="flex items-center gap-2 flex-wrap">
                  <span class="px-2.5 py-1 rounded-xl bg-indigo-600 text-white text-xs font-bold font-mono">
                    {{ ordenActiva.CC || 'EY0' }} · #{{ ordenActiva.NUMERO }}
                  </span>
                  <h2 class="text-sm font-extrabold text-slate-900 truncate">{{ ordenActiva.NOMBRE }}</h2>
                </div>
                <div class="flex items-center gap-2.5 text-xs text-slate-500">
                  <span>Total: <strong class="font-mono text-slate-800">{{ fmtMoneda(ordenActiva.TOTAL) }}</strong></span>
                  <span
                    class="px-2 py-0.5 rounded-full text-[10px] font-semibold border"
                    :class="badgeEstado(ordenActiva.ESTADO).cls"
                  >
                    {{ badgeEstado(ordenActiva.ESTADO).label }}
                  </span>
                </div>
              </div>

              <button
                type="button"
                @click="actualizarOrden(ordenActiva, { marcado_listo: !ordenActiva.marcado_listo })"
                class="px-3 py-1.5 rounded-xl border text-xs font-semibold inline-flex items-center gap-1.5 shrink-0 cursor-pointer transition-colors"
                :class="
                  ordenActiva.marcado_listo
                    ? 'bg-emerald-500 border-emerald-500 text-white'
                    : 'bg-slate-50 border-slate-200 text-slate-700 hover:bg-emerald-50 hover:border-emerald-200'
                "
              >
                <Check class="w-3.5 h-3.5" />
                <span>{{ ordenActiva.marcado_listo ? 'Lista' : 'Marcar lista' }}</span>
              </button>
            </div>

            <!-- Folios EK10 -->
            <div class="grid grid-cols-1 sm:grid-cols-3 gap-3">
              <div class="relative">
                <div class="flex items-center justify-between gap-2 mb-1">
                  <label class="text-[11px] font-semibold text-slate-500">Requisición EK10</label>
                  <div class="flex items-center gap-2">
                    <span
                      v-if="ordenActiva.requi_fija_puffy && !editandoRequi[ordenActiva.NUMERO]"
                      class="inline-flex items-center gap-1 text-[10px] font-semibold text-emerald-700"
                    >
                      <Lock class="w-3 h-3" />
                      Puffy
                    </span>
                    <button
                      v-if="requisicionesExistentes.length > 0"
                      type="button"
                      @click="mostrarRequisExistentes = !mostrarRequisExistentes; mostrarCompExistentes = false"
                      class="text-[10px] font-semibold text-indigo-600 hover:underline cursor-pointer"
                    >
                      Usar ({{ requisicionesExistentes.length }})
                    </button>
                  </div>
                </div>
                <div class="flex items-center gap-1.5">
                  <input
                    v-model="ordenActiva.REQUISICION_EK10"
                    :readonly="ordenActiva.requi_fija_puffy && !editandoRequi[ordenActiva.NUMERO]"
                    @blur="editandoRequi[ordenActiva.NUMERO] = false; actualizarOrden(ordenActiva, { REQUISICION_EK10: (ordenActiva.REQUISICION_EK10 || '').trim() })"
                    placeholder="EY0-000000..."
                    class="flex-1 min-w-0 px-3 py-2 rounded-xl border text-xs font-mono focus:outline-none focus:ring-2 focus:ring-indigo-500/20"
                    :class="
                      ordenActiva.requi_fija_puffy && !editandoRequi[ordenActiva.NUMERO]
                        ? 'bg-emerald-50/70 border-emerald-200 text-emerald-800 font-bold'
                        : 'bg-slate-50 border-slate-200 text-slate-800 focus:bg-white'
                    "
                  />
                  <button
                    v-if="ordenActiva.requi_fija_puffy && !editandoRequi[ordenActiva.NUMERO]"
                    type="button"
                    @click="editandoRequi[ordenActiva.NUMERO] = true"
                    class="px-2 py-2 rounded-xl border border-slate-200 bg-white hover:bg-slate-50 text-xs font-medium text-slate-600 cursor-pointer shrink-0"
                  >
                    Editar
                  </button>
                </div>

                <!-- Dropdown de requisiciones existentes para reutilizar en otra OC -->
                <div
                  v-if="mostrarRequisExistentes && requisicionesExistentes.length > 0"
                  class="absolute z-20 mt-1 w-full min-w-[230px] max-h-48 overflow-y-auto rounded-xl border border-indigo-200 bg-white shadow-lg p-1.5 space-y-1"
                >
                  <div class="flex items-center justify-between px-2 py-1 border-b border-slate-100">
                    <span class="text-[10px] font-bold uppercase text-slate-500">Reutilizar requisición</span>
                    <button
                      type="button"
                      @click="mostrarRequisExistentes = false"
                      class="text-slate-400 hover:text-slate-600 cursor-pointer"
                    >
                      <X class="w-3 h-3" />
                    </button>
                  </div>
                  <button
                    v-for="req in requisicionesExistentes"
                    :key="req.folio"
                    type="button"
                    @click="asignarRequiExistente(ordenActiva, req.folio)"
                    class="w-full text-left px-2.5 py-1.5 rounded-lg hover:bg-indigo-50 transition-colors cursor-pointer flex items-center justify-between gap-2"
                  >
                    <span class="font-mono text-xs font-bold text-indigo-700 shrink-0">{{ req.folio }}</span>
                    <span class="text-[10px] text-slate-500 truncate">de #{{ req.numero }} · {{ req.proveedor }}</span>
                  </button>
                </div>
              </div>

              <!-- Complemento (2da Requisición) -->
              <div class="relative">
                <div class="flex items-center justify-between gap-2 mb-1">
                  <label class="text-[11px] font-semibold text-slate-500">Complemento (2da Req)</label>
                  <button
                    v-if="requisicionesExistentes.length > 0"
                    type="button"
                    @click="mostrarCompExistentes = !mostrarCompExistentes; mostrarRequisExistentes = false"
                    class="text-[10px] font-semibold text-indigo-600 hover:underline cursor-pointer"
                  >
                    Usar ({{ requisicionesExistentes.length }})
                  </button>
                </div>
                <input
                  v-model="ordenActiva.COMPLEMENTO"
                  @blur="actualizarOrden(ordenActiva, { COMPLEMENTO: (ordenActiva.COMPLEMENTO || '').trim() })"
                  placeholder="2da requi (opcional)..."
                  class="w-full px-3 py-2 rounded-xl border text-xs font-mono focus:outline-none focus:ring-2 focus:ring-indigo-500/20"
                  :class="
                    ordenActiva.COMPLEMENTO
                      ? 'bg-sky-50/70 border-sky-200 text-sky-900 font-semibold'
                      : 'bg-slate-50 border-slate-200 text-slate-800 focus:bg-white'
                  "
                />

                <div
                  v-if="mostrarCompExistentes && requisicionesExistentes.length > 0"
                  class="absolute z-20 mt-1 w-full min-w-[230px] max-h-48 overflow-y-auto rounded-xl border border-indigo-200 bg-white shadow-lg p-1.5 space-y-1"
                >
                  <div class="flex items-center justify-between px-2 py-1 border-b border-slate-100">
                    <span class="text-[10px] font-bold uppercase text-slate-500">Usar como complemento</span>
                    <button
                      type="button"
                      @click="mostrarCompExistentes = false"
                      class="text-slate-400 hover:text-slate-600 cursor-pointer"
                    >
                      <X class="w-3 h-3" />
                    </button>
                  </div>
                  <button
                    v-for="req in requisicionesExistentes"
                    :key="`comp-${req.folio}`"
                    type="button"
                    @click="asignarCompExistente(ordenActiva, req.folio)"
                    class="w-full text-left px-2.5 py-1.5 rounded-lg hover:bg-indigo-50 transition-colors cursor-pointer flex items-center justify-between gap-2"
                  >
                    <span class="font-mono text-xs font-bold text-indigo-700 shrink-0">{{ req.folio }}</span>
                    <span class="text-[10px] text-slate-500 truncate">de #{{ req.numero }} · {{ req.proveedor }}</span>
                  </button>
                </div>
              </div>

              <div>
                <div class="flex items-center justify-between gap-2 mb-1">
                  <label class="text-[11px] font-semibold text-slate-500">Orden de Compra EK10</label>
                  <button
                    type="button"
                    @click="mostrarModalOc = true"
                    class="inline-flex items-center gap-1 text-[10px] font-bold text-indigo-600 hover:text-indigo-800 cursor-pointer"
                    title="Generar Orden de Compra por HTTP usando los datos de esta tarjeta"
                  >
                    <ShoppingCart class="w-3 h-3" />
                    <span>Generar OC</span>
                  </button>
                </div>
                <div class="flex items-center gap-1.5">
                  <input
                    v-model="ordenActiva.ORDEN_COMPRA_EK10"
                    :readonly="Boolean(ordenActiva.ORDEN_COMPRA_EK10) && !editandoOc[ordenActiva.NUMERO]"
                    @blur="editandoOc[ordenActiva.NUMERO] = false; actualizarOrden(ordenActiva, { ORDEN_COMPRA_EK10: (ordenActiva.ORDEN_COMPRA_EK10 || '').trim() })"
                    placeholder="EY0-000001..."
                    class="flex-1 min-w-0 px-3 py-2 rounded-xl border text-xs font-mono focus:outline-none focus:ring-2 focus:ring-indigo-500/20"
                    :class="
                      ordenActiva.ORDEN_COMPRA_EK10 && !editandoOc[ordenActiva.NUMERO]
                        ? 'bg-emerald-50/70 border-emerald-200 text-emerald-800 font-bold'
                        : 'bg-slate-50 border-slate-200 text-slate-800 focus:bg-white'
                    "
                  />
                  <button
                    v-if="ordenActiva.ORDEN_COMPRA_EK10 && !editandoOc[ordenActiva.NUMERO]"
                    type="button"
                    @click="editandoOc[ordenActiva.NUMERO] = true"
                    class="px-2 py-2 rounded-xl border border-slate-200 bg-white hover:bg-slate-50 text-xs font-medium text-slate-600 cursor-pointer shrink-0"
                  >
                    Editar
                  </button>
                  <button
                    v-else
                    type="button"
                    @click="mostrarModalOc = true"
                    class="px-2.5 py-2 rounded-xl bg-slate-900 hover:bg-slate-800 text-white text-xs font-semibold inline-flex items-center gap-1 cursor-pointer shrink-0"
                    title="Crear OC por HTTP con los datos de esta tarjeta"
                  >
                    <ShoppingCart class="w-3.5 h-3.5" />
                  </button>
                </div>
              </div>
            </div>

            <!-- Barra Puffy -->
            <div class="rounded-2xl border border-indigo-100 bg-indigo-50/50 p-3.5 space-y-3">
              <div class="flex flex-wrap items-center justify-between gap-2.5">
                <div class="space-y-0.5">
                  <div class="flex items-center gap-2 flex-wrap">
                    <div class="flex items-center gap-1.5 text-xs font-bold text-indigo-950">
                      <Bot class="w-4 h-4 text-indigo-600" />
                      <span>Crear Requisición en Puffy</span>
                    </div>
                    <div class="inline-flex rounded-lg bg-white border border-indigo-200/80 p-0.5 text-[10px] font-semibold">
                      <button
                        type="button"
                        @click="activarModoTextoLibre(ordenActiva, false)"
                        class="px-2 py-0.5 rounded-md transition-colors cursor-pointer"
                        :class="!puffyModoLibre[ordenActiva.NUMERO] ? 'bg-indigo-600 text-white' : 'text-slate-600 hover:text-indigo-700'"
                      >
                        Por selección
                      </button>
                      <button
                        type="button"
                        @click="activarModoTextoLibre(ordenActiva, true)"
                        class="px-2 py-0.5 rounded-md transition-colors cursor-pointer inline-flex items-center gap-1"
                        :class="puffyModoLibre[ordenActiva.NUMERO] ? 'bg-indigo-600 text-white' : 'text-slate-600 hover:text-indigo-700'"
                      >
                        <MessageSquarePlus class="w-3 h-3" />
                        <span>Texto libre</span>
                      </button>
                    </div>
                  </div>
                  <p v-if="!puffyModoLibre[ordenActiva.NUMERO]" class="text-[11px] text-slate-600">
                    {{ marcadosEnOrdenActiva.length }} de {{ detalleOrdenActiva.length }} insumos seleccionados
                    <template v-if="detalleOrdenActiva.length > 0">
                      ·
                      <button
                        type="button"
                        @click="marcarTodosOrden(marcadosEnOrdenActiva.length < detalleOrdenActiva.length)"
                        class="text-indigo-600 hover:underline font-semibold cursor-pointer"
                      >
                        {{ marcadosEnOrdenActiva.length < detalleOrdenActiva.length ? 'Marcar todos' : 'Desmarcar' }}
                      </button>
                    </template>
                  </p>
                  <p v-else class="text-[11px] text-slate-600">
                    Edita o suma cantidades libremente; al confirmar se asigna el folio a Requisición EK10.
                  </p>
                  <div v-if="!puffyModoLibre[ordenActiva.NUMERO] && marcadosEnOrdenActiva.length > 0" class="flex flex-wrap gap-1 pt-1">
                    <span
                      v-for="m in marcadosEnOrdenActiva"
                      :key="m.id"
                      class="px-1.5 py-0.5 rounded bg-white border border-indigo-200 text-indigo-700 font-mono text-[10px] font-semibold"
                    >
                      {{ limpiarInsumoCodigo(m.INSUMO) }} ({{ fmtNum(m.FALTA_EN_ARYVE > 0 ? m.FALTA_EN_ARYVE : m.CANTIDAD) }})
                    </span>
                  </div>
                </div>

                <button
                  type="button"
                  @click="prepararConPuffy(ordenActiva)"
                  :disabled="
                    puffyPorOrden[ordenActiva.NUMERO]?.preparando ||
                    (!puffyModoLibre[ordenActiva.NUMERO] && marcadosEnOrdenActiva.length === 0) ||
                    (puffyModoLibre[ordenActiva.NUMERO] && !(puffyTextoLibre[ordenActiva.NUMERO] || '').trim())
                  "
                  class="w-full sm:w-auto justify-center px-3.5 py-2.5 sm:py-2 rounded-xl bg-indigo-600 hover:bg-indigo-700 text-white text-xs font-semibold inline-flex items-center gap-1.5 cursor-pointer transition-colors disabled:opacity-45 disabled:pointer-events-none"
                >
                  <Loader2 v-if="puffyPorOrden[ordenActiva.NUMERO]?.preparando" class="w-3.5 h-3.5 animate-spin" />
                  <Sparkles v-else class="w-3.5 h-3.5" />
                  <span>{{ puffyModoLibre[ordenActiva.NUMERO] ? 'Enviar texto a Puffy' : 'Preparar en Puffy' }}</span>
                </button>
              </div>

              <!-- Área de texto libre para sumar cantidades o escribir instrucción libre -->
              <div v-if="puffyModoLibre[ordenActiva.NUMERO]" class="space-y-1.5">
                <div class="flex items-center justify-between">
                  <span class="text-[10px] font-semibold uppercase tracking-wider text-indigo-800">
                    Mensaje libre para Puffy
                  </span>
                  <button
                    type="button"
                    @click="prellenarTextoLibre(ordenActiva)"
                    class="text-[10px] font-semibold text-indigo-600 hover:underline cursor-pointer"
                  >
                    Prellenar con insumos de la orden
                  </button>
                </div>
                <textarea
                  v-model="puffyTextoLibre[ordenActiva.NUMERO]"
                  rows="4"
                  placeholder="Ej. puedes hacer una requisicion&#10;Obra: ADS, contratación MARY EK9_1...&#10;1031406, 5, 1.2.3"
                  class="w-full rounded-xl border border-indigo-200 bg-white px-3 py-2 text-xs font-mono text-slate-800 placeholder:text-slate-400 focus:outline-none focus:ring-2 focus:ring-indigo-500/20 focus:border-indigo-400"
                />
              </div>

              <!-- Respuesta Puffy -->
              <div
                v-if="puffyPorOrden[ordenActiva.NUMERO]?.abierto"
                class="rounded-xl border border-indigo-200 bg-white p-3 space-y-2.5 text-xs"
              >
                <div v-if="puffyPorOrden[ordenActiva.NUMERO]?.preparando" class="flex items-center gap-2 text-indigo-600 font-medium">
                  <Loader2 class="w-3.5 h-3.5 animate-spin" />
                  <span>Enviando insumos seleccionados a Puffy...</span>
                </div>
                <div v-else-if="puffyPorOrden[ordenActiva.NUMERO]?.error" class="text-rose-600 font-medium">
                  {{ puffyPorOrden[ordenActiva.NUMERO].error }}
                </div>
                <template v-else>
                  <div class="flex items-center justify-between gap-2">
                    <span class="font-semibold text-slate-700">Respuesta de Puffy</span>
                    <span
                      v-if="puffyPorOrden[ordenActiva.NUMERO]?.folio_tentativo"
                      class="px-2 py-0.5 rounded-full bg-indigo-50 border border-indigo-200 text-indigo-700 font-mono text-[11px] font-bold"
                    >
                      Tentativo: {{ puffyPorOrden[ordenActiva.NUMERO].folio_tentativo }}
                    </span>
                  </div>
                  <p class="text-[11px] text-slate-600 whitespace-pre-line leading-relaxed">
                    {{ puffyPorOrden[ordenActiva.NUMERO].respuesta }}
                  </p>
                  <div v-if="puffyPorOrden[ordenActiva.NUMERO]?.accion_id" class="flex justify-end pt-1">
                    <button
                      type="button"
                      @click="confirmarConPuffy(ordenActiva)"
                      :disabled="puffyPorOrden[ordenActiva.NUMERO]?.confirmando"
                      class="px-3.5 py-1.5 rounded-xl bg-emerald-600 hover:bg-emerald-700 text-white text-xs font-semibold inline-flex items-center gap-1.5 cursor-pointer disabled:opacity-60"
                    >
                      <Loader2 v-if="puffyPorOrden[ordenActiva.NUMERO]?.confirmando" class="w-3.5 h-3.5 animate-spin" />
                      <ThumbsUp v-else class="w-3.5 h-3.5" />
                      <span>Confirmar y fijar folio</span>
                    </button>
                  </div>
                </template>
              </div>
            </div>

            <!-- Insumos de la Orden -->
            <div class="space-y-2.5">
              <div class="flex items-center justify-between">
                <h3 class="text-xs font-bold text-slate-700">Insumos ({{ detalleOrdenActiva.length }})</h3>
              </div>

              <div class="max-h-[46vh] overflow-y-auto space-y-2 pr-0.5">
                <div
                  v-for="d in detalleOrdenActiva"
                  :key="d.id"
                  class="rounded-xl border border-slate-200 bg-slate-50/60 p-3 space-y-2.5 transition-colors"
                  :class="d.marcado_listo ? 'border-indigo-200 bg-white shadow-2xs' : ''"
                >
                  <div class="flex items-start justify-between gap-2.5">
                    <div class="flex items-start gap-2.5 min-w-0">
                      <button
                        type="button"
                        @click="d.marcado_listo = !d.marcado_listo; actualizarDetalle(d, { marcado_listo: d.marcado_listo })"
                        class="mt-0.5 w-5 h-5 rounded-md border flex items-center justify-center shrink-0 cursor-pointer transition-colors"
                        :class="
                          d.marcado_listo
                            ? 'bg-indigo-600 border-indigo-600 text-white'
                            : 'bg-white border-slate-300 text-transparent hover:border-indigo-400'
                        "
                        title="Seleccionar insumo para Puffy"
                      >
                        <Check class="w-3 h-3" />
                      </button>

                      <div class="min-w-0 space-y-1">
                        <div class="flex items-center gap-1.5 flex-wrap">
                          <span class="px-1.5 py-0.5 rounded-md bg-indigo-50 text-indigo-700 border border-indigo-100 font-mono text-[11px] font-bold">
                            {{ limpiarInsumoCodigo(d.INSUMO) }}
                          </span>
                          <span class="text-xs font-semibold text-slate-800">{{ d.DESCRIPCION }}</span>
                          <span
                            v-if="d.partida_seleccionada"
                            class="inline-flex items-center gap-1 px-2 py-0.5 rounded-md bg-emerald-50 text-emerald-700 border border-emerald-200 font-mono text-[10px] font-bold"
                          >
                            Partida {{ d.partida_seleccionada }}
                            <button type="button" @click="quitarPartida(d)" class="hover:text-rose-600 cursor-pointer">
                              <X class="w-3 h-3" />
                            </button>
                          </span>
                        </div>

                        <div class="flex items-center gap-3 flex-wrap text-[11px] text-slate-500">
                          <span>Cantidad: <strong class="font-mono text-slate-700">{{ fmtNum(d.CANTIDAD) }}</strong></span>
                          <span v-if="d.FALTA_EN_ARYVE > 0" class="text-rose-600 font-semibold">
                            Por pedir: <strong class="font-mono">{{ fmtNum(d.FALTA_EN_ARYVE) }}</strong>
                          </span>
                          <span>EK9: <strong class="font-mono text-slate-700">{{ fmtMoneda(d.PRECIO_EK9) }}</strong></span>
                          <span
                            v-if="d.PRECIO_EK10 !== null && Math.abs(d.PRECIO_EK10 - d.PRECIO_EK9) > 0.01"
                            class="font-semibold"
                            :class="d.PRECIO_EK10 > d.PRECIO_EK9 ? 'text-rose-600' : 'text-emerald-600'"
                          >
                            EK10: {{ fmtMoneda(d.PRECIO_EK10) }}
                          </span>
                        </div>
                      </div>
                    </div>

                    <button
                      type="button"
                      @click="consultarSaldoInsumo(d)"
                      class="px-2.5 py-1.5 rounded-lg border text-[11px] font-semibold inline-flex items-center gap-1.5 shrink-0 cursor-pointer transition-colors"
                      :class="
                        consultasPresupuesto[d.id]?.abierto
                          ? 'bg-indigo-600 text-white border-indigo-600'
                          : 'bg-white text-indigo-700 border-indigo-200 hover:bg-indigo-50'
                      "
                      title="Consultar saldo disponible en Reporte de Insumos"
                    >
                      <Loader2 v-if="consultasPresupuesto[d.id]?.cargando" class="w-3.5 h-3.5 animate-spin" />
                      <BarChart3 v-else class="w-3.5 h-3.5" />
                      <span class="hidden sm:inline">Saldo</span>
                    </button>
                  </div>

                  <!-- Panel Consulta Reporte de Insumos -->
                  <div
                    v-if="consultasPresupuesto[d.id]?.abierto"
                    class="rounded-xl border border-indigo-100 bg-white p-3 space-y-2 text-xs"
                  >
                    <div v-if="consultasPresupuesto[d.id]?.cargando" class="flex items-center gap-2 text-indigo-600 font-medium">
                      <Loader2 class="w-3.5 h-3.5 animate-spin" />
                      <span>Consultando partidas disponibles en {{ d.CC || ordenActiva.CC }}...</span>
                    </div>

                    <div v-else-if="consultasPresupuesto[d.id]?.error" class="text-rose-600 font-medium">
                      {{ consultasPresupuesto[d.id].error }}
                    </div>

                    <template v-else-if="consultasPresupuesto[d.id]?.data">
                      <div class="flex items-center justify-between gap-2">
                        <span class="text-[11px] font-bold text-slate-700">
                          Partidas disponibles en {{ consultasPresupuesto[d.id].data?.obra }} ({{ consultasPresupuesto[d.id].data?.total_encontrados }})
                        </span>
                        <div class="flex items-center gap-1.5">
                          <button
                            type="button"
                            @click="consultarSaldoInsumo(d, true)"
                            class="px-2 py-0.5 rounded-md border border-slate-200 bg-slate-50 hover:bg-slate-100 text-[10px] font-semibold text-slate-600 inline-flex items-center gap-1 cursor-pointer"
                          >
                            <RefreshCw class="w-2.5 h-2.5" />
                            En vivo
                          </button>
                          <button
                            type="button"
                            @click="consultasPresupuesto[d.id].abierto = false"
                            class="text-slate-400 hover:text-slate-600 cursor-pointer"
                          >
                            <X class="w-3.5 h-3.5" />
                          </button>
                        </div>
                      </div>

                      <div v-if="consultasPresupuesto[d.id].data?.total_encontrados === 0" class="text-[11px] text-slate-500">
                        Sin saldo encontrado para este insumo en la obra.
                      </div>

                      <div v-else class="space-y-1.5 max-h-44 overflow-y-auto">
                        <button
                          v-for="(p, idx) in consultasPresupuesto[d.id].data?.partidas"
                          :key="`${p.partida_codigo}_${idx}`"
                          type="button"
                          @click="elegirPartida(d, p)"
                          class="w-full text-left p-2.5 rounded-xl border transition-colors cursor-pointer space-y-1"
                          :class="
                            d.partida_seleccionada === p.partida_codigo
                              ? 'bg-indigo-50 border-indigo-400 ring-1 ring-indigo-400'
                              : p.es_recomendado && p.cubre
                                ? 'bg-emerald-50/70 border-emerald-200 hover:bg-emerald-50'
                                : 'bg-slate-50/70 border-slate-200 hover:bg-slate-100/70'
                          "
                        >
                          <div class="flex items-center justify-between gap-2 flex-wrap">
                            <div class="flex items-center gap-1.5 min-w-0">
                              <span class="px-1.5 py-0.5 rounded bg-indigo-600 text-white font-mono text-[10px] font-bold">
                                {{ p.partida_codigo }}
                              </span>
                              <span class="text-[11px] font-semibold text-slate-800 truncate">
                                {{ p.partida_nombre }}
                              </span>
                            </div>
                            <span
                              class="px-2 py-0.5 rounded-full text-[10px] font-semibold border shrink-0"
                              :class="
                                p.cubre
                                  ? 'bg-emerald-50 text-emerald-700 border-emerald-200'
                                  : 'bg-rose-50 text-rose-600 border-rose-200'
                              "
                            >
                              {{ p.es_recomendado && p.cubre ? 'Recomendada · Alcanza' : p.cubre ? 'Alcanza' : 'Insuficiente' }}
                            </span>
                          </div>
                          <div class="flex items-center gap-3 text-[10px] font-mono text-slate-500">
                            <span>Disponible: <strong class="text-indigo-700">{{ fmtNum(p.por_requisitar) }}</strong></span>
                            <span>Ppto: <strong class="text-slate-700">{{ fmtNum(p.presupuesto_real) }}</strong></span>
                            <span>Requisitado: <strong class="text-slate-700">{{ fmtNum(p.requisitado) }}</strong></span>
                          </div>
                        </button>
                      </div>
                    </template>
                  </div>
                </div>
              </div>
            </div>

            <!-- Nota rápida -->
            <div class="pt-2 border-t border-slate-100">
              <input
                v-model="ordenActiva.notas_usuario"
                @blur="actualizarOrden(ordenActiva, { notas_usuario: ordenActiva.notas_usuario })"
                placeholder="Nota rápida sobre esta orden (opcional)..."
                class="w-full px-3 py-1.5 rounded-xl border border-slate-200 bg-slate-50 text-xs text-slate-700 placeholder:text-slate-400 focus:outline-none focus:bg-white focus:border-indigo-400"
              />
            </div>
          </template>

          <div v-else class="py-16 text-center text-xs text-slate-400">
            Selecciona una orden de la lista para revisar sus insumos y preparar la requisición.
          </div>
        </section>
      </div>
    </template>
    <!-- Modal Generar OC desde la tarjeta -->
    <GenerarOcModal
      v-if="ordenActiva"
      :abierto="mostrarModalOc"
      :orden="ordenActiva"
      :detalles="detalleOrdenActiva"
      @cerrar="mostrarModalOc = false"
      @generada="onOcGeneradaDesdeModal"
    />
  </section>
</template>
