<script setup lang="ts">
import {
  AlertOctagon,
  CalendarDays,
  CheckCircle2,
  ChevronLeft,
  ChevronRight,
  Eye,
  RefreshCw,
  TrendingUp,
  Users,
} from 'lucide-vue-next'
import { computed, onMounted, ref } from 'vue'
import {
  fetchAuditoriaEvolucion,
  type DiaEvolucion,
  type UsuarioEvolucion,
} from '../api'

type RangoDias = 7 | 30 | 90
type MetricaGrafica = 'total' | 'buenos' | 'fallos'

const rango = ref<RangoDias>(7)
const metrica = ref<MetricaGrafica>('total')
const offsetSemanas = ref(0)
const usuarioSeleccionado = ref('')
const diaSeleccionadoIdx = ref(6)

const cargando = ref(false)
const errorConexion = ref<string | null>(null)
const modoDemo = ref(false)

const dias = ref<DiaEvolucion[]>([])
const porUsuario = ref<UsuarioEvolucion[]>([])

const diasCortos = ['D', 'L', 'M', 'M', 'J', 'V', 'S']
const diasLargos = ['Domingo', 'Lunes', 'Martes', 'Miércoles', 'Jueves', 'Viernes', 'Sábado']

function generarDemo(numDias: number, usuario?: string): { dias: DiaEvolucion[]; usuarios: UsuarioEvolucion[] } {
  const hoy = new Date()
  const serie: DiaEvolucion[] = []
  const factorUsuario = usuario === 'BERENICE R.' ? 0.45 : usuario === 'YOARZIN S.' ? 0.35 : usuario === 'PEDRO PEREZ' ? 0.2 : 1

  for (let i = numDias - 1; i >= 0; i--) {
    const d = new Date(hoy)
    d.setDate(hoy.getDate() - i)
    const iso = d.toISOString().slice(0, 10)
    const esFinSemana = d.getDay() === 0 || d.getDay() === 6
    const base = esFinSemana ? 0 : ((i * 7 + 3) % 5) + 2
    const enviados = Math.round((esFinSemana ? 0 : base * 3) * factorUsuario)
    const guardados = Math.round((esFinSemana ? 0 : (i % 3) + 1) * factorUsuario)
    const editados = Math.round((esFinSemana ? 0 : i % 2) * factorUsuario)
    const eliminados = Math.round((esFinSemana ? 0 : i % 4 === 0 ? 2 : 0) * factorUsuario)
    const errores = Math.round((esFinSemana ? 0 : i % 5 === 0 ? 1 : 0) * factorUsuario)
    const advertencias = Math.round((esFinSemana ? 0 : i % 3 === 0 ? 1 : 0) * factorUsuario)
    const total = enviados + guardados + editados + eliminados
    serie.push({
      fecha: iso,
      total,
      guardados,
      editados,
      eliminados,
      enviados,
      errores,
      advertencias,
      buenos: enviados + guardados,
      monto_programado: total * 4850,
    })
  }
  return {
    dias: serie,
    usuarios: [
      { usuario_nombre: 'BERENICE R.', total: 24, enviados: 16, eliminados: 2, errores: 1 },
      { usuario_nombre: 'YOARZIN S.', total: 19, enviados: 15, eliminados: 0, errores: 1 },
      { usuario_nombre: 'PEDRO PEREZ', total: 12, enviados: 11, eliminados: 0, errores: 0 },
    ],
  }
}

const diasVisibles = computed<DiaEvolucion[]>(() => {
  if (modoDemo.value) return generarDemo(rango.value, usuarioSeleccionado.value).dias
  return dias.value
})

const usuariosVisibles = computed<UsuarioEvolucion[]>(() => {
  if (modoDemo.value) return generarDemo(rango.value).usuarios
  return porUsuario.value
})

const resumenPeriodo = computed(() => {
  return diasVisibles.value.reduce(
    (acc, d) => {
      acc.total += d.total
      acc.buenos += d.buenos
      acc.enviados += d.enviados
      acc.eliminados += d.eliminados
      acc.errores += d.errores + d.advertencias
      acc.monto += d.monto_programado
      return acc
    },
    { total: 0, buenos: 0, enviados: 0, eliminados: 0, errores: 0, monto: 0 }
  )
})

const diaActivo = computed<DiaEvolucion | null>(() => {
  if (diasVisibles.value.length === 0) return null
  const idx = Math.min(Math.max(0, diaSeleccionadoIdx.value), diasVisibles.value.length - 1)
  return diasVisibles.value[idx]
})

function infoSemanaIso(offset: number) {
  const hoy = new Date()
  const day = hoy.getDay()
  const diffToMon = day === 0 ? -6 : 1 - day
  const lunes = new Date(hoy.getFullYear(), hoy.getMonth(), hoy.getDate() + diffToMon + offset * 7)
  const domingo = new Date(lunes.getFullYear(), lunes.getMonth(), lunes.getDate() + 6)
  const jueves = new Date(lunes.getFullYear(), lunes.getMonth(), lunes.getDate() + 3)
  const inicioAnio = new Date(jueves.getFullYear(), 0, 1)
  const sem = Math.ceil(((jueves.getTime() - inicioAnio.getTime()) / 86400000 + 1) / 7)
  const fmtIso = (d: Date) =>
    `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
  const fmtCorta = (d: Date) =>
    `${String(d.getDate()).padStart(2, '0')}/${String(d.getMonth() + 1).padStart(2, '0')}`
  return {
    sem,
    anio: jueves.getFullYear(),
    lunesIso: fmtIso(lunes),
    domingoIso: fmtIso(domingo),
    iniCorta: fmtCorta(lunes),
    finCorta: fmtCorta(domingo),
  }
}

const etiquetaSemana = computed(() => {
  if (rango.value === 7) {
    const info = infoSemanaIso(offsetSemanas.value)
    const suf = offsetSemanas.value === 0 ? ' (En Curso)' : ''
    return `SEM: ${info.sem}-${info.anio}${suf} · ${info.iniCorta} – ${info.finCorta}`
  }
  if (diasVisibles.value.length === 0) return 'Sin fechas'
  const ini = diasVisibles.value[0].fecha.slice(5).split('-').reverse().join('/')
  const fin = diasVisibles.value[diasVisibles.value.length - 1].fecha.slice(5).split('-').reverse().join('/')
  return `${ini} – ${fin}`
})

function valorBuenos(d: DiaEvolucion): number {
  return d.buenos
}

function valorFallos(d: DiaEvolucion): number {
  return d.errores + d.advertencias
}

function valorMetrica(d: DiaEvolucion): number {
  if (metrica.value === 'buenos') return valorBuenos(d)
  if (metrica.value === 'fallos') return valorFallos(d)
  return Math.max(valorBuenos(d), valorFallos(d))
}

const colorGrafica = computed(() => {
  if (metrica.value === 'fallos') return { stroke: '#e11d48', fill: 'rgba(225, 29, 72, 0.12)' }
  return { stroke: '#10b981', fill: 'rgba(16, 185, 129, 0.14)' }
})

// Geometría SVG idéntica al diseño de Evolución semanal en PptoKontrol
const chartSvg = computed(() => {
  const W = 560
  const H = 195
  const PL = 36
  const PR = 18
  const PT = 22
  const PB = 28
  const innerW = W - PL - PR
  const innerH = H - PT - PB
  const lista = diasVisibles.value
  const n = Math.max(1, lista.length)

  const xAt = (idx: number) => {
    if (n === 1) return PL + innerW / 2
    return PL + (idx / (n - 1)) * innerW
  }

  const valores = lista.map((d) => valorMetrica(d))
  const maxV = Math.max(...valores, 1)
  const minV = 0
  const span = Math.max(1, maxV - minV)

  const yAt = (val: number) => PT + innerH - ((val - minV) / span) * innerH

  const grid = [maxV, Math.round(maxV / 2), 0].map((v) => ({
    v,
    y: yAt(v),
  }))

  const coords = lista.map((d, idx) => {
    const valB = valorBuenos(d)
    const valF = valorFallos(d)
    const val = metrica.value === 'fallos' ? valF : valB
    return {
      idx,
      dia: d,
      val,
      valB,
      valF,
      x: xAt(idx),
      y: yAt(val),
      yB: yAt(valB),
      yF: yAt(valF),
    }
  })

  const hasBuenos = coords.some((c) => c.valB > 0)
  const hasFallos = coords.some((c) => c.valF > 0)
  const hasData =
    metrica.value === 'total'
      ? hasBuenos || hasFallos
      : metrica.value === 'fallos'
        ? hasFallos
        : hasBuenos

  const baseY = yAt(0).toFixed(1)
  const lineB = hasBuenos ? coords.map((c) => `${c.x.toFixed(1)},${c.yB.toFixed(1)}`).join(' ') : ''
  const areaB =
    hasBuenos && coords.length > 0
      ? `${coords[0].x.toFixed(1)},${baseY} ${lineB} ${coords[coords.length - 1].x.toFixed(1)},${baseY}`
      : ''
  const lineF = hasFallos ? coords.map((c) => `${c.x.toFixed(1)},${c.yF.toFixed(1)}`).join(' ') : ''
  const areaF =
    hasFallos && coords.length > 0
      ? `${coords[0].x.toFixed(1)},${baseY} ${lineF} ${coords[coords.length - 1].x.toFixed(1)},${baseY}`
      : ''

  const line = metrica.value === 'fallos' ? lineF : lineB
  const area = metrica.value === 'fallos' ? areaF : areaB

  return { W, H, PL, PR, PT, PB, xAt, grid, coords, hasData, hasBuenos, hasFallos, line, area, lineF }
})

function letraDia(fechaIso: string) {
  const [y, m, d] = fechaIso.split('-').map(Number)
  const dt = new Date(y, m - 1, d)
  return diasCortos[dt.getDay()] || '?'
}

function esHoy(fechaIso: string) {
  return fechaIso === new Date().toISOString().slice(0, 10)
}

function etiquetaLargaDia(fechaIso: string) {
  const [y, m, d] = fechaIso.split('-').map(Number)
  const dt = new Date(y, m - 1, d)
  const nombre = diasLargos[dt.getDay()] || ''
  return `${nombre} ${String(d).padStart(2, '0')}/${String(m).padStart(2, '0')}${esHoy(fechaIso) ? ' · HOY' : ''}`
}

function formatMoney(val: number) {
  return (val || 0).toLocaleString('es-MX', {
    style: 'currency',
    currency: 'MXN',
    maximumFractionDigits: 0,
  })
}

function fechaFinCalculada(): string | undefined {
  if (rango.value !== 7) return undefined
  return infoSemanaIso(offsetSemanas.value).domingoIso
}

async function cargarEvolucion() {
  cargando.value = true
  errorConexion.value = null
  try {
    const res = await fetchAuditoriaEvolucion(
      rango.value,
      usuarioSeleccionado.value || undefined,
      fechaFinCalculada()
    )
    dias.value = res.dias
    porUsuario.value = res.por_usuario
    const hoy = new Date()
    const hoyIso = `${hoy.getFullYear()}-${String(hoy.getMonth() + 1).padStart(2, '0')}-${String(hoy.getDate()).padStart(2, '0')}`
    const idxHoy = res.dias.findIndex((d) => d.fecha === hoyIso)
    diaSeleccionadoIdx.value = idxHoy >= 0 ? idxHoy : Math.max(0, res.dias.length - 1)
  } catch (err) {
    errorConexion.value = err instanceof Error ? err.message : 'No se pudo conectar con /api/auditoria/evolucion'
  } finally {
    cargando.value = false
  }
}

function cambiarRango(nuevo: RangoDias) {
  rango.value = nuevo
  offsetSemanas.value = 0
  cargarEvolucion()
}

function moverSemana(delta: number) {
  if (offsetSemanas.value + delta > 0) return
  offsetSemanas.value += delta
  cargarEvolucion()
}

function toggleDemo() {
  modoDemo.value = !modoDemo.value
  diaSeleccionadoIdx.value = Math.max(0, diasVisibles.value.length - 1)
  if (!modoDemo.value) cargarEvolucion()
}

onMounted(() => cargarEvolucion())
</script>

<template>
  <div class="space-y-4 w-full max-w-full overflow-x-clip">
    <!-- KPIs del Periodo -->
    <section class="grid grid-cols-2 lg:grid-cols-4 gap-2.5">
      <div class="rounded-xl border border-slate-200 bg-white px-3 py-2.5">
        <div class="flex items-center justify-between gap-1">
          <span class="text-[10px] font-bold uppercase tracking-wider text-slate-600 truncate">Total Movimientos</span>
          <TrendingUp :size="13" class="text-cyan-600 shrink-0" />
        </div>
        <p class="mt-0.5 text-xl font-extrabold text-slate-900 font-mono leading-tight">{{ resumenPeriodo.total }}</p>
        <p class="text-[10px] text-slate-500 truncate">Últimos {{ rango }} días</p>
      </div>

      <div class="rounded-xl border border-slate-200 bg-white px-3 py-2.5">
        <div class="flex items-center justify-between gap-1">
          <span class="text-[10px] font-bold uppercase tracking-wider text-emerald-700 truncate">Buenos Registros</span>
          <CheckCircle2 :size="13" class="text-emerald-500 shrink-0" />
        </div>
        <p class="mt-0.5 text-xl font-extrabold text-slate-900 font-mono leading-tight">{{ resumenPeriodo.buenos }}</p>
        <p class="text-[10px] text-slate-500 truncate">{{ resumenPeriodo.enviados }} enviados a BI</p>
      </div>

      <div class="rounded-xl border border-slate-200 bg-white px-3 py-2.5">
        <div class="flex items-center justify-between gap-1">
          <span class="text-[10px] font-bold uppercase tracking-wider text-rose-700 truncate">Fallos / Caídas</span>
          <AlertOctagon :size="13" class="text-rose-500 shrink-0" />
        </div>
        <p class="mt-0.5 text-xl font-extrabold text-slate-900 font-mono leading-tight">{{ resumenPeriodo.errores }}</p>
        <p class="text-[10px] text-slate-500 truncate">{{ resumenPeriodo.eliminados }} eliminados</p>
      </div>

      <div class="rounded-xl border border-slate-200 bg-white px-3 py-2.5">
        <div class="flex items-center justify-between gap-1">
          <span class="text-[10px] font-bold uppercase tracking-wider text-indigo-700 truncate">Importe Capturado</span>
          <CalendarDays :size="13" class="text-indigo-500 shrink-0" />
        </div>
        <p class="mt-0.5 text-xl font-extrabold text-slate-900 font-mono leading-tight">{{ formatMoney(resumenPeriodo.monto) }}</p>
        <p class="text-[10px] text-slate-500 truncate">Programado en el periodo</p>
      </div>
    </section>

    <div
      v-if="errorConexion && !modoDemo"
      class="rounded-xl border border-amber-200 bg-amber-50/80 px-3.5 py-2.5 text-xs text-amber-800"
    >
      Aún no hay conexión en vivo con <code class="font-mono font-semibold">/api/auditoria/evolucion</code> ({{ errorConexion }}).
    </div>

    <!-- Layout estilo PptoKontrol -->
    <div class="grid grid-cols-1 lg:grid-cols-12 gap-4">
      <!-- Panel Izquierdo: Actividad por Usuaria -->
      <aside class="lg:col-span-4 rounded-2xl border border-slate-200 bg-white p-4 shadow-xs space-y-3">
        <div class="flex items-center justify-between">
          <div class="flex items-center gap-2">
            <Users :size="16" class="text-slate-500" />
            <h2 class="text-xs font-bold uppercase tracking-wider text-slate-600">Actividad por Usuario</h2>
          </div>
          <button
            v-if="usuarioSeleccionado"
            type="button"
            @click="usuarioSeleccionado = ''; cargarEvolucion()"
            class="text-[11px] font-semibold text-cyan-700 hover:underline cursor-pointer"
          >
            Ver todos
          </button>
        </div>

        <div class="space-y-1.5 max-h-[220px] lg:max-h-[420px] overflow-y-auto pr-1">
          <button
            type="button"
            @click="usuarioSeleccionado = ''; cargarEvolucion()"
            class="w-full px-3 py-2.5 rounded-xl border text-left transition flex items-center justify-between cursor-pointer"
            :class="usuarioSeleccionado === '' ? 'bg-slate-900 text-white border-slate-900' : 'bg-slate-50/70 text-slate-700 border-slate-200 hover:bg-slate-100'"
          >
            <span class="text-xs font-bold">TODOS LOS USUARIOS</span>
            <span class="font-mono text-xs font-bold">{{ resumenPeriodo.total }}</span>
          </button>

          <button
            v-for="u in usuariosVisibles"
            :key="u.usuario_nombre"
            type="button"
            @click="usuarioSeleccionado = u.usuario_nombre; cargarEvolucion()"
            class="w-full px-3 py-2.5 rounded-xl border text-left transition cursor-pointer"
            :class="usuarioSeleccionado === u.usuario_nombre ? 'bg-slate-900 text-white border-slate-900' : 'bg-white text-slate-700 border-slate-200 hover:border-slate-300'"
          >
            <div class="flex items-center justify-between">
              <span class="text-xs font-bold truncate">{{ u.usuario_nombre }}</span>
              <span class="font-mono text-xs font-extrabold">{{ u.total }}</span>
            </div>
            <div class="mt-1 flex items-center gap-2 text-[10px]" :class="usuarioSeleccionado === u.usuario_nombre ? 'text-slate-300' : 'text-slate-500'">
              <span class="text-emerald-600 font-semibold" :class="usuarioSeleccionado === u.usuario_nombre ? '!text-emerald-300' : ''">
                {{ u.enviados }} enviados
              </span>
              <span v-if="u.eliminados > 0" class="text-rose-600 font-semibold" :class="usuarioSeleccionado === u.usuario_nombre ? '!text-rose-300' : ''">
                · {{ u.eliminados }} elim.
              </span>
              <span v-if="u.errores > 0" class="text-amber-600 font-semibold" :class="usuarioSeleccionado === u.usuario_nombre ? '!text-amber-300' : ''">
                · {{ u.errores }} fallos
              </span>
            </div>
          </button>

          <p v-if="usuariosVisibles.length === 0" class="py-6 text-center text-xs text-slate-400">
            Sin actividad registrada en este rango.
          </p>
        </div>
      </aside>

      <!-- Panel Derecho: Evolución Semanal con SVG tipo PptoKontrol -->
      <section class="lg:col-span-8 rounded-2xl border border-slate-200 bg-white p-5 shadow-xs space-y-4">
        <div class="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 class="text-sm font-bold text-slate-900">
              {{ rango === 7 ? 'Gráfica semanal' : 'Gráfica diaria' }}
            </h2>
            <p class="text-[11px] text-slate-500">
              {{ usuarioSeleccionado || 'Todos los usuarios' }} · {{ etiquetaSemana }}
            </p>
          </div>

          <div class="flex flex-wrap items-center gap-2">
            <!-- Selector de métrica de línea -->
            <div class="inline-flex items-center p-0.5 rounded-xl bg-slate-100 border border-slate-200 text-[11px] font-semibold">
              <button
                type="button"
                @click="metrica = 'total'"
                class="px-2.5 py-1 rounded-lg transition cursor-pointer"
                :class="metrica === 'total' ? 'bg-white text-cyan-700 shadow-xs' : 'text-slate-600'"
              >Total</button>
              <button
                type="button"
                @click="metrica = 'buenos'"
                class="px-2.5 py-1 rounded-lg transition cursor-pointer"
                :class="metrica === 'buenos' ? 'bg-white text-emerald-700 shadow-xs' : 'text-slate-600'"
              >Buenos</button>
              <button
                type="button"
                @click="metrica = 'fallos'"
                class="px-2.5 py-1 rounded-lg transition cursor-pointer"
                :class="metrica === 'fallos' ? 'bg-white text-rose-700 shadow-xs' : 'text-slate-600'"
              >Fallos</button>
            </div>

            <!-- Selector Semana / 30 d / 90 d -->
            <div class="inline-flex items-center p-0.5 rounded-xl bg-slate-100 border border-slate-200">
              <button
                v-for="op in ([7, 30, 90] as RangoDias[])"
                :key="op"
                type="button"
                @click="cambiarRango(op)"
                class="px-2.5 py-1 rounded-lg text-[11px] font-bold transition cursor-pointer"
                :class="rango === op ? 'bg-slate-900 text-white' : 'text-slate-600 hover:text-slate-900'"
              >
                {{ op === 7 ? 'Semana' : `${op} d` }}
              </button>
            </div>

            <button
              type="button"
              @click="cargarEvolucion()"
              :disabled="cargando"
              class="p-2 rounded-xl border border-slate-200 bg-white hover:bg-slate-50 text-slate-600 cursor-pointer disabled:opacity-50"
              title="Actualizar"
            >
              <RefreshCw :size="14" :class="cargando ? 'animate-spin' : ''" />
            </button>
          </div>
        </div>

        <!-- Navegador de Semana -->
        <div
          v-if="rango === 7"
          class="flex items-center justify-between px-3 py-2 rounded-xl border border-slate-200 bg-slate-50/60 text-xs font-semibold text-slate-700"
        >
          <button type="button" @click="moverSemana(-1)" class="p-1 hover:bg-white rounded-lg cursor-pointer">
            <ChevronLeft :size="16" />
          </button>
          <span>{{ etiquetaSemana }}</span>
          <button
            type="button"
            @click="moverSemana(1)"
            :disabled="offsetSemanas === 0"
            class="p-1 hover:bg-white rounded-lg cursor-pointer disabled:opacity-30"
          >
            <ChevronRight :size="16" />
          </button>
        </div>

        <!-- Gráfica SVG estilo PptoKontrol -->
        <div class="rounded-xl bg-slate-50/70 border border-slate-100 p-2 space-y-1">
          <div v-if="metrica === 'total'" class="flex items-center justify-end gap-3 px-2 text-[10.5px] font-semibold">
            <span class="inline-flex items-center gap-1 text-emerald-700">
              <span class="h-2 w-2 rounded-full bg-emerald-500"></span>
              Buenos
            </span>
            <span class="inline-flex items-center gap-1 text-rose-700">
              <span class="h-2 w-2 rounded-full bg-rose-500"></span>
              Fallos
            </span>
          </div>
          <svg :viewBox="`0 0 ${chartSvg.W} ${chartSvg.H}`" class="w-full h-44 sm:h-48" preserveAspectRatio="xMidYMid meet">
            <!-- Franja del día seleccionado -->
            <rect
              v-if="rango === 7 && chartSvg.coords[diaSeleccionadoIdx]"
              :x="chartSvg.xAt(diaSeleccionadoIdx) - 22"
              :y="chartSvg.PT - 6"
              width="44"
              :height="chartSvg.H - chartSvg.PT - chartSvg.PB + 6"
              rx="8"
              fill="#0f172a"
              fill-opacity="0.04"
            />

            <!-- Líneas horizontales -->
            <g v-for="g in chartSvg.grid" :key="g.v">
              <line :x1="chartSvg.PL" :x2="chartSvg.W - chartSvg.PR" :y1="g.y" :y2="g.y" stroke="#e2e8f0" stroke-dasharray="3 3" stroke-width="1" />
              <text :x="chartSvg.PL - 6" :y="g.y + 3" text-anchor="end" font-size="9" fill="#94a3b8">{{ g.v }}</text>
            </g>

            <text
              v-if="!chartSvg.hasData"
              :x="(chartSvg.PL + chartSvg.W - chartSvg.PR) / 2"
              :y="chartSvg.H / 2"
              text-anchor="middle"
              font-size="11"
              fill="#94a3b8"
            >{{ metrica === 'fallos' ? 'Sin fallos en este periodo' : 'Sin registros en este periodo' }}</text>

            <!-- Área y línea principal (Buenos en Total/Buenos, Fallos en Fallos) -->
            <polygon v-if="chartSvg.area" :points="chartSvg.area" :fill="colorGrafica.fill" />
            <polyline
              v-if="chartSvg.line"
              :points="chartSvg.line"
              fill="none"
              :stroke="colorGrafica.stroke"
              stroke-width="2.2"
              stroke-linejoin="round"
              stroke-linecap="round"
            />

            <!-- Segunda línea en Total: Fallos (rojo) -->
            <polyline
              v-if="metrica === 'total' && chartSvg.lineF"
              :points="chartSvg.lineF"
              fill="none"
              stroke="#e11d48"
              stroke-width="2.2"
              stroke-dasharray="4 3"
              stroke-linejoin="round"
              stroke-linecap="round"
            />

            <!-- Puntos interactivos -->
            <g
              v-for="c in chartSvg.coords"
              :key="c.dia.fecha"
              class="cursor-pointer"
              @click="diaSeleccionadoIdx = c.idx"
            >
              <circle
                v-if="rango === 7 || c.val > 0 || diaSeleccionadoIdx === c.idx"
                :cx="c.x"
                :cy="c.y"
                :r="diaSeleccionadoIdx === c.idx ? 5.5 : (rango === 7 ? 4.2 : 2.8)"
                :fill="diaSeleccionadoIdx === c.idx ? colorGrafica.stroke : '#fff'"
                :stroke="colorGrafica.stroke"
                stroke-width="2"
              >
                <title>{{ c.dia.fecha }} · {{ metrica === 'fallos' ? `Fallos: ${c.valF}` : `Buenos: ${c.valB} / Fallos: ${c.valF}` }}</title>
              </circle>
              <circle
                v-if="metrica === 'total' && (c.valF > 0 || (rango === 7 && chartSvg.hasFallos))"
                :cx="c.x"
                :cy="c.yF"
                :r="diaSeleccionadoIdx === c.idx ? 4.5 : 3.4"
                :fill="diaSeleccionadoIdx === c.idx ? '#e11d48' : '#fff'"
                stroke="#e11d48"
                stroke-width="2"
              />
              <text
                v-if="(rango === 7 && c.val > 0) || (diaSeleccionadoIdx === c.idx && chartSvg.hasData)"
                :x="c.x"
                :y="c.y - 9"
                text-anchor="middle"
                font-size="9.5"
                font-weight="700"
                fill="#1e293b"
              >{{ c.val }}</text>
            </g>

            <!-- Etiquetas L M M J V S D en modo Semana -->
            <g
              v-if="rango === 7"
              v-for="c in chartSvg.coords"
              :key="`lbl-${c.dia.fecha}`"
              class="cursor-pointer"
              @click="diaSeleccionadoIdx = c.idx"
            >
              <circle
                v-if="esHoy(c.dia.fecha) || diaSeleccionadoIdx === c.idx"
                :cx="c.x"
                :cy="chartSvg.H - 11"
                r="9"
                :fill="diaSeleccionadoIdx === c.idx ? '#0f172a' : 'none'"
                :stroke="esHoy(c.dia.fecha) ? '#0f172a' : '#cbd5e1'"
                stroke-width="1.4"
              />
              <text
                :x="c.x"
                :y="chartSvg.H - 7.5"
                text-anchor="middle"
                font-size="10"
                font-weight="700"
                :fill="diaSeleccionadoIdx === c.idx ? '#ffffff' : esHoy(c.dia.fecha) ? '#0f172a' : '#64748b'"
              >{{ letraDia(c.dia.fecha) }}</text>
            </g>

            <!-- Etiquetas de inicio y fin en modo 30d / 90d -->
            <g v-else-if="chartSvg.coords.length > 1">
              <text :x="chartSvg.PL" :y="chartSvg.H - 7.5" text-anchor="start" font-size="9.5" fill="#64748b">
                {{ chartSvg.coords[0].dia.fecha.slice(5).split('-').reverse().join('/') }}
              </text>
              <text :x="chartSvg.W - chartSvg.PR" :y="chartSvg.H - 7.5" text-anchor="end" font-size="9.5" fill="#64748b">
                {{ chartSvg.coords[chartSvg.coords.length - 1].dia.fecha.slice(5).split('-').reverse().join('/') }}
              </text>
            </g>
          </svg>
        </div>

        <!-- Tabla Matriz Semanal (Datos | L M M J V S D) -->
        <div v-if="rango === 7 && diasVisibles.length > 0" class="overflow-x-auto rounded-xl border border-slate-200">
          <table class="w-full text-center border-collapse text-xs">
            <thead>
              <tr class="border-b border-slate-200 bg-slate-50/80 text-[11px] text-slate-500">
                <th class="px-3 py-2 text-left font-bold">Datos</th>
                <th
                  v-for="(d, idx) in diasVisibles"
                  :key="d.fecha"
                  @click="diaSeleccionadoIdx = idx"
                  class="px-2 py-2 font-bold cursor-pointer"
                  :class="diaSeleccionadoIdx === idx ? 'bg-slate-900 text-white' : ''"
                >
                  {{ letraDia(d.fecha) }}
                </th>
              </tr>
            </thead>
            <tbody class="divide-y divide-slate-100 font-mono text-[11px]">
              <tr>
                <td class="px-3 py-2 text-left font-sans font-semibold text-slate-600">Registros</td>
                <td v-for="(d, idx) in diasVisibles" :key="d.fecha" class="px-2 py-2 font-bold text-slate-800" :class="diaSeleccionadoIdx === idx ? 'bg-slate-100/70' : ''">
                  {{ d.total || '—' }}
                </td>
              </tr>
              <tr>
                <td class="px-3 py-2 text-left font-sans font-semibold text-emerald-700">Enviados</td>
                <td v-for="(d, idx) in diasVisibles" :key="d.fecha" class="px-2 py-2 text-emerald-700 font-semibold" :class="diaSeleccionadoIdx === idx ? 'bg-slate-100/70' : ''">
                  {{ d.enviados || '—' }}
                </td>
              </tr>
              <tr>
                <td class="px-3 py-2 text-left font-sans font-semibold text-amber-700">Guardados</td>
                <td v-for="(d, idx) in diasVisibles" :key="d.fecha" class="px-2 py-2 text-amber-700 font-semibold" :class="diaSeleccionadoIdx === idx ? 'bg-slate-100/70' : ''">
                  {{ d.guardados || '—' }}
                </td>
              </tr>
              <tr>
                <td class="px-3 py-2 text-left font-sans font-semibold text-purple-700">Editados</td>
                <td v-for="(d, idx) in diasVisibles" :key="d.fecha" class="px-2 py-2 text-purple-700 font-semibold" :class="diaSeleccionadoIdx === idx ? 'bg-slate-100/70' : ''">
                  {{ d.editados || '—' }}
                </td>
              </tr>
              <tr>
                <td class="px-3 py-2 text-left font-sans font-semibold text-rose-700">Eliminados / Fallos</td>
                <td v-for="(d, idx) in diasVisibles" :key="d.fecha" class="px-2 py-2 text-rose-700 font-semibold" :class="diaSeleccionadoIdx === idx ? 'bg-slate-100/70' : ''">
                  {{ (d.eliminados + d.errores) || '—' }}
                </td>
              </tr>
            </tbody>
          </table>
        </div>

        <!-- Pie del día seleccionado -->
        <div
          v-if="diaActivo"
          class="flex flex-wrap items-center justify-between gap-2 px-3.5 py-2.5 rounded-xl border border-slate-200 bg-slate-50/70 text-xs"
        >
          <span class="font-bold text-slate-900">{{ etiquetaLargaDia(diaActivo.fecha) }}</span>
          <span v-if="diaActivo.total === 0" class="text-slate-400">Sin registro este día</span>
          <span v-else class="text-slate-600 font-mono text-[11px]">
            {{ diaActivo.total }} mov. · {{ diaActivo.enviados }} env. · {{ diaActivo.guardados }} guard. · {{ diaActivo.eliminados + diaActivo.errores }} fallos/elim. · {{ formatMoney(diaActivo.monto_programado) }}
          </span>
        </div>
      </section>
    </div>
  </div>
</template>
