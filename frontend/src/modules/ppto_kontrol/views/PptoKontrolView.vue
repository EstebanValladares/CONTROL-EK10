<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import {
  AlertTriangle,
  CalendarClock,
  CheckCircle2,
  ChevronDown,
  ChevronLeft,
  ChevronRight,
  GitBranch,
  History,
  Layers,
  Loader2,
  RefreshCw,
  Search,
  ShieldAlert,
  Sparkles,
} from 'lucide-vue-next'
import {
  actualizarHilosEscaneo,
  consultarEstadoEscaneoPptoKontrol,
  consultarEstadoLimpieza,
  fetchCarteraHistorial,
  fetchDetalleGuardado,
  fetchHistorialObra,
  fetchNovedadesKontrol,
  fetchObrasKontrol,
  fetchTelemetriaPptoKontrol,
  generarExplosionObra,
  iniciarEscaneoPptoKontrol,
  iniciarLimpiezaObra,
  limpiarAsignacionNegativos,
  type EscanearPptoKontrolResponse,
  type FilaKontrol,
  type NovedadesKontrolResponse,
  type ObraKontrol,
  type ObjetivoLimpieza,
  type RegistroKontrolNuevo,
  type ResumenDiaObra,
  type DetalleGuardado,
  type TarjetaKontrol,
} from '../api'
import ProgramarEscaneoPanel from '../components/ProgramarEscaneoPanel.vue'

type FiltroVista = 'anomalias' | 'fraccionadas' | 'todas'
type TabVista = 'auditoria' | 'historial' | 'programar'

const tabActiva = ref<TabVista>('auditoria')
const bloquearPeticionesAryve = false
const progEstadoResumen = ref({ activo: false, enCurso: false, totalObras: 0 })
const obras = ref<ObraKontrol[]>([])
const loadingObras = ref(false)
const claveInput = ref('KB2')
const fechaDesde = ref('2026-12-24')
const fechaHasta = ref('')
const novedades = ref<NovedadesKontrolResponse | null>(null)
const loadingNovedades = ref(false)
const errorNovedades = ref('')
const obraSeleccionadaId = ref<number | null>(null)
const obraAuditoriaClave = ref<string>('')
const busquedaObraNovedad = ref('')
const loadingScan = ref(false)
const scanProgress = ref(0)
const scanMessage = ref('')
const errorMsg = ref('')
const resultado = ref<EscanearPptoKontrolResponse | null>(null)
const filtroVista = ref<FiltroVista>('anomalias')
const busquedaTexto = ref('')
let pollTimer: number | null = null
let activeScanSeq = 0

// ── Depuración / limpieza de negativos ──
const limpiandoFila = ref<Record<string, boolean>>({})
const limpiandoTodo = ref(false)
const limpiarProgress = ref(0)
const limpiarMessage = ref('')
const limpiarResumen = ref('')
const modalLimpiarAbierto = ref(false)
const modalLimpiarOrigen = ref<'auditoria' | 'historial'>('auditoria')
const modalLimpiarObra = ref<{ id_obra: number | null; clave: string }>({ id_obra: null, clave: '' })
const pendientesLimpiar = ref<ObjetivoLimpieza[]>([])
const totalNegativosPendientesModal = computed(() =>
  pendientesLimpiar.value.reduce((acc, o) => acc + (o.negativos_antes ?? 0), 0),
)
let cleanPollTimer: number | null = null

// ── Cartera e historial ──
const cartera = ref<ResumenDiaObra[]>([])
const totalNegativosCartera = ref(0)
const loadingCartera = ref(false)
const busquedaCartera = ref('')
const serie = ref<ResumenDiaObra[]>([])
const modoGrafica = ref<'semana' | 30 | 90>('semana')
const diasHistorial = ref(90)
const semanaOffset = ref(0)

function toIsoLocal(d: Date): string {
  const y = d.getFullYear()
  const m = String(d.getMonth() + 1).padStart(2, '0')
  const day = String(d.getDate()).padStart(2, '0')
  return `${y}-${m}-${day}`
}

function parseIsoLocal(iso: string): Date {
  const [y, m, d] = iso.split('-').map(Number)
  return new Date(y!, (m || 1) - 1, d || 1)
}

function sumarDias(iso: string, n: number): string {
  const d = parseIsoLocal(iso)
  d.setDate(d.getDate() + n)
  return toIsoLocal(d)
}

const hoyStr = toIsoLocal(new Date())
const diaSeleccionado = ref<string>(hoyStr)

const DIAS_LABELS = [
  { corto: 'L', nombre: 'Lunes' },
  { corto: 'M', nombre: 'Martes' },
  { corto: 'M', nombre: 'Miércoles' },
  { corto: 'J', nombre: 'Jueves' },
  { corto: 'V', nombre: 'Viernes' },
  { corto: 'S', nombre: 'Sábado' },
  { corto: 'D', nombre: 'Domingo' },
]

const lunesActual = computed(() => {
  const d = parseIsoLocal(hoyStr)
  const dow = (d.getDay() + 6) % 7 // 0=Lunes ... 6=Domingo
  d.setDate(d.getDate() - dow + semanaOffset.value * 7)
  return toIsoLocal(d)
})

const semanaDias = computed(() => {
  const byFecha = new Map(serie.value.map((p) => [p.fecha, p]))
  return DIAS_LABELS.map((dl, i) => {
    const fecha = sumarDias(lunesActual.value, i)
    return {
      idx: i,
      corto: dl.corto,
      nombre: dl.nombre,
      fecha,
      esHoy: fecha === hoyStr,
      esFuturo: fecha > hoyStr,
      data: byFecha.get(fecha) ?? null,
    }
  })
})

const rangoSemanaTexto = computed(() => {
  const ini = semanaDias.value[0]?.fecha
  const fin = semanaDias.value[6]?.fecha
  if (!ini || !fin) return ''
  return `${fmtDia(ini)} – ${fmtDia(fin)}`
})

const diaSelInfo = computed(() => {
  return semanaDias.value.find((d) => d.fecha === diaSeleccionado.value) ?? semanaDias.value.find((d) => d.esHoy) ?? semanaDias.value[0] ?? null
})

function cambiarSemana(delta: number) {
  const next = semanaOffset.value + delta
  if (next > 0) return
  semanaOffset.value = next
  const target = next === 0 ? hoyStr : sumarDias(lunesActual.value, 0)
  diaSeleccionado.value = target
}

function fmtTiempo(seg: number | undefined | null): string {
  if (seg === undefined || seg === null || Number.isNaN(Number(seg))) return ''
  return `${Number(seg).toFixed(1)}s`
}
const detalleGuardado = ref<DetalleGuardado | null>(null)
const loadingDetalle = ref(false)
const filtroDetalle = ref('')
const filtroTipoHistorial = ref<'todos' | number>('todos')
const tabDetalleHistorial = ref<'tarjetas' | 'negativos' | 'corregidos'>('negativos')

function esInsumoTipo1(clave?: string | null, esTipo1?: boolean): boolean {
  if (typeof esTipo1 === 'boolean') return esTipo1
  const c = String(clave ?? '').trim()
  return c.startsWith('1')
}

function tipoInsumoDigito(clave?: string | null, tipo?: number): number {
  if (typeof tipo === 'number' && tipo > 0) return tipo
  const c = String(clave ?? '').trim()
  return c && /^\d/.test(c) ? Number(c[0]) : 0
}

function negativosTipo1Fila(f: FilaKontrol): number {
  if (f.suministros_negativos && f.suministros_negativos.length > 0) {
    return f.suministros_negativos.filter((sn) => esInsumoTipo1(sn.clave, sn.es_tipo_1)).length
  }
  return f.suministros_negativos_tipo1_count ?? 0
}

const totalNegativosTipo1Resultado = computed(() => {
  if (!resultado.value) return 0
  let total = 0
  for (const t of resultado.value.tarjetas) {
    for (const f of t.filas) {
      total += negativosTipo1Fila(f)
    }
  }
  return total
})

const conteoHistorialTipos = computed(() => {
  const lista = detalleGuardado.value?.detalle ?? []
  let tipo1 = 0
  let todos = 0
  const porTipo = new Map<number, number>()
  for (const t of lista) {
    for (const n of t.negativos) {
      todos += 1
      if (esInsumoTipo1(n.clave)) tipo1 += 1
      const dig = tipoInsumoDigito(n.clave)
      if (dig > 0) porTipo.set(dig, (porTipo.get(dig) ?? 0) + 1)
    }
  }
  const tipos = Array.from(porTipo.entries())
    .sort((a, b) => a[0] - b[0])
    .map(([tipo, count]) => ({ tipo, count }))
  return { tipo1, todos, tipos }
})
const obraHistorial = ref('')
const carteraAbierta = ref(false)
const dropdownObrasAbierto = ref(false)
const carteraTop5 = computed(() => carteraFiltrada.value.slice(0, 5))

function cerrarDropdownDelay() {
  window.setTimeout(() => {
    dropdownObrasAbierto.value = false
  }, 150)
}

const detalleFiltrado = computed(() => {
  const lista = detalleGuardado.value?.detalle ?? []
  const q = filtroDetalle.value.trim().toLowerCase()
  const resultadoLista: typeof lista = []

  for (const t of lista) {
    const tipoSel = filtroTipoHistorial.value
    if (tipoSel !== 'todos') {
      const tieneTipo = t.negativos.some((n) => tipoInsumoDigito(n.clave) === tipoSel)
      if (!tieneTipo) continue
    }
    const baseNegs = t.negativos
    if (baseNegs.length === 0) continue

    if (!q) {
      resultadoLista.push({ ...t, negativos: baseNegs })
      continue
    }

    const matchTarjeta =
      (t.codigo ?? '').toLowerCase().includes(q) || (t.nombre ?? '').toLowerCase().includes(q)
    const negsMatch = matchTarjeta
      ? baseNegs
      : baseNegs.filter(
          (n) => (n.clave ?? '').toLowerCase().includes(q) || (n.nombre ?? '').toLowerCase().includes(q),
        )

    if (negsMatch.length > 0) {
      resultadoLista.push({ ...t, negativos: negsMatch })
    }
  }
  return resultadoLista
})

const corregidosAgrupados = computed(() => {
  const lista = detalleGuardado.value?.corregidos ?? []
  const q = filtroDetalle.value.trim().toLowerCase()
  const filtered = q
    ? lista.filter(
        (c) =>
          (c.codigo ?? '').toLowerCase().includes(q) ||
          (c.tarjeta_nombre ?? '').toLowerCase().includes(q) ||
          (c.clave ?? '').toLowerCase().includes(q) ||
          (c.nombre ?? '').toLowerCase().includes(q),
      )
    : lista
  const map = new Map<string, { id_wbs: number; codigo: string; nombre: string; items: typeof filtered }>()
  for (const c of filtered) {
    const key = String(c.id_wbs || c.codigo)
    let entry = map.get(key)
    if (!entry) {
      entry = { id_wbs: c.id_wbs, codigo: c.codigo, nombre: c.tarjeta_nombre, items: [] }
      map.set(key, entry)
    }
    entry.items.push(c)
  }
  return Array.from(map.values())
})

const serieInvertida = computed(() => [...serie.value].reverse())

type CarteraItem = ResumenDiaObra & { es_api?: boolean; id_obra_api?: number }

const carteraCombinada = computed<CarteraItem[]>(() => {
  const existentes = new Set(cartera.value.map((o) => o.clave.toUpperCase()))
  const base: CarteraItem[] = cartera.value.map((o) => ({ ...o }))
  for (const nov of novedadesAgrupadasPorObra.value) {
    const cl = nov.clave.toUpperCase()
    if (!cl || cl.startsWith('ID ') || existentes.has(cl)) continue
    existentes.add(cl)
    base.push({
      clave: nov.clave,
      nombre: nov.nombre,
      fecha: fechaDesde.value || '2026-12-24',
      total_tarjetas: nov.total_tarjetas,
      total_fraccionadas: 0,
      tarjetas_con_negativos: 0,
      total_suministros_negativos: 0,
      nuevos: nov.total_registros,
      resueltos: 0,
      es_api: true,
      id_obra_api: nov.id_obra,
    })
  }
  return base
})

const carteraFiltrada = computed(() => {
  const q = busquedaCartera.value.trim().toLowerCase()
  if (!q) return carteraCombinada.value
  return carteraCombinada.value.filter(
    (o) => o.clave.toLowerCase().includes(q) || (o.nombre ?? '').toLowerCase().includes(q),
  )
})

const obraHistorialNovedad = computed(() => {
  if (!obraHistorial.value) return null
  const cl = obraHistorial.value.toUpperCase()
  return novedadesAgrupadasPorObra.value.find((n) => n.clave.toUpperCase() === cl) ?? null
})

const chartSemana = computed(() => {
  const dias = semanaDias.value
  const W = 420
  const H = 190
  const PL = 38
  const PR = 20
  const PT = 22
  const PB = 26
  const conDatos = dias.filter((d) => d.data !== null)
  const xAt = (i: number) => PL + (i * (W - PL - PR)) / 6
  if (conDatos.length === 0) {
    return { W, H, PL, PR, PT, PB, hasData: false, coords: [], line: '', area: '', grid: [], xAt }
  }
  const vals = conDatos.map((d) => d.data!.total_suministros_negativos)
  const rawMax = Math.max(...vals)
  const rawMin = Math.min(...vals)
  const pad = Math.max(5, Math.round((rawMax - rawMin) * 0.2))
  const minV = Math.max(0, rawMin - pad)
  const maxV = Math.max(minV + 1, rawMax + pad)
  const range = maxV - minV
  const yAt = (v: number) => H - PB - ((v - minV) / range) * (H - PT - PB)
  const coords = conDatos.map((d) => ({
    x: xAt(d.idx),
    y: yAt(d.data!.total_suministros_negativos),
    dia: d,
    p: d.data!,
  }))
  const line = coords.map((c) => `${c.x.toFixed(1)},${c.y.toFixed(1)}`).join(' ')
  const area = coords.length > 1
    ? `${coords[0]!.x.toFixed(1)},${H - PB} ${line} ${coords[coords.length - 1]!.x.toFixed(1)},${H - PB}`
    : ''
  const grid = [maxV, Math.round((maxV + minV) / 2), minV].map((v) => ({ v, y: yAt(v) }))
  return { W, H, PL, PR, PT, PB, hasData: true, coords, line, area, grid, xAt }
})

const chart = computed(() => {
  const pts = serie.value
  const W = 420
  const H = 200
  const PL = 38
  const PR = 18
  const PT = 22
  const PB = 28
  if (pts.length === 0) return null
  const vals = pts.map((p) => p.total_suministros_negativos)
  const rawMax = Math.max(...vals)
  const rawMin = Math.min(...vals)
  const pad = Math.max(5, Math.round((rawMax - rawMin) * 0.15))
  const minV = Math.max(0, rawMin - pad)
  const maxV = Math.max(minV + 1, rawMax + pad)
  const range = maxV - minV
  const x = (i: number) => (pts.length === 1 ? (PL + W - PR) / 2 : PL + (i * (W - PL - PR)) / (pts.length - 1))
  const y = (v: number) => H - PB - ((v - minV) / range) * (H - PT - PB)
  const coords = pts.map((p, i) => ({ x: x(i), y: y(p.total_suministros_negativos), p }))
  const line = coords.map((c) => `${c.x.toFixed(1)},${c.y.toFixed(1)}`).join(' ')
  const area = `${coords[0]!.x.toFixed(1)},${H - PB} ${line} ${coords[coords.length - 1]!.x.toFixed(1)},${H - PB}`
  const grid = [maxV, Math.round((maxV + minV) / 2), minV].map((v) => ({ v, y: y(v) }))
  return { W, H, PL, PR, PT, PB, line, area, coords, grid, showLabels: pts.length <= 12 }
})

async function cargarCartera() {
  loadingCartera.value = true
  try {
    const r = await fetchCarteraHistorial()
    cartera.value = r.obras
    totalNegativosCartera.value = r.total_negativos
    if (!obraHistorial.value && r.obras.length > 0) {
      seleccionarObra(r.obras[0]!.clave)
    }
  } catch {
    cartera.value = []
  } finally {
    loadingCartera.value = false
  }
}

async function cargarSerie(clave: string) {
  try {
    serie.value = await fetchHistorialObra(clave, diasHistorial.value)
  } catch {
    serie.value = []
  }
}

const semanaTieneRegistros = computed(() => semanaDias.value.some((d) => d.data !== null))

function irAUltimoRegistroSemana() {
  const ultima = serieInvertida.value[0]?.fecha || detalleGuardado.value?.fecha
  if (!ultima) return
  const hoyD = parseIsoLocal(hoyStr)
  const ultD = parseIsoLocal(ultima)
  const dowHoy = (hoyD.getDay() + 6) % 7
  const dowUlt = (ultD.getDay() + 6) % 7
  hoyD.setDate(hoyD.getDate() - dowHoy)
  ultD.setDate(ultD.getDate() - dowUlt)
  const diffWeeks = Math.round((ultD.getTime() - hoyD.getTime()) / (7 * 24 * 60 * 60 * 1000))
  semanaOffset.value = Math.min(0, diffWeeks)
  diaSeleccionado.value = ultima
}

function seleccionarObra(clave: string) {
  obraHistorial.value = clave
  claveInput.value = clave
  filtroDetalle.value = ''
  tabDetalleHistorial.value = 'negativos'
  carteraAbierta.value = false
  dropdownObrasAbierto.value = false
  void cargarSerie(clave)
  detalleGuardado.value = null
  loadingDetalle.value = true
  fetchDetalleGuardado(clave)
    .then((d) => {
      if (obraHistorial.value === clave) detalleGuardado.value = d
    })
    .catch(() => {})
    .finally(() => {
      if (obraHistorial.value === clave) loadingDetalle.value = false
    })
}

function abrirHistorial() {
  tabActiva.value = 'historial'
  if (cartera.value.length === 0 && !loadingCartera.value) {
    void cargarCartera()
  } else if (!obraHistorial.value && cartera.value.length > 0) {
    seleccionarObra(cartera.value[0]!.clave)
  }
}

function abrirHistorialDesdeProgramar(clave: string) {
  tabActiva.value = 'historial'
  void cargarCartera().then(() => {
    seleccionarObra(clave)
  })
}

function irAEscanearEnVivo(clave: string) {
  claveInput.value = clave
  tabActiva.value = 'auditoria'
  void ejecutarEscaneo()
}

function fmtDia(f: string): string {
  const [, m, d] = f.split('-')
  return `${d}/${m}`
}

const tarjetasFiltradas = computed<TarjetaKontrol[]>(() => {
  const lista = resultado.value?.tarjetas ?? []
  const q = busquedaTexto.value.trim().toLowerCase()

  return lista.filter((t) => {
    if (filtroVista.value === 'anomalias' && !t.tiene_anomalia) return false
    if (filtroVista.value === 'fraccionadas' && !t.fraccionada) return false

    if (!q) return true
    return (
      t.codigo.toLowerCase().includes(q) ||
      t.clave.toLowerCase().includes(q) ||
      t.nombre.toLowerCase().includes(q) ||
      t.frente.toLowerCase().includes(q) ||
      t.partida.toLowerCase().includes(q) ||
      t.motivos.some((m) => m.toLowerCase().includes(q))
    )
  })
})

interface GrupoPartida {
  key: string
  codigo: string
  nombre: string
  tarjetas: TarjetaKontrol[]
}

interface GrupoFrente {
  key: string
  codigo: string
  nombre: string
  totalTarjetas: number
  partidas: GrupoPartida[]
}

const frentesColapsados = ref<Record<string, boolean>>({})
const suministrosAbiertos = ref<Record<string, boolean>>({})

function toggleFrente(key: string) {
  frentesColapsados.value[key] = !frentesColapsados.value[key]
}

function toggleSuministros(idWbs: number, fila: number) {
  const k = `${idWbs}-${fila}`
  suministrosAbiertos.value[k] = !suministrosAbiertos.value[k]
}

function isSuministrosAbierto(idWbs: number, fila: number): boolean {
  return Boolean(suministrosAbiertos.value[`${idWbs}-${fila}`])
}

function splitCodigoNombre(texto: string, fallbackCodigo: string): { codigo: string; nombre: string } {
  const clean = (texto || '').trim()
  if (!clean) return { codigo: fallbackCodigo, nombre: '' }
  const idx = clean.indexOf(' ')
  if (idx === -1) return { codigo: clean, nombre: '' }
  return { codigo: clean.slice(0, idx), nombre: clean.slice(idx + 1).trim() }
}

const gruposPorFrente = computed<GrupoFrente[]>(() => {
  const frentesMap = new Map<string, { frente: GrupoFrente; partidasMap: Map<string, GrupoPartida> }>()

  for (const t of tarjetasFiltradas.value) {
    const partes = t.codigo.split('.')
    const codFrenteFallback = partes.length >= 2 ? `${partes[0]}.${partes[1]}` : partes[0] || 'SIN'
    const codPartidaFallback = partes.length >= 3 ? `${partes[0]}.${partes[1]}.${partes[2]}` : codFrenteFallback

    const fInfo = splitCodigoNombre(t.frente, codFrenteFallback)
    const pInfo = splitCodigoNombre(t.partida, codPartidaFallback)

    const fKey = fInfo.codigo || codFrenteFallback
    const pKey = pInfo.codigo || codPartidaFallback

    let fEntry = frentesMap.get(fKey)
    if (!fEntry) {
      fEntry = {
        frente: {
          key: fKey,
          codigo: fInfo.codigo,
          nombre: fInfo.nombre,
          totalTarjetas: 0,
          partidas: [],
        },
        partidasMap: new Map(),
      }
      frentesMap.set(fKey, fEntry)
    }

    let pEntry = fEntry.partidasMap.get(pKey)
    if (!pEntry) {
      pEntry = {
        key: pKey,
        codigo: pInfo.codigo,
        nombre: pInfo.nombre,
        tarjetas: [],
      }
      fEntry.partidasMap.set(pKey, pEntry)
      fEntry.frente.partidas.push(pEntry)
    }

    pEntry.tarjetas.push(t)
    fEntry.frente.totalTarjetas += 1
  }

  return Array.from(frentesMap.values()).map((x) => x.frente)
})

function fmtMoney(val: number | undefined | null): string {
  const n = Number(val ?? 0)
  return n.toLocaleString('es-MX', {
    style: 'currency',
    currency: 'MXN',
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  })
}

function fmtQty(val: number | undefined | null): string {
  const n = Number(val ?? 0)
  if (n > 0 && n < 0.0001) return n.toFixed(8)
  return n.toLocaleString('es-MX', { minimumFractionDigits: 0, maximumFractionDigits: 4 })
}

function fmtFecha(iso: string | undefined): string {
  if (!iso) return '—'
  const d = new Date(iso)
  return Number.isNaN(d.getTime())
    ? iso
    : d.toLocaleString('es-MX', { dateStyle: 'short', timeStyle: 'short' })
}

async function cargarObras() {
  loadingObras.value = true
  try {
    obras.value = await fetchObrasKontrol()
  } catch {
    // El usuario aún puede escribir la clave manualmente
  } finally {
    loadingObras.value = false
  }
}

function detenerPolling() {
  if (pollTimer !== null) {
    window.clearTimeout(pollTimer)
    pollTimer = null
  }
  if (cleanPollTimer !== null) {
    window.clearTimeout(cleanPollTimer)
    cleanPollTimer = null
  }
}

function keyFila(idWbs: number, idAsignacion: number | null): string {
  return `${idWbs}-${idAsignacion ?? 'none'}`
}

function recalcularResumenLocal() {
  if (!resultado.value) return
  let totalAnomalias = 0
  let totalNeg = 0
  for (const t of resultado.value.tarjetas) {
    let tNeg = 0
    const motivos: string[] = []
    for (const f of t.filas) {
      const c = f.suministros_negativos_count ?? 0
      if (c > 0) {
        tNeg += c
        motivos.push(`#${f.fila} ${f.tipo_kontrol || 'CONTRATO'}: ${c} en negativo`)
      }
    }
    t.total_suministros_negativos = tNeg
    t.monto_negativo = tNeg
    t.tiene_anomalia = tNeg > 0
    t.motivos = motivos
    if (tNeg > 0) {
      totalAnomalias += 1
      totalNeg += tNeg
    }
  }
  resultado.value.resumen.total_anomalias = totalAnomalias
  resultado.value.resumen.total_suministros_negativos = totalNeg
  resultado.value.resumen.monto_negativo_total = totalNeg
}

async function limpiarFila(tarjeta: TarjetaKontrol, fila: FilaKontrol) {
  if (bloquearPeticionesAryve) return
  if (fila.id_asignacion == null) return
  const tipo1Count = negativosTipo1Fila(fila)
  if (tipo1Count === 0) return
  const k = keyFila(tarjeta.id_wbs, fila.id_asignacion)
  if (limpiandoFila.value[k]) return

  limpiandoFila.value[k] = true
  errorMsg.value = ''
  limpiarResumen.value = ''
  try {
    const res = await limpiarAsignacionNegativos({
      id_wbs: tarjeta.id_wbs,
      id_asignacion: fila.id_asignacion,
      id_tabulador: fila.id_tabulador ?? tarjeta.id_tabulador ?? resultado.value?.id_tabulador ?? null,
      id_obra: resultado.value?.obra.id_obra ?? null,
      negativos_antes: tipo1Count,
    })
    const despues = res.negativos_despues ?? (res.ok ? 0 : fila.suministros_negativos_count ?? 0)
    fila.suministros_negativos_count = despues
    if (despues === 0) {
      fila.suministros_negativos = []
      fila.flags = fila.flags.filter((fl) => fl !== 'SUMINISTROS_NEGATIVOS')
    }
    recalcularResumenLocal()
    limpiarResumen.value = res.ok
      ? `${tarjeta.codigo} #${fila.fila}: ${res.resueltos} negativo(s) limpiado(s) en ${res.duracion_segundos}s.`
      : `${tarjeta.codigo} #${fila.fila}: aún quedan ${despues} negativo(s) tras guardar.`
  } catch (err) {
    errorMsg.value = err instanceof Error ? err.message : 'Error al limpiar negativos de la asignación.'
  } finally {
    limpiandoFila.value[k] = false
  }
}

async function limpiarTodosLosNegativos() {
  if (bloquearPeticionesAryve) return
  if (!resultado.value || limpiandoTodo.value) return
  const objetivos: ObjetivoLimpieza[] = []
  for (const t of resultado.value.tarjetas) {
    for (const f of t.filas) {
      const tipo1Count = negativosTipo1Fila(f)
      if (tipo1Count > 0 && f.id_asignacion != null) {
        objetivos.push({
          id_wbs: t.id_wbs,
          id_asignacion: f.id_asignacion,
          id_tabulador: f.id_tabulador ?? t.id_tabulador ?? resultado.value.id_tabulador ?? null,
          codigo: `${t.codigo} #${f.fila}`,
          nombre: t.nombre,
          negativos_antes: tipo1Count,
        })
      }
    }
  }
  if (objetivos.length === 0) return
  pendientesLimpiar.value = objetivos
  modalLimpiarOrigen.value = 'auditoria'
  modalLimpiarObra.value = {
    id_obra: resultado.value.obra.id_obra,
    clave: resultado.value.obra.clave,
  }
  modalLimpiarAbierto.value = true
}

function objetivosTipo1DesdeHistorial(
  tarjetas: DetalleGuardado['detalle'],
): ObjetivoLimpieza[] {
  const objetivos: ObjetivoLimpieza[] = []
  const tabGlobal = detalleGuardado.value?.id_tabulador ?? null
  for (const t of tarjetas) {
    const porFila = new Map<
      string,
      { fila: number; id_asignacion: number | null; id_tabulador: number | null; count: number }
    >()
    for (const n of t.negativos) {
      if (!esInsumoTipo1(n.clave)) continue
      const filaNum = Number(n.fila || 1)
      const key = `${n.id_asignacion ?? 'f'}-${filaNum}`
      const actual = porFila.get(key)
      if (actual) {
        actual.count += 1
      } else {
        porFila.set(key, {
          fila: filaNum,
          id_asignacion: n.id_asignacion ?? null,
          id_tabulador: n.id_tabulador ?? tabGlobal,
          count: 1,
        })
      }
    }
    for (const f of porFila.values()) {
      objetivos.push({
        id_wbs: t.id_wbs,
        id_asignacion: f.id_asignacion,
        fila: f.fila,
        id_tabulador: f.id_tabulador,
        codigo: `${t.codigo} #${f.fila}`,
        nombre: t.nombre,
        negativos_antes: f.count,
      })
    }
  }
  return objetivos
}

function limpiarTipo1DesdeHistorial(tarjeta?: DetalleGuardado['detalle'][number]) {
  if (bloquearPeticionesAryve) return
  if (!detalleGuardado.value || limpiandoTodo.value) return
  const fuente = tarjeta ? [tarjeta] : detalleGuardado.value.detalle
  const objetivos = objetivosTipo1DesdeHistorial(fuente)
  if (objetivos.length === 0) return

  pendientesLimpiar.value = objetivos
  modalLimpiarOrigen.value = 'historial'
  modalLimpiarObra.value = {
    id_obra: detalleGuardado.value.id_obra ?? null,
    clave: detalleGuardado.value.clave,
  }
  modalLimpiarAbierto.value = true
}

const generandoExplosion = ref(false)

async function generarExplosionDesdeHistorial() {
  if (bloquearPeticionesAryve) return
  if (generandoExplosion.value) return
  const targetClave = detalleGuardado.value?.clave ?? obraHistorialNovedad.value?.clave
  const targetId = detalleGuardado.value?.id_obra ?? obraHistorialNovedad.value?.id_obra ?? null
  if (!targetClave) return
  generandoExplosion.value = true
  try {
    const res = await generarExplosionObra({
      id_obra: targetId,
      clave_obra: targetClave,
    })
    errorMsg.value = ''
    limpiarMessage.value = `Explosión generada para ${res.clave} (Tabulador ${res.id_tabulador}) en ${res.duracion_segundos}s.`
  } catch (err) {
    errorMsg.value = err instanceof Error ? err.message : 'Error generando explosión en Aryve.'
  } finally {
    generandoExplosion.value = false
  }
}

function auditarObraDesdeHistorial(clave: string) {
  claveInput.value = clave
  tabActiva.value = 'auditoria'
  void ejecutarEscaneo()
}

function cerrarModalLimpiar() {
  if (limpiandoTodo.value) return
  modalLimpiarAbierto.value = false
}

async function confirmarLimpiezaModal() {
  if (bloquearPeticionesAryve) return
  if (limpiandoTodo.value || pendientesLimpiar.value.length === 0) return
  if (modalLimpiarOrigen.value === 'auditoria' && !resultado.value) return
  const objetivos = [...pendientesLimpiar.value]
  const origen = modalLimpiarOrigen.value
  const obraMeta = { ...modalLimpiarObra.value }
  modalLimpiarAbierto.value = false

  limpiandoTodo.value = true
  limpiarProgress.value = 5
  limpiarMessage.value = `Iniciando limpieza de ${objetivos.length} asignación(es)...`
  limpiarResumen.value = ''
  errorMsg.value = ''

  try {
    const start = await iniciarLimpiezaObra(
      obraMeta.id_obra,
      obraMeta.clave,
      objetivos,
    )
    const poll = async () => {
      try {
        const st = await consultarEstadoLimpieza(start.job_id)
        limpiarProgress.value = st.progress ?? limpiarProgress.value
        limpiarMessage.value = st.message || limpiarMessage.value
        if (st.status === 'done' && st.result) {
          limpiandoTodo.value = false
          limpiarProgress.value = 100
          const r = st.result
          limpiarResumen.value = `Limpieza terminada en ${r.duracion_segundos}s: ${r.limpiadas}/${r.total} asignación(es) guardadas (${r.negativos_resueltos} negativo(s) enviados)${r.fallidas ? `, ${r.fallidas} con error` : ''}.`

          if (origen === 'auditoria' && resultado.value) {
            for (const d of r.detalles) {
              const t = resultado.value.tarjetas.find((x) => x.id_wbs === d.id_wbs)
              const f = t?.filas.find((x) => x.id_asignacion === d.id_asignacion)
              if (!f) continue
              if (d.ok && !d.verificado) {
                f.suministros_negativos_count = 0
                f.suministros_negativos = []
                f.flags = f.flags.filter((fl) => fl !== 'SUMINISTROS_NEGATIVOS')
              } else if (d.negativos_despues != null) {
                f.suministros_negativos_count = d.negativos_despues
                if (d.negativos_despues === 0) {
                  f.suministros_negativos = []
                  f.flags = f.flags.filter((fl) => fl !== 'SUMINISTROS_NEGATIVOS')
                }
              }
            }
            recalcularResumenLocal()
            void ejecutarEscaneo(true)
          } else if (origen === 'historial' && detalleGuardado.value) {
            const wbsLimpiados = new Set(r.detalles.filter((d) => d.ok).map((d) => d.id_wbs))
            for (const t of detalleGuardado.value.detalle) {
              if (wbsLimpiados.has(t.id_wbs)) {
                t.negativos = t.negativos.filter((n) => !esInsumoTipo1(n.clave))
              }
            }
            detalleGuardado.value.detalle = detalleGuardado.value.detalle.filter(
              (t) => t.negativos.length > 0,
            )
          }
          return
        }
        if (st.status === 'error') {
          limpiandoTodo.value = false
          errorMsg.value = st.error || st.message || 'Error durante la limpieza.'
          return
        }
        cleanPollTimer = window.setTimeout(poll, 1200)
      } catch (err) {
        limpiandoTodo.value = false
        errorMsg.value = err instanceof Error ? err.message : 'Error consultando progreso de limpieza.'
      }
    }
    cleanPollTimer = window.setTimeout(poll, 900)
  } catch (err) {
    limpiandoTodo.value = false
    errorMsg.value = err instanceof Error ? err.message : 'No se pudo iniciar la limpieza.'
  }
}

async function ejecutarEscaneo(conservarBannerLimpieza = false) {
  if (bloquearPeticionesAryve) return
  const clave = claveInput.value.trim()
  if (!clave) {
    errorMsg.value = 'Ingresa o selecciona la clave de una obra (ej. KB2 o KB3).'
    return
  }
  detenerPolling()
  const seq = ++activeScanSeq
  loadingScan.value = true
  scanProgress.value = 5
  scanMessage.value = `Iniciando escaneo de ${clave.toUpperCase()}...`
  errorMsg.value = ''
  if (!conservarBannerLimpieza) {
    limpiarResumen.value = ''
  }

  try {
    const start = await iniciarEscaneoPptoKontrol(clave, false, {
      desde: fechaDesde.value || undefined,
      hasta: fechaHasta.value || undefined,
      incremental: true,
    })
    if (seq !== activeScanSeq) return
    scanMessage.value = start.message || scanMessage.value

    const poll = async () => {
      if (seq !== activeScanSeq) return
      try {
        const st = await consultarEstadoEscaneoPptoKontrol(start.job_id)
        if (seq !== activeScanSeq) return
        scanProgress.value = st.progress ?? scanProgress.value
        scanMessage.value = st.message || scanMessage.value

        if (st.status === 'done' && st.result) {
          resultado.value = st.result
          loadingScan.value = false
          scanProgress.value = 100
          void cargarCartera()
          void cargarSerie(st.result.obra.clave)
          return
        }
        if (st.status === 'error') {
          errorMsg.value = st.error || st.message || 'No se pudo completar el escaneo.'
          loadingScan.value = false
          return
        }
        pollTimer = window.setTimeout(poll, 1500)
      } catch (err) {
        if (seq !== activeScanSeq) return
        errorMsg.value = err instanceof Error ? err.message : 'Error consultando progreso del escaneo.'
        loadingScan.value = false
      }
    }

    pollTimer = window.setTimeout(poll, 1000)
  } catch (err) {
    if (seq !== activeScanSeq) return
    errorMsg.value = err instanceof Error ? err.message : 'No se pudo iniciar el escaneo.'
    loadingScan.value = false
  }
}

const scanWorkersWeb = ref(1)
const guardandoHilos = ref(false)

async function cargarHilosTelemetria() {
  try {
    const snap = await fetchTelemetriaPptoKontrol()
    const w = Number(snap?.hilos?.scan_workers_config ?? 1)
    if (w >= 1 && w <= 3) scanWorkersWeb.value = w
  } catch {
    // ignore
  }
}

async function cambiarHilosEscaneo(w: number) {
  if (guardandoHilos.value) return
  guardandoHilos.value = true
  try {
    scanWorkersWeb.value = await actualizarHilosEscaneo(w)
  } catch (err) {
    errorMsg.value = err instanceof Error ? err.message : 'Error ajustando hilos.'
  } finally {
    guardandoHilos.value = false
  }
}

const novedadesAgrupadasPorObra = computed(() => {
  const regs = novedades.value?.registros ?? []
  const mapaObras = new Map<number, ObraKontrol>()
  for (const o of obras.value) {
    mapaObras.set(o.id_obra, o)
  }

  const grupos = new Map<
    number,
    {
      id_obra: number
      clave: string
      nombre: string
      registros: RegistroKontrolNuevo[]
      tarjetasSet: Set<number>
    }
  >()

  for (const r of regs) {
    const oid = Number(r.IdObra)
    let g = grupos.get(oid)
    if (!g) {
      const info = mapaObras.get(oid)
      g = {
        id_obra: oid,
        clave: info?.clave || `ID ${oid}`,
        nombre: info?.nombre || 'Obra en catálogo EK10',
        registros: [],
        tarjetasSet: new Set<number>(),
      }
      grupos.set(oid, g)
    }
    g.registros.push(r)
    g.tarjetasSet.add(Number(r.IdTarjeta))
  }

  return Array.from(grupos.values())
    .map((g) => ({
      id_obra: g.id_obra,
      clave: g.clave,
      nombre: g.nombre,
      total_registros: g.registros.length,
      total_tarjetas: g.tarjetasSet.size,
      tarjetas_ids: Array.from(g.tarjetasSet).sort((a, b) => a - b),
      registros: g.registros,
    }))
    .sort((a, b) => b.total_registros - a.total_registros || a.clave.localeCompare(b.clave))
})

const novedadesFiltradas = computed(() => {
  const q = busquedaObraNovedad.value.trim().toLowerCase()
  if (!q) return novedadesAgrupadasPorObra.value
  return novedadesAgrupadasPorObra.value.filter(
    (o) =>
      o.clave.toLowerCase().includes(q) ||
      o.nombre.toLowerCase().includes(q) ||
      String(o.id_obra).includes(q),
  )
})

const obraNovedadSeleccionada = computed(() => {
  if (obraSeleccionadaId.value === null) return null
  return novedadesAgrupadasPorObra.value.find((o) => o.id_obra === obraSeleccionadaId.value) ?? null
})

async function cargarNovedades() {
  loadingNovedades.value = true
  errorNovedades.value = ''
  try {
    novedades.value = await fetchNovedadesKontrol(
      fechaDesde.value || undefined,
      fechaHasta.value || undefined,
    )
  } catch (err) {
    errorNovedades.value = err instanceof Error ? err.message : 'No se pudieron consultar los movimientos.'
  } finally {
    loadingNovedades.value = false
  }
}

const auditoriaObrasFiltradas = computed<CarteraItem[]>(() => {
  const q = busquedaObraNovedad.value.trim().toLowerCase()
  if (!q) return carteraCombinada.value
  return carteraCombinada.value.filter(
    (o) =>
      o.clave.toLowerCase().includes(q) ||
      (o.nombre ?? '').toLowerCase().includes(q) ||
      String(o.id_obra_api ?? '').includes(q),
  )
})

const apiClavesSet = computed(() => {
  const s = new Set<string>()
  for (const n of novedadesAgrupadasPorObra.value) {
    s.add(n.clave.toUpperCase())
  }
  return s
})

function seleccionarObraEnAuditoria(o: CarteraItem) {
  obraAuditoriaClave.value = o.clave
  claveInput.value = o.clave
  obraSeleccionadaId.value = o.id_obra_api ?? null
  if (!loadingScan.value) {
    resultado.value = null
  }
  if (!o.es_api) {
    seleccionarObra(o.clave)
  } else {
    obraHistorial.value = o.clave
    detalleGuardado.value = null
    filtroDetalle.value = ''
  }
}

function analizarObraSeleccionada() {
  if (!obraHistorialNovedad.value) return
  claveInput.value = obraHistorialNovedad.value.clave
  void ejecutarEscaneo()
}

function actualizarListaAuditoria() {
  void cargarNovedades()
  void cargarCartera()
}

async function detenerEscaneoEnCurso() {
  activeScanSeq++
  detenerPolling()
  loadingScan.value = false
  scanMessage.value = 'Escaneo detenido.'
  try {
    await fetch(`${import.meta.env.VITE_API_URL ?? '/api/v1'}/ppto-kontrol/telemetria/abortar`, {
      method: 'POST',
      credentials: 'include',
    })
  } catch {
    // ignore
  }
}

onMounted(() => {
  void cargarObras()
  void cargarNovedades()
  void cargarCartera()
  void cargarHilosTelemetria()
})

onBeforeUnmount(() => {
  detenerPolling()
})
</script>

<template>
  <div class="w-full overflow-x-clip px-3 sm:px-4 lg:px-5 py-3 sm:py-5 space-y-4">
    <!-- Selector de vista: Auditoría / Historial / Programar -->
    <div class="mx-auto max-w-[96rem] flex flex-wrap items-center justify-between gap-2.5">
      <div class="w-full sm:w-auto grid grid-cols-3 sm:inline-flex items-center p-1 rounded-2xl bg-slate-100 border border-slate-200/80 shadow-xs">
        <button
          type="button"
          class="inline-flex items-center justify-center gap-1.5 sm:gap-2 px-2.5 sm:px-4 py-2 rounded-xl text-xs sm:text-sm font-semibold transition cursor-pointer"
          :class="tabActiva === 'auditoria' ? 'bg-white text-slate-900 shadow-sm' : 'text-slate-500 hover:text-slate-700'"
          @click="tabActiva = 'auditoria'"
        >
          <ShieldAlert :size="15" class="shrink-0" />
          <span class="truncate">Auditoría</span>
        </button>
        <button
          type="button"
          class="inline-flex items-center justify-center gap-1.5 sm:gap-2 px-2.5 sm:px-4 py-2 rounded-xl text-xs sm:text-sm font-semibold transition cursor-pointer"
          :class="tabActiva === 'historial' ? 'bg-white text-slate-900 shadow-sm' : 'text-slate-500 hover:text-slate-700'"
          @click="abrirHistorial"
        >
          <History :size="15" class="shrink-0" />
          <span class="truncate">Historial</span>
          <span
            v-if="carteraCombinada.length"
            class="px-1.5 py-0.5 rounded-md text-[10px] font-bold shrink-0"
            :class="tabActiva === 'historial' ? 'bg-rose-50 text-rose-600' : 'bg-slate-200/70 text-slate-600'"
          >{{ carteraCombinada.length }}</span>
        </button>
        <button
          type="button"
          class="inline-flex items-center justify-center gap-1.5 sm:gap-2 px-2.5 sm:px-4 py-2 rounded-xl text-xs sm:text-sm font-semibold transition cursor-pointer"
          :class="tabActiva === 'programar' ? 'bg-white text-slate-900 shadow-sm' : 'text-slate-500 hover:text-slate-700'"
          @click="tabActiva = 'programar'"
        >
          <CalendarClock :size="15" class="shrink-0" />
          <span class="truncate">Programar</span>
          <span
            v-if="progEstadoResumen.enCurso"
            class="relative flex h-2 w-2 shrink-0"
            title="Escaneo en curso"
          >
            <span class="animate-ping absolute inline-flex h-full w-full rounded-full bg-amber-400 opacity-75" />
            <span class="relative inline-flex rounded-full h-2 w-2 bg-amber-500" />
          </span>
          <span
            v-else-if="progEstadoResumen.activo"
            class="h-2 w-2 rounded-full bg-emerald-500 shrink-0"
            title="Programación activa"
          />
          <span
            v-if="progEstadoResumen.totalObras > 0"
            class="px-1.5 py-0.5 rounded-md text-[10px] font-bold tabular-nums shrink-0"
            :class="tabActiva === 'programar' ? 'bg-emerald-50 text-emerald-700' : 'bg-slate-200/70 text-slate-600'"
          >{{ progEstadoResumen.totalObras }}</span>
        </button>
      </div>

      <div
        class="inline-flex items-center gap-2 px-3 py-1.5 rounded-2xl bg-white border border-slate-200/80 shadow-xs"
        title="Hilos para escaneo (lectura). Baja automáticamente si sube la latencia; la limpieza siempre usa 1 hilo."
      >
        <span class="text-[11px] font-semibold text-slate-500">Hilos escaneo</span>
        <div class="inline-flex items-center rounded-xl bg-slate-100 p-0.5">
          <button
            v-for="w in [1, 2, 3]"
            :key="w"
            type="button"
            :disabled="guardandoHilos"
            class="px-2.5 py-1 rounded-lg text-[11px] font-bold transition cursor-pointer disabled:opacity-50"
            :class="scanWorkersWeb === w ? 'bg-slate-900 text-white shadow-xs' : 'text-slate-600 hover:text-slate-900'"
            @click="cambiarHilosEscaneo(w)"
          >
            {{ w }}
          </button>
        </div>
      </div>
    </div>

    <!-- ═══════════════ VISTA PROGRAMAR ═══════════════ -->
    <ProgramarEscaneoPanel
      v-if="tabActiva === 'programar'"
      :obras-catalogo="obras"
      :loading-obras="loadingObras"
      @ver-historial="abrirHistorialDesdeProgramar"
      @ejecucion-completada="cargarCartera"
      @estado-actualizado="(info) => (progEstadoResumen = info)"
    />

    <!-- ═══════════════ VISTA HISTORIAL ═══════════════ -->
    <div
      v-if="tabActiva === 'historial'"
      class="mx-auto max-w-[96rem] w-full grid grid-cols-1 gap-4 lg:grid-cols-[15rem_minmax(0,1fr)] xl:grid-cols-[16rem_minmax(0,1fr)_27rem] xl:h-[calc(100vh-8.5rem)] xl:min-h-[560px] items-stretch"
    >
      <!-- 1. Cartera de obras (izquierda en escritorio, buscador flotante arriba en móvil) -->
      <aside class="order-1 w-full min-w-0 rounded-2xl bg-white border border-slate-200/80 shadow-sm p-3 space-y-2.5 lg:max-h-[calc(100vh-8.5rem)] xl:max-h-none xl:h-full overflow-hidden flex flex-col">
        <div class="flex flex-wrap items-baseline justify-between gap-x-2 gap-y-0.5 px-0.5 lg:block">
          <div class="flex items-baseline gap-2 lg:block">
            <p class="text-[11px] font-medium text-slate-500 uppercase tracking-wide">Cartera</p>
            <p class="text-xl font-bold text-rose-700 leading-tight tabular-nums">{{ totalNegativosCartera }}</p>
          </div>
          <div class="flex items-center gap-1.5">
            <p class="text-[11px] text-slate-400">neg. en {{ cartera.length }} {{ cartera.length === 1 ? 'obra' : 'obras' }}</p>
            <Loader2 v-if="loadingCartera" :size="13" class="animate-spin text-slate-400 shrink-0" />
          </div>
        </div>

        <!-- Buscador (con desplegable flotante máx. 5 opciones en móvil/tablet) -->
        <div class="relative w-full">
          <Search :size="13" class="absolute left-2.5 top-1/2 -translate-y-1/2 text-slate-400 pointer-events-none" />
          <input
            v-model="busquedaCartera"
            type="text"
            placeholder="Buscar obra..."
            class="w-full pl-8 pr-3 py-2 rounded-xl border border-slate-200 bg-slate-50 text-xs placeholder:text-slate-400 focus:outline-none focus:ring-2 focus:ring-slate-300 focus:bg-white"
            @focus="dropdownObrasAbierto = true"
            @input="dropdownObrasAbierto = true"
            @blur="cerrarDropdownDelay"
          />

          <!-- Opciones flotantes (máx. 5) solo en < lg -->
          <div
            v-if="dropdownObrasAbierto && carteraTop5.length > 0"
            class="lg:hidden absolute left-0 right-0 top-full mt-1.5 z-30 rounded-xl bg-white border border-slate-200 shadow-lg overflow-hidden divide-y divide-slate-100"
          >
            <button
              v-for="o in carteraTop5"
              :key="o.clave"
              type="button"
              class="w-full text-left px-3 py-2.5 flex items-center justify-between gap-2 transition cursor-pointer"
              :class="obraHistorial === o.clave ? 'bg-slate-900 text-white' : 'hover:bg-slate-50 text-slate-800'"
              @mousedown.prevent="seleccionarObra(o.clave)"
            >
              <div class="min-w-0 flex-1">
                <p class="text-xs font-bold leading-tight">{{ o.clave }}</p>
                <p class="text-[10px] truncate mt-0.5" :class="obraHistorial === o.clave ? 'text-slate-300' : 'text-slate-400'">{{ o.nombre }}</p>
              </div>
              <span
                class="text-xs font-bold tabular-nums shrink-0"
                :class="obraHistorial === o.clave ? 'text-white' : o.total_suministros_negativos > 0 ? 'text-rose-600' : 'text-emerald-600'"
              >{{ o.total_suministros_negativos }}</span>
            </button>
          </div>
          <div
            v-else-if="dropdownObrasAbierto && !loadingCartera && carteraTop5.length === 0"
            class="lg:hidden absolute left-0 right-0 top-full mt-1.5 z-30 rounded-xl bg-white border border-slate-200 shadow-lg px-3 py-3 text-[11px] text-slate-400 text-center"
          >
            Sin coincidencias.
          </div>
        </div>

        <!-- Lista fija de obras (solo escritorio lg+) -->
        <ul class="hidden lg:block space-y-1 overflow-y-auto min-h-0 pr-0.5">
          <li v-for="o in carteraFiltrada" :key="o.clave">
            <button
              type="button"
              class="w-full text-left rounded-xl px-2.5 py-2 transition cursor-pointer border"
              :class="obraHistorial === o.clave ? 'bg-slate-900 border-slate-900 text-white' : 'border-transparent hover:bg-slate-50'"
              @click="seleccionarObra(o.clave)"
            >
              <div class="flex items-center justify-between gap-2">
                <span class="text-xs font-bold flex items-center gap-1.5">
                  <span>{{ o.clave }}</span>
                  <span
                    v-if="o.es_api"
                    class="px-1 py-0.2 rounded text-[9px] font-semibold uppercase"
                    :class="obraHistorial === o.clave ? 'bg-sky-500/30 text-sky-100' : 'bg-sky-50 text-sky-700 border border-sky-200'"
                  >API</span>
                </span>
                <span
                  class="text-xs font-bold tabular-nums shrink-0"
                  :class="obraHistorial === o.clave ? 'text-white' : o.es_api ? 'text-sky-600' : o.total_suministros_negativos > 0 ? 'text-rose-600' : 'text-emerald-600'"
                >{{ o.es_api ? `${o.total_tarjetas} tarj.` : o.total_suministros_negativos }}</span>
              </div>
              <div class="flex items-center justify-between gap-2 mt-0.5">
                <span class="text-[10px] truncate min-w-0" :class="obraHistorial === o.clave ? 'text-slate-300' : 'text-slate-400'">{{ o.nombre }}</span>
                <span class="text-[10px] shrink-0" :class="obraHistorial === o.clave ? 'text-slate-300' : 'text-slate-400'">
                  <template v-if="o.resueltos">↓{{ o.resueltos }}</template>
                  <template v-if="o.nuevos"> ↑{{ o.nuevos }}</template>
                </span>
              </div>
            </button>
          </li>
          <li v-if="!loadingCartera && carteraFiltrada.length === 0" class="text-[11px] text-slate-400 text-center py-6">
            Aún no hay obras guardadas.
          </li>
        </ul>
      </aside>

      <!-- 2. Historial de la obra (centro en escritorio, al final en móvil; solo consulta, sin herramientas de Auditoría) -->
      <section class="order-3 xl:order-2 w-full xl:h-full rounded-2xl bg-white border border-slate-200/80 shadow-sm p-3.5 sm:p-4 flex flex-col gap-3 min-w-0 overflow-hidden">
        <div v-if="loadingDetalle" class="py-12 flex items-center justify-center gap-2 text-xs text-slate-500">
          <Loader2 :size="16" class="animate-spin text-rose-500" />
          <span>Cargando registro guardado...</span>
        </div>

        <template v-else-if="!detalleGuardado && obraHistorialNovedad">
          <div class="flex flex-wrap items-start justify-between gap-2 shrink-0">
            <div class="flex items-start gap-2 min-w-0">
              <span class="px-2.5 py-1 rounded-lg bg-slate-900 text-white text-xs font-bold shrink-0">{{ obraHistorialNovedad.clave }}</span>
              <span class="px-2 py-1 rounded-lg bg-sky-50 text-sky-700 border border-sky-200 text-[10px] font-extrabold uppercase tracking-wider shrink-0">API</span>
              <div class="min-w-0">
                <p class="text-xs sm:text-sm font-semibold text-slate-800 leading-snug">{{ obraHistorialNovedad.nombre }}</p>
                <p class="text-[11px] text-slate-400 mt-0.5">
                  Detectada por API Kontrol · IdObra {{ obraHistorialNovedad.id_obra }} · Aún sin escaneo en Auditoría
                </p>
              </div>
            </div>
          </div>

          <div class="grid grid-cols-3 gap-2 text-center shrink-0">
            <div class="rounded-xl bg-amber-50/70 border border-amber-100 p-2.5">
              <p class="text-lg font-bold text-amber-600 tabular-nums">{{ obraHistorialNovedad.total_tarjetas }}</p>
              <p class="text-[10px] font-medium text-slate-500 uppercase">Tarjetas API</p>
            </div>
            <div class="rounded-xl bg-rose-50/50 border border-rose-100 p-2.5">
              <p class="text-lg font-bold text-rose-700 tabular-nums">{{ obraHistorialNovedad.total_registros }}</p>
              <p class="text-[10px] font-semibold text-rose-700/80 uppercase">Registros API</p>
            </div>
            <div class="rounded-xl bg-emerald-50/50 border border-emerald-100 p-2.5">
              <p class="text-lg font-bold text-emerald-700 tabular-nums">0</p>
              <p class="text-[10px] font-semibold text-emerald-700/80 uppercase">Corregidos</p>
            </div>
          </div>

          <div class="relative shrink-0">
            <Search :size="13" class="absolute left-3 top-1/2 -translate-y-1/2 text-slate-400 pointer-events-none" />
            <input
              v-model="filtroDetalle"
              type="text"
              placeholder="Filtrar IdRegistroKontrol o IdTarjeta..."
              class="w-full pl-8 pr-3 py-1.5 rounded-xl border border-slate-200 bg-slate-50 text-xs placeholder:text-slate-400 focus:outline-none focus:ring-2 focus:ring-slate-300 focus:bg-white"
            />
          </div>

          <div class="flex-1 min-h-[240px] rounded-xl border border-slate-200 overflow-y-auto">
            <table class="w-full border-collapse text-xs">
              <thead class="sticky top-0 z-10 bg-slate-100 text-[10px] font-bold uppercase text-slate-600 border-b border-slate-200">
                <tr>
                  <th class="px-3 py-2 text-left w-12">#</th>
                  <th class="px-3 py-2 text-left">IdRegistroKontrol</th>
                  <th class="px-3 py-2 text-left">IdTarjeta</th>
                  <th class="px-3 py-2 text-left">IdObra</th>
                </tr>
              </thead>
              <tbody class="divide-y divide-slate-100 font-mono">
                <tr
                  v-for="(reg, idx) in obraHistorialNovedad.registros.filter(r => !filtroDetalle.trim() || String(r.IdRegistroKontrol).includes(filtroDetalle.trim()) || String(r.IdTarjeta).includes(filtroDetalle.trim()))"
                  :key="reg.IdRegistroKontrol"
                  class="hover:bg-slate-50"
                >
                  <td class="px-3 py-1.5 text-slate-400">{{ idx + 1 }}</td>
                  <td class="px-3 py-1.5 font-semibold text-slate-800">{{ reg.IdRegistroKontrol }}</td>
                  <td class="px-3 py-1.5 text-sky-700 font-semibold">{{ reg.IdTarjeta }}</td>
                  <td class="px-3 py-1.5 text-slate-500">{{ reg.IdObra }}</td>
                </tr>
              </tbody>
            </table>
          </div>
        </template>

        <div v-else-if="!detalleGuardado" class="flex-1 flex flex-col items-center justify-center py-12 text-center space-y-2">
          <History :size="26" class="mx-auto text-slate-300" />
          <p class="text-sm font-semibold text-slate-700">Selecciona una obra de la lista</p>
          <p class="text-xs text-slate-400">Verás su historial diario de tarjetas, negativos, corregidos y evolución semanal.</p>
        </div>

        <template v-else>
          <div class="flex flex-wrap items-start justify-between gap-2 shrink-0">
            <div class="flex items-start gap-2 min-w-0">
              <span class="px-2.5 py-1 rounded-lg bg-slate-900 text-white text-xs font-bold shrink-0">{{ detalleGuardado.clave }}</span>
              <span
                v-if="obraHistorialNovedad"
                class="px-2 py-1 rounded-lg bg-sky-50 text-sky-700 border border-sky-200 text-[10px] font-extrabold uppercase tracking-wider shrink-0"
                title="Esta obra también tiene movimientos recientes en la API Kontrol"
              >API</span>
              <div class="min-w-0">
                <p class="text-xs sm:text-sm font-semibold text-slate-800 leading-snug">{{ detalleGuardado.nombre }}</p>
                <p class="text-[11px] text-slate-400 mt-0.5">Último registro: {{ fmtFecha(detalleGuardado.fecha_escaneo) }}</p>
              </div>
            </div>
          </div>

          <div class="grid grid-cols-3 gap-2 text-center shrink-0">
            <button
              type="button"
              class="rounded-xl p-2.5 transition cursor-pointer border"
              :class="tabDetalleHistorial === 'tarjetas' ? 'bg-amber-50 border-amber-300 ring-2 ring-amber-200/70' : 'bg-amber-50/70 border-amber-100 hover:bg-amber-50'"
              @click="tabDetalleHistorial = 'tarjetas'"
            >
              <p class="text-lg font-bold text-amber-600 tabular-nums">{{ (modoGrafica === 'semana' && !semanaTieneRegistros) ? 0 : detalleGuardado.detalle.length }}</p>
              <p class="text-[10px] font-semibold text-amber-700/80 uppercase">Tarjetas</p>
            </button>
            <button
              type="button"
              class="rounded-xl p-2.5 transition cursor-pointer border"
              :class="tabDetalleHistorial === 'negativos' ? 'bg-rose-50 border-rose-300 ring-2 ring-rose-200/70' : 'bg-rose-50/50 border-rose-100 hover:bg-rose-50'"
              @click="tabDetalleHistorial = 'negativos'"
            >
              <p class="text-lg font-bold text-rose-700 tabular-nums">{{ (modoGrafica === 'semana' && !semanaTieneRegistros) ? 0 : detalleGuardado.total_suministros_negativos }}</p>
              <p class="text-[10px] font-semibold text-rose-700/80 uppercase">Negativos</p>
            </button>
            <button
              type="button"
              class="rounded-xl p-2.5 transition cursor-pointer border"
              :class="tabDetalleHistorial === 'corregidos' ? 'bg-emerald-50 border-emerald-300 ring-2 ring-emerald-200/70' : 'bg-emerald-50/50 border-emerald-100 hover:bg-emerald-50'"
              @click="tabDetalleHistorial = 'corregidos'"
            >
              <p class="text-lg font-bold text-emerald-700 tabular-nums">{{ (modoGrafica === 'semana' && !semanaTieneRegistros) ? 0 : (detalleGuardado.corregidos?.length ?? detalleGuardado.total_corregidos ?? 0) }}</p>
              <p class="text-[10px] font-semibold text-emerald-700/80 uppercase">Corregidos</p>
            </button>
          </div>

          <div v-if="modoGrafica === 'semana' && !semanaTieneRegistros" class="flex-1 flex flex-col items-center justify-center text-center py-10 space-y-2.5">
            <History :size="26" class="text-slate-300" />
            <p class="text-sm font-semibold text-slate-700">
              Sin movimientos en esta semana ({{ rangoSemanaTexto }})
            </p>
            <p class="text-xs text-slate-400 max-w-sm">
              Usa las flechas de <strong>Evolución semanal</strong> para navegar a otra semana o cambia a 30/90 días.
            </p>
            <button
              v-if="serieInvertida.length > 0 || detalleGuardado.fecha"
              type="button"
              class="mt-1 inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-slate-900 hover:bg-slate-800 text-white text-xs font-semibold transition cursor-pointer"
              @click="irAUltimoRegistroSemana"
            >
              <span>Ir al último registro ({{ fmtDia(serieInvertida[0]?.fecha || detalleGuardado.fecha) }})</span>
            </button>
          </div>

          <template v-else>
          <div class="relative shrink-0">
            <Search :size="13" class="absolute left-3 top-1/2 -translate-y-1/2 text-slate-400 pointer-events-none" />
            <input
              v-model="filtroDetalle"
              type="text"
              placeholder="Filtrar tarjeta o insumo..."
              class="w-full pl-8 pr-3 py-1.5 rounded-xl border border-slate-200 bg-slate-50 text-xs placeholder:text-slate-400 focus:outline-none focus:ring-2 focus:ring-slate-300 focus:bg-white"
            />
          </div>

          <div v-if="tabDetalleHistorial === 'tarjetas'" class="flex-1 min-h-0 overflow-y-auto space-y-3 pr-1">
            <!-- Registro por día de escaneos nuevos -->
            <div v-if="serieInvertida.length > 0" class="rounded-xl border border-slate-200 overflow-hidden">
              <div class="px-3 py-1.5 bg-slate-50 border-b border-slate-200 text-[10px] font-bold uppercase tracking-wider text-slate-500">
                Bitácora por día (nuevas, negativos y corregidas)
              </div>
              <table class="w-full border-collapse text-xs">
                <thead>
                  <tr class="bg-slate-100/70 text-[10px] font-bold uppercase text-slate-500 border-b border-slate-200">
                    <th class="px-3 py-1.5 text-left">Fecha</th>
                    <th class="px-3 py-1.5 text-right">Nuevas</th>
                    <th class="px-3 py-1.5 text-right">Con neg.</th>
                    <th class="px-3 py-1.5 text-right">Corregidos</th>
                  </tr>
                </thead>
                <tbody class="divide-y divide-slate-100 tabular-nums">
                  <tr v-for="dia in serieInvertida" :key="dia.fecha" class="hover:bg-slate-50">
                    <td class="px-3 py-1.5 font-medium text-slate-700">{{ dia.fecha }}</td>
                    <td class="px-3 py-1.5 text-right font-semibold text-sky-700">{{ dia.nuevos ? `+${dia.nuevos}` : '0' }}</td>
                    <td class="px-3 py-1.5 text-right font-semibold" :class="dia.total_suministros_negativos > 0 ? 'text-rose-600' : 'text-slate-500'">{{ dia.total_suministros_negativos }}</td>
                    <td class="px-3 py-1.5 text-right font-semibold text-emerald-600">{{ dia.resueltos || dia.total_corregidos || 0 }}</td>
                  </tr>
                </tbody>
              </table>
            </div>

            <div v-if="detalleGuardado.detalle.length === 0" class="text-xs text-slate-400 text-center py-6">
              Sin tarjetas con negativos registradas.
            </div>
            <div v-else class="divide-y divide-slate-100">
              <div
                v-for="t in detalleGuardado.detalle.filter(x => !filtroDetalle.trim() || x.codigo.toLowerCase().includes(filtroDetalle.trim().toLowerCase()) || x.nombre.toLowerCase().includes(filtroDetalle.trim().toLowerCase()))"
                :key="t.id_wbs"
                class="py-2.5 flex items-center justify-between gap-2"
              >
                <p class="text-xs font-semibold text-slate-800 leading-snug min-w-0">
                  <span class="font-mono font-bold text-sky-700 mr-1.5">{{ t.codigo }}</span>{{ t.nombre }}
                </p>
                <span class="px-2 py-0.5 rounded-full bg-rose-50 text-rose-600 text-[10px] font-bold tabular-nums shrink-0">
                  {{ t.negativos.length }} neg.
                </span>
              </div>
            </div>
          </div>

          <template v-else-if="tabDetalleHistorial === 'corregidos'">
            <p v-if="!(detalleGuardado.corregidos?.length)" class="flex-1 flex items-center justify-center text-xs text-slate-400 text-center py-8">
              Aún no hay insumos corregidos registrados para esta obra.
            </p>
            <p v-else-if="corregidosAgrupados.length === 0" class="flex-1 flex items-center justify-center text-xs text-slate-400 text-center py-6">
              Sin coincidencias para "{{ filtroDetalle }}".
            </p>
            <div v-else class="flex-1 min-h-0 divide-y divide-slate-100 overflow-y-auto pr-1">
              <div
                v-for="g in corregidosAgrupados"
                :key="g.id_wbs"
                class="py-3 first:pt-1 last:pb-1 space-y-1.5"
              >
                <div class="flex items-start justify-between gap-3">
                  <p class="text-xs font-semibold text-slate-800 leading-snug min-w-0">
                    <span class="font-mono font-bold text-emerald-700 mr-1.5">{{ g.codigo }}</span>{{ g.nombre }}
                  </p>
                  <span class="px-2 py-0.5 rounded-full bg-emerald-50 text-emerald-700 text-[10px] font-bold tabular-nums shrink-0 leading-none">
                    {{ g.items.length }}
                  </span>
                </div>
                <div class="ml-1 pl-3 border-l-2 border-emerald-200/80 space-y-0.5">
                  <div
                    v-for="(c, i) in g.items"
                    :key="i"
                    class="flex items-baseline gap-2.5 py-0.5 px-1.5 -mx-1.5 rounded-md hover:bg-emerald-50/40 transition-colors"
                  >
                    <span class="font-mono text-[11px] font-medium text-emerald-700 tabular-nums shrink-0 w-[4.75rem]">
                      {{ c.clave || '—' }}
                    </span>
                    <span class="text-[11px] text-slate-600 leading-snug min-w-0 flex-1">
                      {{ c.nombre || 'Sin nombre' }}
                    </span>
                  </div>
                </div>
              </div>
            </div>
          </template>

          <template v-else>
            <p v-if="detalleGuardado.detalle.length === 0" class="flex-1 flex items-center justify-center text-sm text-emerald-600 font-semibold text-center py-8">
              Sin insumos negativos en el último escaneo.
            </p>
            <p v-else-if="detalleFiltrado.length === 0" class="flex-1 flex items-center justify-center text-xs text-slate-400 text-center py-6">
              {{
                filtroDetalle
                  ? `Sin coincidencias para "${filtroDetalle}".`
                  : filtroTipoHistorial === 'todos'
                    ? 'Sin insumos negativos en esta obra.'
                    : `Sin tarjetas con insumos negativos de Tipo ${filtroTipoHistorial} en esta obra.`
              }}
            </p>
            <div v-else class="flex-1 min-h-0 divide-y divide-slate-100 overflow-y-auto pr-1">
              <div
                v-for="t in detalleFiltrado"
                :key="t.id_wbs"
                class="py-3 first:pt-1 last:pb-1 space-y-1.5"
              >
                <div class="flex items-start justify-between gap-3">
                  <p class="text-xs font-semibold text-slate-800 leading-snug min-w-0">
                    <span class="font-mono font-bold text-sky-700 mr-1.5">{{ t.codigo }}</span>{{ t.nombre }}
                  </p>
                  <span class="px-2 py-0.5 rounded-full bg-rose-50 text-rose-600 text-[10px] font-bold tabular-nums leading-none shrink-0">
                    {{ t.negativos.length }}
                  </span>
                </div>

                <div class="ml-1 pl-3 border-l-2 border-slate-200/80 space-y-0.5">
                  <div
                    v-for="(n, i) in t.negativos"
                    :key="i"
                    class="flex items-baseline gap-2 py-0.5 px-1.5 -mx-1.5 rounded-md hover:bg-slate-50 transition-colors"
                  >
                    <span class="font-mono text-[11px] font-medium text-cyan-700/90 tabular-nums shrink-0 w-[4.75rem]">
                      {{ n.clave || '—' }}
                    </span>
                    <span class="text-[11px] text-slate-600 leading-snug min-w-0 flex-1">
                      {{ n.nombre || 'Sin nombre' }}
                    </span>
                    <span
                      class="px-1.5 py-0.5 rounded text-[9px] font-semibold shrink-0"
                      :class="
                        esInsumoTipo1(n.clave)
                          ? 'bg-emerald-50 text-emerald-700 border border-emerald-200/70'
                          : 'bg-slate-100 text-slate-500'
                      "
                    >
                      {{ esInsumoTipo1(n.clave) ? 'Tipo 1' : `Tipo ${tipoInsumoDigito(n.clave) || '?'}` }}
                    </span>
                  </div>
                </div>
              </div>
            </div>
          </template>
          </template>
        </template>
      </section>

      <!-- 3. Gráfica y tabla diaria (derecha y fija en escritorio, segunda en móvil) -->
      <section class="order-2 xl:order-3 w-full xl:h-full rounded-2xl bg-white border border-slate-200/80 shadow-sm p-3.5 sm:p-4 space-y-3 min-w-0 overflow-y-auto lg:col-span-2 xl:col-span-1">
        <div class="flex flex-wrap items-center justify-between gap-2">
          <div>
            <p class="text-xs font-bold text-slate-800">
              {{ modoGrafica === 'semana' ? 'Evolución semanal' : 'Evolución diaria' }}
            </p>
            <p class="text-[11px] text-slate-400">
              {{ obraHistorial ? `${obraHistorial} · ` : '' }}{{ modoGrafica === 'semana' ? rangoSemanaTexto : `Últimos ${modoGrafica} días` }}
            </p>
          </div>
          <div class="flex gap-1">
            <button
              type="button"
              class="px-2 py-1 rounded-lg text-[10px] font-semibold cursor-pointer transition"
              :class="modoGrafica === 'semana' ? 'bg-slate-900 text-white' : 'bg-slate-100 text-slate-600 hover:bg-slate-200/70'"
              @click="modoGrafica = 'semana'"
            >Semana</button>
            <button
              v-for="d in [30, 90]"
              :key="d"
              type="button"
              class="px-2 py-1 rounded-lg text-[10px] font-semibold cursor-pointer transition"
              :class="modoGrafica === d ? 'bg-slate-900 text-white' : 'bg-slate-100 text-slate-600 hover:bg-slate-200/70'"
              @click="modoGrafica = d as 30 | 90; diasHistorial = d; if (obraHistorial) cargarSerie(obraHistorial)"
            >{{ d }} d</button>
          </div>
        </div>

        <!-- ── MODO SEMANA (L M M J V S D) ── -->
        <template v-if="modoGrafica === 'semana'">
          <!-- Navegador de semana -->
          <div class="flex items-center justify-between gap-2 bg-slate-50 border border-slate-100 rounded-xl px-2 py-1.5">
            <button
              type="button"
              class="p-1 rounded-lg hover:bg-white text-slate-600 cursor-pointer transition"
              title="Semana anterior"
              @click="cambiarSemana(-1)"
            >
              <ChevronLeft :size="15" />
            </button>
            <span class="text-[11px] font-semibold text-slate-700">
              {{ semanaOffset === 0 ? 'Esta semana' : `Semana del ${fmtDia(lunesActual)}` }}
              <span class="text-slate-400 font-normal">({{ rangoSemanaTexto }})</span>
            </span>
            <button
              type="button"
              class="p-1 rounded-lg hover:bg-white text-slate-600 disabled:opacity-30 cursor-pointer disabled:cursor-default transition"
              :disabled="semanaOffset >= 0"
              title="Semana siguiente"
              @click="cambiarSemana(1)"
            >
              <ChevronRight :size="15" />
            </button>
          </div>

          <!-- Gráfica SVG L M M J V S D -->
          <div class="rounded-xl bg-slate-50/70 border border-slate-100 p-2">
            <svg :viewBox="`0 0 ${chartSemana.W} ${chartSemana.H}`" class="w-full h-44 sm:h-48" preserveAspectRatio="xMidYMid meet">
              <!-- Franja del día seleccionado -->
              <rect
                v-if="diaSelInfo"
                :x="chartSemana.xAt(diaSelInfo.idx) - 22"
                :y="chartSemana.PT - 6"
                width="44"
                :height="chartSemana.H - chartSemana.PT - chartSemana.PB + 6"
                rx="8"
                fill="#0f172a"
                fill-opacity="0.04"
              />
              <!-- Líneas horizontales -->
              <g v-for="g in chartSemana.grid" :key="g.v">
                <line :x1="chartSemana.PL" :x2="chartSemana.W - chartSemana.PR" :y1="g.y" :y2="g.y" stroke="#e2e8f0" stroke-dasharray="3 3" stroke-width="1" />
                <text :x="chartSemana.PL - 6" :y="g.y + 3" text-anchor="end" font-size="9" fill="#94a3b8">{{ g.v }}</text>
              </g>
              <line
                v-if="!chartSemana.hasData"
                :x1="chartSemana.PL"
                :x2="chartSemana.W - chartSemana.PR"
                :y1="chartSemana.H - chartSemana.PB"
                :y2="chartSemana.H - chartSemana.PB"
                stroke="#cbd5e1"
                stroke-width="1"
              />
              <text
                v-if="!chartSemana.hasData"
                :x="(chartSemana.PL + chartSemana.W - chartSemana.PR) / 2"
                :y="chartSemana.H / 2"
                text-anchor="middle"
                font-size="11"
                fill="#94a3b8"
              >Sin registros esta semana</text>
              <!-- Área y línea solo para días con datos -->
              <polygon v-if="chartSemana.area" :points="chartSemana.area" class="fill-rose-500/12" />
              <polyline v-if="chartSemana.line" :points="chartSemana.line" fill="none" stroke="#e11d48" stroke-width="2.2" stroke-linejoin="round" stroke-linecap="round" />
              <!-- Puntos -->
              <g
                v-for="c in chartSemana.coords"
                :key="c.dia.fecha"
                class="cursor-pointer"
                @click="diaSeleccionado = c.dia.fecha"
              >
                <circle
                  :cx="c.x"
                  :cy="c.y"
                  :r="diaSeleccionado === c.dia.fecha ? 6 : 4.5"
                  :fill="diaSeleccionado === c.dia.fecha ? '#e11d48' : '#fff'"
                  stroke="#e11d48"
                  stroke-width="2"
                >
                  <title>{{ c.dia.nombre }} {{ fmtDia(c.dia.fecha) }}: {{ c.p.total_suministros_negativos }} negativos</title>
                </circle>
                <text :x="c.x" :y="c.y - 10" text-anchor="middle" font-size="9.5" font-weight="700" fill="#1e293b">
                  {{ c.p.total_suministros_negativos }}
                </text>
              </g>
              <!-- Etiquetas L M M J V S D (hoy encerrado en círculo) -->
              <g
                v-for="d in semanaDias"
                :key="d.fecha"
                class="cursor-pointer"
                @click="diaSeleccionado = d.fecha"
              >
                <circle
                  v-if="d.esHoy || diaSeleccionado === d.fecha"
                  :cx="chartSemana.xAt(d.idx)"
                  :cy="chartSemana.H - 11"
                  r="9"
                  :fill="diaSeleccionado === d.fecha ? '#0f172a' : 'none'"
                  :stroke="d.esHoy ? '#0f172a' : '#cbd5e1'"
                  stroke-width="1.4"
                />
                <text
                  :x="chartSemana.xAt(d.idx)"
                  :y="chartSemana.H - 7.5"
                  text-anchor="middle"
                  font-size="10"
                  font-weight="700"
                  :fill="diaSeleccionado === d.fecha ? '#ffffff' : d.esHoy ? '#0f172a' : d.esFuturo ? '#cbd5e1' : '#64748b'"
                >{{ d.corto }}</text>
              </g>
            </svg>
          </div>

          <!-- Matriz semanal: Datos × L M M J V S D -->
          <div class="rounded-xl border border-slate-200/80 overflow-x-auto">
            <table class="w-full text-[11px] border-collapse">
              <thead class="bg-slate-50 border-b border-slate-200/80">
                <tr>
                  <th class="text-left font-semibold text-slate-500 px-2 py-1.5 w-16">Datos</th>
                  <th
                    v-for="d in semanaDias"
                    :key="d.fecha"
                    class="text-center font-bold px-1 py-1.5 cursor-pointer select-none"
                    :class="diaSeleccionado === d.fecha ? 'bg-slate-900 text-white' : d.esHoy ? 'text-slate-900 bg-slate-200/70' : d.esFuturo ? 'text-slate-300' : 'text-slate-600 hover:bg-slate-100'"
                    @click="diaSeleccionado = d.fecha"
                  >
                    <span class="block leading-none">{{ d.corto }}</span>
                  </th>
                </tr>
              </thead>
              <tbody class="divide-y divide-slate-100">
                <tr>
                  <td class="px-2 py-1.5 font-medium text-slate-500">Tiempo</td>
                  <td
                    v-for="d in semanaDias"
                    :key="d.fecha"
                    class="text-center px-1 py-1.5 tabular-nums text-[10px] text-slate-600 cursor-pointer"
                    :class="diaSeleccionado === d.fecha ? 'bg-slate-900/5 font-semibold' : ''"
                    @click="diaSeleccionado = d.fecha"
                  >{{ d.data ? fmtTiempo(d.data.duracion_segundos) : '' }}</td>
                </tr>
                <tr>
                  <td class="px-2 py-1.5 font-medium text-slate-500">Negativos</td>
                  <td
                    v-for="d in semanaDias"
                    :key="d.fecha"
                    class="text-center px-1 py-1.5 tabular-nums font-bold text-rose-700 cursor-pointer"
                    :class="diaSeleccionado === d.fecha ? 'bg-slate-900/5' : ''"
                    @click="diaSeleccionado = d.fecha"
                  >{{ d.data ? d.data.total_suministros_negativos : '' }}</td>
                </tr>
                <tr>
                  <td class="px-2 py-1.5 font-medium text-slate-500">Resueltos</td>
                  <td
                    v-for="d in semanaDias"
                    :key="d.fecha"
                    class="text-center px-1 py-1.5 tabular-nums text-[10px] text-emerald-600 font-semibold cursor-pointer"
                    :class="diaSeleccionado === d.fecha ? 'bg-slate-900/5' : ''"
                    @click="diaSeleccionado = d.fecha"
                  >{{ d.data ? (d.data.resueltos ? `↓${d.data.resueltos}` : '0') : '' }}</td>
                </tr>
                <tr>
                  <td class="px-2 py-1.5 font-medium text-slate-500">Nuevos</td>
                  <td
                    v-for="d in semanaDias"
                    :key="d.fecha"
                    class="text-center px-1 py-1.5 tabular-nums text-[10px] text-rose-500 font-semibold cursor-pointer"
                    :class="diaSeleccionado === d.fecha ? 'bg-slate-900/5' : ''"
                    @click="diaSeleccionado = d.fecha"
                  >{{ d.data ? (d.data.nuevos ? `↑${d.data.nuevos}` : '0') : '' }}</td>
                </tr>
                <tr>
                  <td class="px-2 py-1.5 font-medium text-slate-500">Fracc.</td>
                  <td
                    v-for="d in semanaDias"
                    :key="d.fecha"
                    class="text-center px-1 py-1.5 tabular-nums text-[10px] text-amber-600 font-semibold cursor-pointer"
                    :class="diaSeleccionado === d.fecha ? 'bg-slate-900/5' : ''"
                    @click="diaSeleccionado = d.fecha"
                  >{{ d.data ? d.data.total_fraccionadas : '' }}</td>
                </tr>
              </tbody>
            </table>
          </div>

          <!-- Detalle del día seleccionado -->
          <div v-if="diaSelInfo" class="rounded-xl bg-slate-50 border border-slate-100 px-3 py-2 flex flex-wrap items-center justify-between gap-2 text-xs">
            <span class="font-semibold text-slate-700">
              {{ diaSelInfo.nombre }} {{ fmtDia(diaSelInfo.fecha) }}
              <span v-if="diaSelInfo.esHoy" class="ml-1 px-1.5 py-0.5 rounded bg-slate-900 text-white text-[9px] font-bold uppercase">Hoy</span>
            </span>
            <span v-if="diaSelInfo.data" class="text-[11px] text-slate-600 tabular-nums">
              <b class="text-rose-700">{{ diaSelInfo.data.total_suministros_negativos }}</b> neg.
              · <b class="text-slate-800">{{ diaSelInfo.data.tarjetas_con_negativos }}</b> tarjetas
              <template v-if="diaSelInfo.data.duracion_segundos"> · {{ fmtTiempo(diaSelInfo.data.duracion_segundos) }}</template>
            </span>
            <span v-else class="text-[11px] text-slate-400">
              {{ diaSelInfo.esFuturo ? 'Pendiente (día posterior)' : 'Sin registro este día' }}
            </span>
          </div>
        </template>

        <!-- ── MODO RANGO (30 d / 90 d) ── -->
        <template v-else>
          <p v-if="!chart" class="text-xs text-slate-400 py-10 text-center">
            Sin historial todavía. Cada escaneo agrega un punto.
          </p>

          <template v-else>
            <div class="rounded-xl bg-slate-50/70 border border-slate-100 p-2">
              <svg :viewBox="`0 0 ${chart.W} ${chart.H}`" class="w-full h-48 sm:h-52" preserveAspectRatio="xMidYMid meet">
                <g v-for="g in chart.grid" :key="g.v">
                  <line :x1="chart.PL" :x2="chart.W - chart.PR" :y1="g.y" :y2="g.y" stroke="#e2e8f0" stroke-dasharray="3 3" stroke-width="1" />
                  <text :x="chart.PL - 6" :y="g.y + 3" text-anchor="end" font-size="9" fill="#94a3b8">{{ g.v }}</text>
                </g>
                <polygon :points="chart.area" class="fill-rose-500/12" />
                <polyline :points="chart.line" fill="none" stroke="#e11d48" stroke-width="2.2" stroke-linejoin="round" stroke-linecap="round" />
                <g v-for="c in chart.coords" :key="c.p.fecha">
                  <circle :cx="c.x" :cy="c.y" r="4" fill="#fff" stroke="#e11d48" stroke-width="2">
                    <title>{{ c.p.fecha }}: {{ c.p.total_suministros_negativos }} negativos (↓{{ c.p.resueltos }} ↑{{ c.p.nuevos }})</title>
                  </circle>
                  <text v-if="chart.showLabels" :x="c.x" :y="c.y - 8" text-anchor="middle" font-size="9" font-weight="600" fill="#334155">
                    {{ c.p.total_suministros_negativos }}
                  </text>
                  <text v-if="chart.showLabels || c.p.fecha === serie[0]!.fecha || c.p.fecha === serie[serie.length - 1]!.fecha" :x="c.x" :y="chart.H - 8" text-anchor="middle" font-size="9" fill="#64748b">
                    {{ fmtDia(c.p.fecha) }}
                  </text>
                </g>
              </svg>
            </div>

            <div class="rounded-xl border border-slate-100 overflow-hidden">
              <div class="max-h-56 overflow-y-auto">
                <table class="w-full text-[11px]">
                  <thead class="bg-slate-50 text-slate-500 uppercase text-[10px] sticky top-0">
                    <tr>
                      <th class="text-left font-semibold px-2.5 py-1.5">Fecha</th>
                      <th class="text-right font-semibold px-2.5 py-1.5">Negativos</th>
                      <th class="text-right font-semibold px-2.5 py-1.5">Resueltos</th>
                      <th class="text-right font-semibold px-2.5 py-1.5">Nuevos</th>
                    </tr>
                  </thead>
                  <tbody class="divide-y divide-slate-100">
                    <tr v-for="p in serieInvertida" :key="p.fecha" class="hover:bg-slate-50/70">
                      <td class="px-2.5 py-1.5 font-medium text-slate-700">{{ fmtDia(p.fecha) }}</td>
                      <td class="px-2.5 py-1.5 text-right font-bold tabular-nums text-rose-700">{{ p.total_suministros_negativos }}</td>
                      <td class="px-2.5 py-1.5 text-right tabular-nums text-emerald-600">{{ p.resueltos ? `↓ ${p.resueltos}` : '—' }}</td>
                      <td class="px-2.5 py-1.5 text-right tabular-nums text-rose-500">{{ p.nuevos ? `↑ ${p.nuevos}` : '—' }}</td>
                    </tr>
                  </tbody>
                </table>
              </div>
            </div>
          </template>
        </template>
      </section>
    </div>

    <!-- ═══════════════ VISTA AUDITORÍA ═══════════════ -->
    <div v-show="tabActiva === 'auditoria'" class="mx-auto max-w-7xl space-y-5 min-w-0">
    <!-- Encabezado y Buscador -->
    <section
      class="rounded-2xl bg-white border border-slate-200/80 shadow-sm p-4 sm:p-6 space-y-4"
    >
      <div class="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
        <div class="flex items-start gap-3 min-w-0">
          <div
            class="h-10 w-10 rounded-xl bg-rose-50 text-rose-600 border border-rose-200/70 flex items-center justify-center shrink-0"
          >
            <ShieldAlert :size="20" />
          </div>
          <div>
            <h1 class="text-lg sm:text-xl font-bold text-slate-900 tracking-tight">
              Auditoría PptoKontrol
            </h1>
            <p class="text-xs sm:text-sm text-slate-500">
              Detección en vivo de tarjetas fraccionadas y saldos negativos por obra.
            </p>
          </div>
        </div>

        <div
          v-if="resultado"
          class="text-xs text-slate-500 flex items-center gap-2 bg-slate-50 border border-slate-200/70 rounded-xl px-3 py-1.5 self-start sm:self-auto"
        >
          <span>Escaneado en {{ resultado.duracion_segundos }}s</span>
          <span class="text-slate-300">•</span>
          <span>{{ fmtFecha(resultado.fecha_escaneo) }}</span>
        </div>
      </div>

      <!-- Barra de selección de obra -->
      <form
        class="flex flex-col sm:flex-row gap-2.5"
        @submit.prevent="ejecutarEscaneo"
      >
        <div class="relative flex-1">
          <Search
            :size="16"
            class="absolute left-3.5 top-1/2 -translate-y-1/2 text-slate-400 pointer-events-none"
          />
          <input
            v-model="claveInput"
            list="obras-kontrol-list"
            type="text"
            placeholder="Escribe clave de obra (ej. KB2, KB3, AT1)..."
            class="w-full pl-10 pr-4 py-2.5 rounded-xl border border-slate-200 bg-slate-50/70 text-sm text-slate-800 placeholder:text-slate-400 focus:outline-none focus:ring-2 focus:ring-rose-500/20 focus:border-rose-400 focus:bg-white transition"
          />
          <datalist id="obras-kontrol-list">
            <option
              v-for="o in obras"
              :key="o.id_obra"
              :value="o.clave"
            >
              {{ o.clave }} — {{ o.nombre }}
            </option>
          </datalist>
        </div>

        <div class="flex items-center gap-1.5 shrink-0">
          <input
            v-model="fechaDesde"
            type="date"
            min="2000-01-01"
            max="2100-12-31"
            title="Fecha inicio (hora México) para consultar registros Kontrol nuevos"
            class="px-2.5 py-2.5 rounded-xl border border-slate-200 bg-slate-50/70 text-xs text-slate-700 focus:outline-none focus:ring-2 focus:ring-rose-500/20 focus:border-rose-400 focus:bg-white transition"
            @change="cargarNovedades"
          />
          <span class="text-xs text-slate-400">a</span>
          <input
            v-model="fechaHasta"
            type="date"
            min="2000-01-01"
            max="2100-12-31"
            title="Fecha fin opcional (vacío = hasta hoy)"
            class="px-2.5 py-2.5 rounded-xl border border-slate-200 bg-slate-50/70 text-xs text-slate-700 focus:outline-none focus:ring-2 focus:ring-rose-500/20 focus:border-rose-400 focus:bg-white transition"
            @change="cargarNovedades"
          />
        </div>

        <button
          v-if="!loadingScan"
          type="submit"
          :disabled="bloquearPeticionesAryve"
          title="Audita en Aryve únicamente las tarjetas con registros Kontrol en el rango de fechas"
          class="inline-flex items-center justify-center gap-2 px-5 py-2.5 rounded-xl bg-slate-900 hover:bg-slate-800 disabled:opacity-45 disabled:cursor-not-allowed text-white text-sm font-semibold shadow-sm transition cursor-pointer shrink-0"
        >
          <RefreshCw :size="16" />
          <span>Escanear obra</span>
        </button>

        <button
          v-else
          type="button"
          title="Detener el escaneo en curso"
          class="inline-flex items-center justify-center gap-2 px-5 py-2.5 rounded-xl bg-rose-600 hover:bg-rose-700 text-white text-sm font-semibold shadow-sm transition cursor-pointer shrink-0"
          @click="detenerEscaneoEnCurso"
        >
          <Loader2 :size="16" class="animate-spin" />
          <span>Detener escaneo</span>
        </button>

        <button
          type="button"
          :disabled="bloquearPeticionesAryve || limpiandoTodo || loadingScan || !resultado || totalNegativosTipo1Resultado === 0"
          class="inline-flex items-center justify-center gap-2 px-4 py-2.5 rounded-xl bg-emerald-600 hover:bg-emerald-700 disabled:opacity-45 disabled:hover:bg-emerald-600 text-white text-sm font-semibold shadow-sm transition cursor-pointer disabled:cursor-not-allowed shrink-0"
          title="Solo depura insumos negativos de Tipo 1 (claves 1xxxxxx)"
          @click="limpiarTodosLosNegativos"
        >
          <Loader2 v-if="limpiandoTodo" :size="16" class="animate-spin" />
          <Sparkles v-else :size="16" />
          <span>
            {{
              limpiandoTodo
                ? `Limpiando ${limpiarProgress}%`
                : resultado && totalNegativosTipo1Resultado > 0
                  ? `Limpiar Tipo 1 (${totalNegativosTipo1Resultado})`
                  : 'Limpiar Tipo 1'
            }}
          </span>
        </button>
      </form>

      <p
        v-if="loadingObras"
        class="text-[11px] text-slate-400"
      >
        Cargando catálogo de obras vigentes...
      </p>

      <div
        v-if="errorMsg"
        class="rounded-xl bg-rose-50 border border-rose-200 text-rose-700 px-3.5 py-2.5 text-xs sm:text-sm flex items-center gap-2"
      >
        <AlertTriangle :size="16" class="shrink-0" />
        <span>{{ errorMsg }}</span>
      </div>
    </section>

    <!-- Layout de 2 recuadros: OBRAS (izquierda con scroll) + Detalle de tarjetas (derecha con scroll) -->
    <div class="grid grid-cols-1 lg:grid-cols-12 gap-4 lg:h-[calc(100vh-250px)] lg:min-h-[520px]">
      <!-- Recuadro izquierdo: OBRAS -->
      <aside class="lg:col-span-4 xl:col-span-3 flex flex-col max-h-[380px] lg:max-h-none lg:h-full rounded-2xl bg-white border border-slate-200/80 shadow-sm overflow-hidden">
        <div class="px-3.5 py-3 border-b border-slate-100 bg-slate-50/70 space-y-2.5 shrink-0">
          <div class="flex items-center justify-between gap-2">
            <div class="flex items-center gap-2 min-w-0">
              <span class="px-2 py-0.5 rounded-md bg-[#0069aa] text-white text-[11px] font-extrabold uppercase tracking-wider">
                OBRAS
              </span>
              <span class="text-[11px] font-semibold text-slate-500 tabular-nums truncate">
                {{ auditoriaObrasFiltradas.length }}
                <template v-if="novedades"> · {{ novedades.registros.length }} reg. API</template>
              </span>
            </div>
            <button
              type="button"
              :disabled="loadingNovedades || loadingCartera"
              title="Consultar API y actualizar obras"
              class="inline-flex items-center gap-1 px-2 py-1 rounded-lg border border-slate-200 bg-white hover:bg-slate-100 text-[11px] font-semibold text-slate-600 transition cursor-pointer disabled:opacity-50 shrink-0"
              @click="actualizarListaAuditoria"
            >
              <Loader2 v-if="loadingNovedades || loadingCartera" :size="12" class="animate-spin" />
              <RefreshCw v-else :size="12" />
              <span>Actualizar</span>
            </button>
          </div>

          <div class="relative">
            <Search :size="13" class="absolute left-2.5 top-1/2 -translate-y-1/2 text-slate-400 pointer-events-none" />
            <input
              v-model="busquedaObraNovedad"
              type="text"
              placeholder="Buscar obra..."
              class="w-full pl-8 pr-2.5 py-1.5 rounded-xl border border-slate-200 bg-white text-xs text-slate-700 placeholder:text-slate-400 focus:outline-none focus:ring-2 focus:ring-sky-500/20 focus:border-sky-400"
            />
          </div>
        </div>

        <div class="flex-1 overflow-y-auto divide-y divide-slate-100">
          <div
            v-if="errorNovedades"
            class="m-3 rounded-xl bg-amber-50 border border-amber-200 text-amber-800 px-3 py-2 text-xs"
          >
            {{ errorNovedades }}
          </div>

          <div
            v-else-if="(loadingNovedades || loadingCartera) && auditoriaObrasFiltradas.length === 0"
            class="py-10 px-4 text-center text-xs text-slate-400 flex flex-col items-center gap-2"
          >
            <Loader2 :size="18" class="animate-spin text-sky-600" />
            <span>Cargando obras...</span>
          </div>

          <div
            v-else-if="auditoriaObrasFiltradas.length === 0"
            class="py-10 px-4 text-center text-xs text-slate-400"
          >
            Sin obras encontradas.
          </div>

          <div
            v-for="o in auditoriaObrasFiltradas"
            :key="o.clave"
            class="p-3 transition cursor-pointer hover:bg-slate-50/90"
            :class="obraAuditoriaClave === o.clave ? 'bg-sky-50/80 border-l-4 border-l-[#0069aa]' : ''"
            @click="seleccionarObraEnAuditoria(o)"
          >
            <div class="flex items-start justify-between gap-2">
              <div class="min-w-0">
                <div class="flex items-center gap-1.5 flex-wrap">
                  <span class="px-1.5 py-0.5 rounded bg-slate-900 text-white text-[11px] font-bold">
                    {{ o.clave }}
                  </span>
                  <span
                    v-if="o.es_api || apiClavesSet.has(o.clave.toUpperCase())"
                    class="px-1.5 py-0.5 rounded bg-sky-50 text-sky-700 border border-sky-200 text-[9px] font-extrabold uppercase tracking-wider"
                  >API</span>
                </div>
                <p class="text-xs font-medium text-slate-700 truncate mt-1" :title="o.nombre">
                  {{ o.nombre }}
                </p>
              </div>
              <span
                class="shrink-0 px-2 py-0.5 rounded-full text-[10px] font-bold tabular-nums"
                :class="
                  o.es_api
                    ? 'bg-sky-100 text-sky-800'
                    : o.total_suministros_negativos > 0
                      ? 'bg-rose-50 text-rose-700 border border-rose-200/70'
                      : 'bg-emerald-50 text-emerald-700 border border-emerald-200/70'
                "
              >
                {{ o.es_api ? `${o.total_tarjetas} tarj.` : `${o.total_suministros_negativos} neg.` }}
              </span>
            </div>

            <div class="mt-1 text-[10px] text-slate-400">
              <span v-if="o.es_api">{{ o.nuevos }} registro(s) API · Sin analizar</span>
              <span v-else>Guardado: {{ o.fecha || 'Historial' }}</span>
            </div>
          </div>
        </div>
      </aside>

      <!-- Recuadro derecho: Información de tarjetas estilo KB5 / Reporte de Insumos -->
      <div class="lg:col-span-8 xl:col-span-9 flex flex-col min-h-[420px] lg:h-full rounded-2xl bg-white border border-slate-200/80 shadow-sm overflow-hidden">
        <div class="flex-1 overflow-y-auto p-3.5 sm:p-4 space-y-4">
          <!-- Progreso de escaneo dentro del recuadro derecho -->
          <div
            v-if="loadingScan"
            class="rounded-xl bg-slate-50 border border-slate-200/80 px-3.5 py-3 space-y-2"
          >
            <div class="flex items-center justify-between gap-2 text-xs text-slate-600 font-medium">
              <span class="flex items-center gap-2 min-w-0">
                <Loader2 :size="14" class="animate-spin text-sky-600 shrink-0" />
                <span class="truncate">{{ scanMessage || 'Escaneando obra...' }}</span>
              </span>
              <span class="font-bold text-slate-800 shrink-0">{{ scanProgress }}%</span>
            </div>
            <div class="h-1.5 w-full rounded-full bg-slate-200 overflow-hidden">
              <div
                class="h-full rounded-full bg-[#0069aa] transition-all duration-300"
                :style="{ width: `${Math.min(100, Math.max(5, scanProgress))}%` }"
              />
            </div>
          </div>

          <!-- Obra ya guardada en Historial (mismo diseño exacto que KB5) -->
          <template v-else-if="!resultado && obraAuditoriaClave && loadingDetalle">
            <div class="py-12 flex items-center justify-center gap-2 text-xs text-slate-500">
              <Loader2 :size="16" class="animate-spin text-rose-500" />
              <span>Cargando detalle de {{ obraAuditoriaClave }}...</span>
            </div>
          </template>

          <template v-else-if="!resultado && obraAuditoriaClave && detalleGuardado">
            <div class="flex flex-wrap items-start justify-between gap-2">
              <div class="flex items-start gap-2 min-w-0">
                <span class="px-2.5 py-1 rounded-lg bg-slate-900 text-white text-xs font-bold shrink-0">{{ detalleGuardado.clave }}</span>
                <span
                  v-if="apiClavesSet.has(detalleGuardado.clave.toUpperCase())"
                  class="px-2 py-1 rounded-lg bg-sky-50 text-sky-700 border border-sky-200 text-[10px] font-extrabold uppercase tracking-wider shrink-0"
                >API</span>
                <div class="min-w-0">
                  <p class="text-xs sm:text-sm font-semibold text-slate-800 leading-snug">{{ detalleGuardado.nombre }}</p>
                  <p class="text-[11px] text-slate-400 mt-0.5">Guardado: {{ fmtFecha(detalleGuardado.fecha_escaneo) }}</p>
                </div>
              </div>
            </div>

            <div class="grid grid-cols-3 gap-2 text-center">
              <div class="rounded-xl bg-amber-50/70 border border-amber-100 p-2.5">
                <p class="text-lg font-bold text-amber-600 tabular-nums">{{ detalleGuardado.total_fraccionadas }}</p>
                <p class="text-[10px] font-medium text-slate-500 uppercase">Fraccionadas</p>
              </div>
              <button
                type="button"
                class="rounded-xl p-2.5 transition cursor-pointer border"
                :class="tabDetalleHistorial === 'negativos' ? 'bg-rose-50 border-rose-300 ring-2 ring-rose-200/70' : 'bg-rose-50/50 border-rose-100 hover:bg-rose-50'"
                @click="tabDetalleHistorial = 'negativos'"
              >
                <p class="text-lg font-bold text-rose-700 tabular-nums">{{ detalleGuardado.total_suministros_negativos }}</p>
                <p class="text-[10px] font-semibold text-rose-700/80 uppercase">Negativos</p>
              </button>
              <button
                type="button"
                class="rounded-xl p-2.5 transition cursor-pointer border"
                :class="tabDetalleHistorial === 'corregidos' ? 'bg-emerald-50 border-emerald-300 ring-2 ring-emerald-200/70' : 'bg-emerald-50/50 border-emerald-100 hover:bg-emerald-50'"
                @click="tabDetalleHistorial = 'corregidos'"
              >
                <p class="text-lg font-bold text-emerald-700 tabular-nums">{{ detalleGuardado.corregidos?.length ?? detalleGuardado.total_corregidos ?? 0 }}</p>
                <p class="text-[10px] font-semibold text-emerald-700/80 uppercase">Corregidos</p>
              </button>
            </div>

            <div class="flex flex-col sm:flex-row sm:items-center gap-2">
              <div class="relative flex-1">
                <Search :size="13" class="absolute left-3 top-1/2 -translate-y-1/2 text-slate-400 pointer-events-none" />
                <input
                  v-model="filtroDetalle"
                  type="text"
                  placeholder="Filtrar tarjeta o insumo..."
                  class="w-full pl-8 pr-3 py-1.5 rounded-xl border border-slate-200 bg-slate-50 text-xs placeholder:text-slate-400 focus:outline-none focus:ring-2 focus:ring-slate-300 focus:bg-white"
                />
              </div>

              <div v-if="tabDetalleHistorial === 'negativos'" class="flex flex-wrap items-center gap-2 shrink-0">
                <select
                  v-model="filtroTipoHistorial"
                  aria-label="Filtrar por tipo de insumo"
                  class="px-2.5 py-1.5 rounded-xl border border-slate-200 bg-slate-50 text-slate-700 text-[11px] font-semibold focus:outline-none focus:ring-2 focus:ring-slate-300 focus:bg-white cursor-pointer"
                >
                  <option v-for="tp in conteoHistorialTipos.tipos" :key="tp.tipo" :value="tp.tipo">
                    Tipo {{ tp.tipo }} ({{ tp.count }})
                  </option>
                  <option value="todos">Todos ({{ conteoHistorialTipos.todos }})</option>
                </select>

                <button
                  v-if="conteoHistorialTipos.tipo1 > 0"
                  type="button"
                  :disabled="bloquearPeticionesAryve || limpiandoTodo || generandoExplosion"
                  class="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-emerald-600 hover:bg-emerald-700 disabled:opacity-45 disabled:cursor-not-allowed text-white text-[11px] font-semibold shadow-xs transition cursor-pointer"
                  @click="limpiarTipo1DesdeHistorial()"
                >
                  <Loader2 v-if="limpiandoTodo" :size="12" class="animate-spin" />
                  <Sparkles v-else :size="12" />
                  <span>Limpiar Tipo 1 ({{ conteoHistorialTipos.tipo1 }})</span>
                </button>

                <button
                  type="button"
                  :disabled="bloquearPeticionesAryve || generandoExplosion || limpiandoTodo"
                  class="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl border border-rose-300 bg-rose-50 hover:bg-rose-100 disabled:opacity-45 disabled:cursor-not-allowed text-rose-700 text-[11px] font-semibold shadow-xs transition cursor-pointer"
                  @click="generarExplosionDesdeHistorial()"
                >
                  <Loader2 v-if="generandoExplosion" :size="12" class="animate-spin" />
                  <GitBranch v-else :size="12" />
                  <span>{{ generandoExplosion ? 'Generando explosión...' : 'Generar explosión' }}</span>
                </button>
              </div>
            </div>

            <template v-if="tabDetalleHistorial === 'corregidos'">
              <p v-if="!(detalleGuardado.corregidos?.length)" class="text-xs text-slate-400 text-center py-8">
                Aún no hay insumos corregidos registrados para esta obra.
              </p>
              <div v-else class="divide-y divide-slate-100">
                <div v-for="g in corregidosAgrupados" :key="g.id_wbs" class="py-3 first:pt-1 last:pb-1 space-y-1.5">
                  <div class="flex items-start justify-between gap-3">
                    <p class="text-xs font-semibold text-slate-800 leading-snug min-w-0">
                      <span class="font-mono font-bold text-emerald-700 mr-1.5">{{ g.codigo }}</span>{{ g.nombre }}
                    </p>
                    <span class="px-2 py-0.5 rounded-full bg-emerald-50 text-emerald-700 text-[10px] font-bold tabular-nums shrink-0">{{ g.items.length }}</span>
                  </div>
                  <div class="ml-1 pl-3 border-l-2 border-emerald-200/80 space-y-0.5">
                    <div v-for="(c, i) in g.items" :key="i" class="flex items-baseline gap-2.5 py-0.5 px-1.5 -mx-1.5 rounded-md">
                      <span class="font-mono text-[11px] font-medium text-emerald-700 tabular-nums shrink-0 w-[4.75rem]">{{ c.clave || '—' }}</span>
                      <span class="text-[11px] text-slate-600 leading-snug min-w-0 flex-1">{{ c.nombre || 'Sin nombre' }}</span>
                    </div>
                  </div>
                </div>
              </div>
            </template>

            <template v-else>
              <p v-if="detalleGuardado.detalle.length === 0" class="text-sm text-emerald-600 font-semibold text-center py-8">
                Sin insumos negativos en el último escaneo.
              </p>
              <p v-else-if="detalleFiltrado.length === 0" class="text-xs text-slate-400 text-center py-6">
                Sin coincidencias para el filtro actual.
              </p>
              <div v-else class="divide-y divide-slate-100">
                <div v-for="t in detalleFiltrado" :key="t.id_wbs" class="py-3 first:pt-1 last:pb-1 space-y-1.5">
                  <div class="flex items-start justify-between gap-3">
                    <p class="text-xs font-semibold text-slate-800 leading-snug min-w-0">
                      <span class="font-mono font-bold text-sky-700 mr-1.5">{{ t.codigo }}</span>{{ t.nombre }}
                    </p>
                    <div class="flex items-center gap-1.5 shrink-0">
                      <button
                        v-if="t.negativos.some((n) => esInsumoTipo1(n.clave))"
                        type="button"
                        :disabled="bloquearPeticionesAryve || limpiandoTodo"
                        class="inline-flex items-center gap-1 px-2 py-0.5 rounded-md bg-emerald-50 hover:bg-emerald-100 disabled:opacity-45 text-emerald-700 border border-emerald-200 text-[10px] font-bold transition cursor-pointer"
                        @click="limpiarTipo1DesdeHistorial(t)"
                      >
                        <Sparkles :size="10" />
                        <span>Limpiar</span>
                      </button>
                      <span class="px-2 py-0.5 rounded-full bg-rose-50 text-rose-700 text-[10px] font-bold tabular-nums">{{ t.negativos.length }}</span>
                    </div>
                  </div>
                  <div class="ml-1 pl-3 border-l-2 border-slate-200 space-y-0.5">
                    <div v-for="n in t.negativos" :key="`${n.id_asignacion}-${n.id}-${n.clave}`" class="flex items-baseline gap-2.5 py-0.5 px-1.5 -mx-1.5 rounded-md hover:bg-slate-50/90">
                      <span class="font-mono text-[11px] font-medium text-sky-700 tabular-nums shrink-0 w-[4.75rem]">{{ n.clave || '—' }}</span>
                      <span class="text-[11px] text-slate-600 leading-snug min-w-0 flex-1">{{ n.nombre || 'Sin nombre' }}</span>
                      <span class="px-1.5 py-0.5 rounded text-[9px] font-bold shrink-0" :class="esInsumoTipo1(n.clave) ? 'bg-emerald-50 text-emerald-700 border border-emerald-200/80' : 'bg-slate-100 text-slate-500 border border-slate-200/70'">
                        Tipo {{ tipoInsumoPorClave(n.clave) || '?' }}
                      </span>
                    </div>
                  </div>
                </div>
              </div>
            </template>
          </template>

          <!-- Obra nueva de la API (aún sin analizar: Limpiar y Explosión bloqueados + botón Analizar) -->
          <template v-else-if="!resultado && obraHistorialNovedad">
            <div class="flex flex-wrap items-start justify-between gap-2">
              <div class="flex items-start gap-2 min-w-0">
                <span class="px-2.5 py-1 rounded-lg bg-slate-900 text-white text-xs font-bold shrink-0">{{ obraHistorialNovedad.clave }}</span>
                <span class="px-2 py-1 rounded-lg bg-sky-50 text-sky-700 border border-sky-200 text-[10px] font-extrabold uppercase tracking-wider shrink-0">API</span>
                <div class="min-w-0">
                  <p class="text-xs sm:text-sm font-semibold text-slate-800 leading-snug">{{ obraHistorialNovedad.nombre }}</p>
                  <p class="text-[11px] text-slate-400 mt-0.5">
                    IdObra {{ obraHistorialNovedad.id_obra }} · {{ obraHistorialNovedad.total_tarjetas }} tarjeta(s) en API · Pendiente de analizar
                  </p>
                </div>
              </div>
            </div>

            <div class="grid grid-cols-3 gap-2 text-center">
              <div class="rounded-xl bg-amber-50/70 border border-amber-100 p-2.5">
                <p class="text-lg font-bold text-amber-600 tabular-nums">0</p>
                <p class="text-[10px] font-medium text-slate-500 uppercase">Fraccionadas</p>
              </div>
              <div class="rounded-xl bg-rose-50/50 border border-rose-100 p-2.5">
                <p class="text-lg font-bold text-rose-700 tabular-nums">{{ obraHistorialNovedad.total_registros }}</p>
                <p class="text-[10px] font-semibold text-rose-700/80 uppercase">Registros API</p>
              </div>
              <div class="rounded-xl bg-emerald-50/50 border border-emerald-100 p-2.5">
                <p class="text-lg font-bold text-emerald-700 tabular-nums">0</p>
                <p class="text-[10px] font-semibold text-emerald-700/80 uppercase">Corregidos</p>
              </div>
            </div>

            <div class="flex flex-col sm:flex-row sm:items-center gap-2">
              <div class="relative flex-1">
                <Search :size="13" class="absolute left-3 top-1/2 -translate-y-1/2 text-slate-400 pointer-events-none" />
                <input
                  v-model="filtroDetalle"
                  type="text"
                  placeholder="Filtrar IdRegistroKontrol o IdTarjeta..."
                  class="w-full pl-8 pr-3 py-1.5 rounded-xl border border-slate-200 bg-slate-50 text-xs placeholder:text-slate-400 focus:outline-none focus:ring-2 focus:ring-slate-300 focus:bg-white"
                />
              </div>

              <div class="flex flex-wrap items-center gap-2 shrink-0">
                <button
                  type="button"
                  disabled
                  title="Analiza la obra primero para detectar insumos Tipo 1"
                  class="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-slate-200 text-slate-400 text-[11px] font-semibold cursor-not-allowed"
                >
                  <Sparkles :size="12" />
                  <span>Limpiar Tipo 1</span>
                </button>

                <button
                  type="button"
                  disabled
                  title="Analiza la obra primero para habilitar Generar explosión"
                  class="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl border border-slate-200 bg-slate-100 text-slate-400 text-[11px] font-semibold cursor-not-allowed"
                >
                  <GitBranch :size="12" />
                  <span>Generar explosión</span>
                </button>

                <button
                  type="button"
                  class="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-xl bg-[#0069aa] hover:bg-sky-800 text-white text-[11px] font-bold shadow-xs transition cursor-pointer"
                  @click="analizarObraSeleccionada"
                >
                  <RefreshCw :size="12" />
                  <span>Analizar ({{ obraHistorialNovedad.total_tarjetas }} tarj.)</span>
                </button>
              </div>
            </div>

            <div class="rounded-xl border border-slate-200 bg-white overflow-hidden">
              <div class="px-3.5 py-2 bg-slate-50 border-b border-slate-200 flex items-center justify-between text-[11px] font-semibold text-slate-600">
                <span>Tarjetas detectadas por get_registros_kontrol_nuevos.php</span>
                <span class="text-slate-400">Presiona Analizar para cruzar con Frente y Partida</span>
              </div>
              <div class="overflow-x-auto">
                <table class="w-full border-collapse text-xs">
                  <thead>
                    <tr class="bg-slate-100/80 text-[10px] font-bold uppercase text-slate-600 border-b border-slate-200">
                      <th class="px-3 py-2 text-left w-12">#</th>
                      <th class="px-3 py-2 text-left">IdRegistroKontrol</th>
                      <th class="px-3 py-2 text-left">IdTarjeta</th>
                      <th class="px-3 py-2 text-left">IdObra</th>
                    </tr>
                  </thead>
                  <tbody class="divide-y divide-slate-100 font-mono">
                    <tr
                      v-for="(reg, idx) in obraHistorialNovedad.registros.filter(r => !filtroDetalle.trim() || String(r.IdRegistroKontrol).includes(filtroDetalle.trim()) || String(r.IdTarjeta).includes(filtroDetalle.trim()))"
                      :key="reg.IdRegistroKontrol"
                      class="hover:bg-slate-50/80"
                    >
                      <td class="px-3 py-1.5 text-slate-400">{{ idx + 1 }}</td>
                      <td class="px-3 py-1.5 font-semibold text-slate-800">{{ reg.IdRegistroKontrol }}</td>
                      <td class="px-3 py-1.5 text-sky-700 font-semibold">{{ reg.IdTarjeta }}</td>
                      <td class="px-3 py-1.5 text-slate-500">{{ reg.IdObra }}</td>
                    </tr>
                  </tbody>
                </table>
              </div>
            </div>
          </template>

          <!-- Estado inicial vacío -->
          <div
            v-if="!resultado && !loadingScan && !obraAuditoriaClave"
            class="h-full min-h-[320px] flex flex-col items-center justify-center text-center p-6 space-y-2"
          >
            <Layers :size="30" class="text-slate-300" />
            <p class="text-sm font-semibold text-slate-700">
              Selecciona una obra en el recuadro OBRAS
            </p>
            <p class="text-xs text-slate-400 max-w-md">
              Las obras ya guardadas muestran sus negativos listas para limpiar. Las obras nuevas de la API muestran sus tarjetas y el botón <strong>Analizar</strong>.
            </p>
          </div>

          <!-- Resultados -->
          <template v-if="resultado">
            <!-- Barra OBRA estilo Reporte de Insumos -->
            <div class="rounded-xl bg-gradient-to-r from-[#0069aa] to-blue-600 text-white px-4 py-2.5 shadow-xs flex flex-wrap items-center justify-between gap-2">
              <div class="flex items-center gap-2 min-w-0">
                <span class="text-[10px] font-extrabold uppercase tracking-wider px-1.5 py-0.5 rounded bg-white/15 shrink-0">
                  OBRA
                </span>
                <span class="text-xs sm:text-sm font-bold truncate">
                  {{ resultado.obra.clave }} — {{ resultado.obra.nombre }}
                </span>
              </div>
              <span class="text-[11px] text-sky-100 font-medium shrink-0">
                {{ tarjetasFiltradas.length }} tarjetas en {{ gruposPorFrente.length }} frentes
              </span>
            </div>

            <!-- KPIs compactos -->
            <div class="grid grid-cols-2 sm:grid-cols-4 gap-2.5">
              <div class="rounded-xl bg-slate-50/80 border border-slate-200/80 p-3">
                <p class="text-[10px] font-semibold text-slate-500 uppercase tracking-wide">Tarjetas WBS</p>
                <p class="mt-0.5 text-lg font-bold text-slate-900">{{ resultado.resumen.total_tarjetas_wbs }}</p>
                <p class="text-[10px] text-slate-400">{{ resultado.resumen.total_con_kontrol }} con Kontrol</p>
              </div>
              <div class="rounded-xl bg-slate-50/80 border border-slate-200/80 p-3">
                <p class="text-[10px] font-semibold text-slate-500 uppercase tracking-wide">Fraccionadas</p>
                <p class="mt-0.5 text-lg font-bold text-amber-600">{{ resultado.resumen.total_fraccionadas }}</p>
                <p class="text-[10px] text-slate-400">2+ contratos</p>
              </div>
              <div class="rounded-xl bg-slate-50/80 border border-slate-200/80 p-3">
                <p class="text-[10px] font-semibold text-slate-500 uppercase tracking-wide">c/ Negativos</p>
                <p class="mt-0.5 text-lg font-bold text-rose-600">{{ resultado.resumen.total_anomalias }}</p>
                <p class="text-[10px] text-slate-400">Con ID &lt; 0</p>
              </div>
              <div class="rounded-xl bg-slate-50/80 border border-slate-200/80 p-3">
                <p class="text-[10px] font-semibold text-slate-500 uppercase tracking-wide">Suministros Neg.</p>
                <p class="mt-0.5 text-lg font-bold text-rose-700">
                  {{ resultado.resumen.total_suministros_negativos ?? resultado.resumen.monto_negativo_total }}
                </p>
                <p class="text-[10px] text-slate-400">Total insumos &lt; 0</p>
              </div>
            </div>

            <!-- Filtros -->
            <div class="space-y-3">
              <div class="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2.5">
                <div class="flex flex-wrap items-center gap-1.5">
                  <button
                    type="button"
                    class="px-3 py-1.5 rounded-xl text-xs font-semibold transition cursor-pointer"
                    :class="
                      filtroVista === 'anomalias'
                        ? 'bg-rose-600 text-white shadow-sm'
                        : 'bg-slate-100 text-slate-600 hover:bg-slate-200/70'
                    "
                    @click="filtroVista = 'anomalias'"
                  >
                    Solo anomalías ({{ resultado.resumen.total_anomalias }})
                  </button>
                  <button
                    type="button"
                    class="px-3 py-1.5 rounded-xl text-xs font-semibold transition cursor-pointer"
                    :class="
                      filtroVista === 'fraccionadas'
                        ? 'bg-amber-600 text-white shadow-sm'
                        : 'bg-slate-100 text-slate-600 hover:bg-slate-200/70'
                    "
                    @click="filtroVista = 'fraccionadas'"
                  >
                    Fraccionadas ({{ resultado.resumen.total_fraccionadas }})
                  </button>
                  <button
                    type="button"
                    class="px-3 py-1.5 rounded-xl text-xs font-semibold transition cursor-pointer"
                    :class="
                      filtroVista === 'todas'
                        ? 'bg-slate-900 text-white shadow-sm'
                        : 'bg-slate-100 text-slate-600 hover:bg-slate-200/70'
                    "
                    @click="filtroVista = 'todas'"
                  >
                    Todas ({{ resultado.resumen.total_con_kontrol }})
                  </button>
                </div>

                <div class="relative w-full sm:w-64">
                  <Search
                    :size="14"
                    class="absolute left-3 top-1/2 -translate-y-1/2 text-slate-400 pointer-events-none"
                  />
                  <input
                    v-model="busquedaTexto"
                    type="text"
                    placeholder="Filtrar por código, clave o frente..."
                    class="w-full pl-8 pr-3 py-1.5 rounded-xl border border-slate-200 bg-slate-50 text-xs text-slate-700 placeholder:text-slate-400 focus:outline-none focus:ring-2 focus:ring-slate-300 focus:bg-white"
                  />
                </div>
              </div>

              <!-- Sin coincidencias -->
              <div
                v-if="tarjetasFiltradas.length === 0"
                class="py-10 text-center space-y-1.5"
              >
                <CheckCircle2 :size="26" class="mx-auto text-emerald-500" />
                <p class="text-sm font-semibold text-slate-700">
                  No hay tarjetas en este filtro
                </p>
                <p class="text-xs text-slate-400">
                  Cambia de pestaña o limpia el filtro de búsqueda para ver más registros.
                </p>
              </div>

              <!-- Vista seccionada por Frente y Partida -->
              <div v-else class="space-y-4">

          <div
            v-if="limpiandoTodo"
            class="rounded-xl border border-emerald-200 bg-emerald-50/70 px-3 py-2 space-y-1.5"
          >
            <div class="flex items-center justify-between text-[11px] font-semibold text-emerald-800">
              <span class="inline-flex items-center gap-1.5">
                <Loader2 :size="13" class="animate-spin" />
                {{ limpiarMessage }}
              </span>
              <span class="tabular-nums">{{ limpiarProgress }}%</span>
            </div>
            <div class="h-1.5 w-full rounded-full bg-emerald-100 overflow-hidden">
              <div class="h-full bg-emerald-500 transition-all duration-300" :style="{ width: `${limpiarProgress}%` }" />
            </div>
          </div>

          <div
            v-else-if="limpiarResumen"
            class="rounded-xl border border-emerald-200 bg-emerald-50 px-3 py-2 text-xs font-medium text-emerald-800 flex items-center justify-between gap-2"
          >
            <span class="inline-flex items-center gap-1.5">
              <CheckCircle2 :size="14" class="text-emerald-600 shrink-0" />
              {{ limpiarResumen }}
            </span>
            <button
              type="button"
              class="text-[11px] font-semibold text-emerald-700 hover:underline cursor-pointer shrink-0"
              @click="ejecutarEscaneo"
            >
              Re-escanear
            </button>
          </div>

          <!-- Lista de Frentes -->
          <div
            v-for="frente in gruposPorFrente"
            :key="frente.key"
            class="space-y-2.5"
          >
            <!-- Pill Frente -->
            <button
              type="button"
              class="inline-flex items-center gap-2 px-3 py-1.5 rounded-xl bg-sky-50 hover:bg-sky-100/80 border border-sky-200/90 text-sky-900 transition cursor-pointer"
              @click="toggleFrente(frente.key)"
            >
              <ChevronRight
                v-if="frentesColapsados[frente.key]"
                :size="14"
                class="text-sky-600 shrink-0"
              />
              <ChevronDown
                v-else
                :size="14"
                class="text-sky-600 shrink-0"
              />
              <span class="text-[11px] font-bold text-sky-600 uppercase tracking-wide">
                Frente {{ frente.codigo }}
              </span>
              <span v-if="frente.nombre" class="text-xs font-bold text-slate-800">
                {{ frente.nombre }}
              </span>
              <span class="ml-1 px-1.5 py-0.5 rounded-md bg-white/90 border border-sky-200 text-[10px] font-semibold text-sky-700">
                {{ frente.totalTarjetas }}
              </span>
            </button>

            <!-- Contenido del Frente con línea guía -->
            <div
              v-show="!frentesColapsados[frente.key]"
              class="ml-2 sm:ml-3 pl-3 sm:pl-4 border-l-2 border-sky-200/80 space-y-3"
            >
              <div
                v-for="partida in frente.partidas"
                :key="partida.key"
                class="space-y-2"
              >
                <!-- Pill Partida -->
                <div class="inline-flex flex-wrap items-center gap-2 px-3 py-1 rounded-xl bg-slate-100/90 border border-slate-200/90">
                  <span class="text-[11px] font-bold text-slate-500 uppercase tracking-wide">
                    Partida {{ partida.codigo }}
                  </span>
                  <span v-if="partida.nombre" class="text-xs font-semibold text-slate-800">
                    {{ partida.nombre }}
                  </span>
                  <span class="px-1.5 py-0.5 rounded bg-white border border-slate-200 text-[10px] font-semibold text-slate-500">
                    {{ partida.tarjetas.length }}
                  </span>
                </div>

                <!-- Tarjetas de la Partida (Desktop) -->
                <div class="hidden md:block overflow-x-auto border border-slate-200/80 rounded-xl bg-white">
                  <table class="min-w-full text-left border-collapse">
                    <thead class="bg-slate-50/90 border-b border-slate-200 text-[11px] font-semibold text-slate-500 uppercase tracking-wider">
                      <tr>
                        <th class="py-2 px-3">Código / Clave</th>
                        <th class="py-2 px-3">Tarjeta / Diagnóstico</th>
                        <th class="py-2 px-3">Contratos (PptoKontrol)</th>
                        <th class="py-2 px-3 text-right">Importe Tope</th>
                        <th class="py-2 px-3 text-right">Costo Asignado</th>
                        <th class="py-2 px-3 text-right">Por Asignar</th>
                      </tr>
                    </thead>
                    <tbody class="divide-y divide-slate-100 text-xs">
                      <tr
                        v-for="t in partida.tarjetas"
                        :key="t.id_wbs"
                        class="hover:bg-slate-50/70 align-top"
                      >
                        <td class="py-2.5 px-3 whitespace-nowrap">
                          <div class="font-bold text-slate-900">{{ t.codigo }}</div>
                          <div class="inline-block mt-1 px-2 py-0.5 rounded-md bg-cyan-50 text-cyan-700 border border-cyan-200/70 font-mono text-[11px] font-semibold">
                            {{ t.clave }}
                          </div>
                          <div v-if="t.fraccionada" class="mt-1.5">
                            <span class="inline-flex items-center gap-1 px-2 py-0.5 rounded-md bg-amber-50 text-amber-700 border border-amber-200/80 text-[10px] font-semibold">
                              <GitBranch :size="11" />
                              {{ t.filas_count }} contratos
                            </span>
                          </div>
                        </td>

                        <td class="py-2.5 px-3 max-w-xs">
                          <p class="font-medium text-slate-800 line-clamp-2">{{ t.nombre }}</p>
                          <div v-if="t.motivos.length" class="flex flex-wrap gap-1 mt-1.5">
                            <span
                              v-for="m in t.motivos"
                              :key="m"
                              class="px-1.5 py-0.5 rounded bg-rose-50 text-rose-700 border border-rose-200/80 text-[10px] font-medium"
                            >
                              {{ m }}
                            </span>
                          </div>
                        </td>

                        <td class="py-2.5 px-3">
                          <div class="space-y-1.5">
                            <div
                              v-for="f in t.filas"
                              :key="f.fila"
                              class="space-y-1"
                            >
                              <div class="flex flex-wrap items-center gap-2 text-[11px]">
                                <span class="font-bold text-slate-400 w-4">#{{ f.fila }}</span>
                                <span class="px-1.5 py-0.5 rounded bg-slate-100 text-slate-700 font-semibold">
                                  {{ f.tipo_kontrol }}
                                </span>
                                <span class="text-slate-500 font-mono">
                                  Cant: {{ fmtQty(f.cantidad) }}
                                </span>
                                <button
                                  v-if="(f.suministros_negativos_count ?? 0) > 0"
                                  type="button"
                                  class="inline-flex items-center gap-1 px-2 py-0.5 rounded-md bg-rose-50 hover:bg-rose-100 text-rose-700 border border-rose-200 text-[10px] font-bold cursor-pointer transition"
                                  @click="toggleSuministros(t.id_wbs, f.fila)"
                                >
                                  <span>{{ f.suministros_negativos_count }} en negativo</span>
                                  <ChevronDown v-if="isSuministrosAbierto(t.id_wbs, f.fila)" :size="11" />
                                  <ChevronRight v-else :size="11" />
                                </button>
                                <button
                                  v-if="negativosTipo1Fila(f) > 0 && f.id_asignacion != null"
                                  type="button"
                                  class="inline-flex items-center gap-1 px-2 py-0.5 rounded-md bg-emerald-50 hover:bg-emerald-100 disabled:opacity-50 text-emerald-700 border border-emerald-200 text-[10px] font-bold cursor-pointer disabled:cursor-not-allowed transition"
                                  :disabled="bloquearPeticionesAryve || Boolean(limpiandoFila[keyFila(t.id_wbs, f.id_asignacion)]) || limpiandoTodo"
                                  title="Depurar solo insumos negativos de Tipo 1"
                                  @click="limpiarFila(t, f)"
                                >
                                  <Loader2 v-if="limpiandoFila[keyFila(t.id_wbs, f.id_asignacion)]" :size="10" class="animate-spin" />
                                  <Sparkles v-else :size="10" />
                                  <span>Limpiar Tipo 1 ({{ negativosTipo1Fila(f) }})</span>
                                </button>
                                <span
                                  v-else-if="(f.suministros_negativos_count ?? 0) > 0"
                                  class="inline-flex items-center px-2 py-0.5 rounded-md bg-slate-100 text-slate-500 text-[10px] font-semibold"
                                  title="Esta fila solo contiene insumos que no son Tipo 1 y no se depuran"
                                >
                                  Sin Tipo 1
                                </span>
                              </div>

                              <div
                                v-if="(f.suministros_negativos_count ?? 0) > 0 && isSuministrosAbierto(t.id_wbs, f.fila)"
                                class="ml-6 rounded-lg bg-rose-50/50 border border-rose-200/70 p-2 space-y-1 text-[10px]"
                              >
                                <div
                                  v-for="sn in f.suministros_negativos"
                                  :key="`${sn.id}-${sn.clave}`"
                                  class="flex items-center justify-between gap-2 text-slate-700"
                                >
                                  <div class="flex items-center gap-1.5 min-w-0">
                                    <span class="font-mono font-bold text-rose-700 shrink-0">ID {{ sn.id }}</span>
                                    <span class="px-1 py-0.5 rounded bg-cyan-50 text-cyan-700 font-mono font-semibold shrink-0">{{ sn.clave }}</span>
                                    <span
                                      class="px-1 py-0.5 rounded text-[9px] font-semibold shrink-0"
                                      :class="esInsumoTipo1(sn.clave, sn.es_tipo_1) ? 'bg-emerald-50 text-emerald-700' : 'bg-slate-100 text-slate-500'"
                                    >
                                      {{ esInsumoTipo1(sn.clave, sn.es_tipo_1) ? 'Tipo 1' : `Tipo ${tipoInsumoDigito(sn.clave, sn.tipo_insumo) || '?'}` }}
                                    </span>
                                    <span class="truncate">{{ sn.nombre }}</span>
                                  </div>
                                  <span class="font-mono text-slate-500 shrink-0">{{ fmtQty(sn.cantidad) }} {{ sn.unidad }}</span>
                                </div>
                              </div>
                            </div>
                          </div>
                        </td>

                        <td class="py-2.5 px-3 text-right font-mono">
                          <div class="space-y-1.5">
                            <div
                              v-for="f in t.filas"
                              :key="f.fila"
                              class="text-[11px]"
                              :class="f.flags.includes('TOPE_CERO') ? 'text-amber-600 font-bold' : 'text-slate-600'"
                            >
                              {{ fmtMoney(f.importe_tope) }}
                            </div>
                          </div>
                        </td>

                        <td class="py-2.5 px-3 text-right font-mono">
                          <div class="space-y-1.5">
                            <div
                              v-for="f in t.filas"
                              :key="f.fila"
                              class="text-[11px] text-slate-700"
                            >
                              {{ fmtMoney(f.costo_asignado) }}
                            </div>
                          </div>
                        </td>

                        <td class="py-2.5 px-3 text-right font-mono">
                          <div class="space-y-1.5">
                            <div
                              v-for="f in t.filas"
                              :key="f.fila"
                              class="text-[11px] font-medium text-slate-500"
                            >
                              {{ fmtMoney(f.costo_por_asignar) }}
                            </div>
                          </div>
                        </td>
                      </tr>
                    </tbody>
                  </table>
                </div>

                <!-- Tarjetas de la Partida (Mobile) -->
                <div class="md:hidden space-y-2.5">
                  <article
                    v-for="t in partida.tarjetas"
                    :key="t.id_wbs"
                    class="rounded-xl border border-slate-200 bg-white p-3 space-y-2.5"
                  >
                    <div class="flex items-start justify-between gap-2">
                      <div class="flex items-center gap-2">
                        <span class="text-xs font-bold text-slate-900">{{ t.codigo }}</span>
                        <span class="px-2 py-0.5 rounded-md bg-cyan-50 text-cyan-700 border border-cyan-200/70 font-mono text-[11px] font-semibold">
                          {{ t.clave }}
                        </span>
                      </div>

                      <span
                        v-if="t.fraccionada"
                        class="inline-flex items-center gap-1 px-2 py-0.5 rounded-md bg-amber-50 text-amber-700 border border-amber-200/80 text-[10px] font-semibold shrink-0"
                      >
                        <GitBranch :size="11" />
                        {{ t.filas_count }}
                      </span>
                    </div>

                    <p class="text-xs font-medium text-slate-800 leading-snug">
                      {{ t.nombre }}
                    </p>

                    <div v-if="t.motivos.length" class="flex flex-wrap gap-1">
                      <span
                        v-for="m in t.motivos"
                        :key="m"
                        class="px-2 py-0.5 rounded bg-rose-50 text-rose-700 border border-rose-200/80 text-[10px] font-medium"
                      >
                        {{ m }}
                      </span>
                    </div>

                    <div class="space-y-1.5 pt-1 border-t border-slate-100">
                      <div
                        v-for="f in t.filas"
                        :key="f.fila"
                        class="rounded-lg bg-slate-50/90 border border-slate-200/60 p-2 text-[11px] space-y-1"
                      >
                        <div class="flex items-center justify-between gap-2">
                          <div class="flex items-center gap-1.5">
                            <span class="font-bold text-slate-400">#{{ f.fila }}</span>
                            <span class="font-semibold text-slate-800">{{ f.tipo_kontrol }}</span>
                          </div>
                          <div class="flex items-center gap-1.5">
                            <span class="font-mono text-slate-500">Cant: {{ fmtQty(f.cantidad) }}</span>
                            <button
                              v-if="(f.suministros_negativos_count ?? 0) > 0"
                              type="button"
                              class="inline-flex items-center gap-1 px-1.5 py-0.5 rounded bg-rose-50 text-rose-700 border border-rose-200 text-[10px] font-bold cursor-pointer"
                              @click="toggleSuministros(t.id_wbs, f.fila)"
                            >
                              <span>{{ f.suministros_negativos_count }} neg.</span>
                              <ChevronDown v-if="isSuministrosAbierto(t.id_wbs, f.fila)" :size="10" />
                              <ChevronRight v-else :size="10" />
                            </button>
                            <button
                              v-if="negativosTipo1Fila(f) > 0 && f.id_asignacion != null"
                              type="button"
                              class="inline-flex items-center gap-1 px-1.5 py-0.5 rounded bg-emerald-50 text-emerald-700 border border-emerald-200 text-[10px] font-bold cursor-pointer disabled:opacity-50 disabled:cursor-not-allowed"
                              :disabled="bloquearPeticionesAryve || Boolean(limpiandoFila[keyFila(t.id_wbs, f.id_asignacion)]) || limpiandoTodo"
                              @click="limpiarFila(t, f)"
                            >
                              <Loader2 v-if="limpiandoFila[keyFila(t.id_wbs, f.id_asignacion)]" :size="10" class="animate-spin" />
                              <Sparkles v-else :size="10" />
                              <span>Tipo 1 ({{ negativosTipo1Fila(f) }})</span>
                            </button>
                          </div>
                        </div>

                        <div
                          v-if="(f.suministros_negativos_count ?? 0) > 0 && isSuministrosAbierto(t.id_wbs, f.fila)"
                          class="rounded bg-white border border-rose-200/80 p-2 space-y-1 text-[10px]"
                        >
                          <div
                            v-for="sn in f.suministros_negativos"
                            :key="`${sn.id}-${sn.clave}`"
                            class="flex items-center justify-between gap-2"
                          >
                            <div class="flex items-center gap-1 min-w-0">
                              <span class="font-mono font-bold text-rose-700 shrink-0">{{ sn.id }}</span>
                              <span class="font-mono text-cyan-700 font-semibold shrink-0">{{ sn.clave }}</span>
                              <span class="truncate text-slate-700">{{ sn.nombre }}</span>
                            </div>
                            <span class="font-mono text-slate-500 shrink-0">{{ fmtQty(sn.cantidad) }}</span>
                          </div>
                        </div>

                        <div class="grid grid-cols-3 gap-2 pt-0.5 text-[10px]">
                          <div>
                            <span class="block text-slate-400">Tope</span>
                            <span class="font-mono font-semibold text-slate-700">{{ fmtMoney(f.importe_tope) }}</span>
                          </div>
                          <div>
                            <span class="block text-slate-400">Asignado</span>
                            <span class="font-mono font-semibold text-slate-700">{{ fmtMoney(f.costo_asignado) }}</span>
                          </div>
                          <div class="text-right">
                            <span class="block text-slate-400">Por Asignar</span>
                            <span class="font-mono font-medium text-slate-600">
                              {{ fmtMoney(f.costo_por_asignar) }}
                            </span>
                          </div>
                        </div>
                      </div>
                    </div>
                  </article>
                </div>
              </div>
            </div>
          </div>
        </div>
            </div>
          </template>
        </div>
      </div>
    </div>
    </div>

    <!-- Modal elegante de confirmación de limpieza (desktop centrado / móvil bottom-sheet) -->
    <Teleport to="body">
      <div
        v-if="modalLimpiarAbierto"
        class="fixed inset-0 z-50 flex items-end sm:items-center justify-center p-0 sm:p-4 bg-slate-950/45 backdrop-blur-[2px]"
        role="dialog"
        aria-modal="true"
        @click.self="cerrarModalLimpiar"
      >
        <div class="w-full sm:max-w-md rounded-t-3xl sm:rounded-2xl bg-white shadow-2xl border border-slate-200/80 overflow-hidden">
          <div class="px-5 pt-5 pb-4 space-y-4">
            <!-- Handle visual solo en móvil -->
            <div class="sm:hidden mx-auto w-10 h-1 rounded-full bg-slate-200 -mt-1 mb-2" />

            <div class="flex items-start gap-3.5">
              <div class="w-11 h-11 rounded-2xl bg-emerald-50 border border-emerald-200/80 flex items-center justify-center shrink-0">
                <Sparkles :size="20" class="text-emerald-600" />
              </div>
              <div class="min-w-0">
                <h3 class="text-base font-bold text-slate-900 leading-tight">
                  Limpiar negativos (Solo Tipo 1)
                </h3>
                <p class="text-xs text-slate-500 mt-1 leading-relaxed">
                  Solo se depurarán las asignaciones con insumos negativos de <strong>Tipo 1</strong> (claves 1xxxxxx) en Aryve.
                </p>
              </div>
            </div>

            <div class="grid grid-cols-3 gap-2 text-center">
              <div class="rounded-xl bg-slate-50 border border-slate-200/70 py-2.5 px-2">
                <p class="text-sm font-bold text-slate-900 truncate">{{ modalLimpiarObra.clave }}</p>
                <p class="text-[10px] font-semibold uppercase tracking-wide text-slate-400 mt-0.5">Obra</p>
              </div>
              <div class="rounded-xl bg-sky-50/70 border border-sky-200/70 py-2.5 px-2">
                <p class="text-sm font-bold text-sky-700 tabular-nums">{{ pendientesLimpiar.length }}</p>
                <p class="text-[10px] font-semibold uppercase tracking-wide text-slate-400 mt-0.5">
                  {{ pendientesLimpiar.length === 1 ? 'Asignación' : 'Asignaciones' }}
                </p>
              </div>
              <div class="rounded-xl bg-rose-50/70 border border-rose-200/70 py-2.5 px-2">
                <p class="text-sm font-bold text-rose-600 tabular-nums">{{ totalNegativosPendientesModal }}</p>
                <p class="text-[10px] font-semibold uppercase tracking-wide text-slate-400 mt-0.5">Negativos</p>
              </div>
            </div>
          </div>

          <div class="px-5 py-3.5 bg-slate-50/80 border-t border-slate-100 flex flex-col-reverse sm:flex-row sm:justify-end gap-2">
            <button
              type="button"
              class="w-full sm:w-auto px-4 py-2.5 sm:py-2 rounded-xl border border-slate-200 bg-white hover:bg-slate-50 text-sm sm:text-xs font-semibold text-slate-700 transition cursor-pointer"
              @click="cerrarModalLimpiar"
            >
              Cancelar
            </button>
            <button
              type="button"
              class="w-full sm:w-auto inline-flex items-center justify-center gap-1.5 px-5 py-2.5 sm:py-2 rounded-xl bg-emerald-600 hover:bg-emerald-700 text-white text-sm sm:text-xs font-bold shadow-sm transition cursor-pointer"
              @click="confirmarLimpiezaModal"
            >
              <Sparkles :size="14" />
              <span>Limpiar ahora</span>
            </button>
          </div>
        </div>
      </div>
    </Teleport>
  </div>
</template>
