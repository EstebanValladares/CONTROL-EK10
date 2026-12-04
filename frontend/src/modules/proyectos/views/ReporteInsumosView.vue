<script setup lang="ts">
import { computed, reactive, ref } from 'vue'
import {
  AlertTriangle,
  ChevronDown,
  ChevronUp,
  Eraser,
  FileSpreadsheet,
  Loader2,
  Printer,
  Search,
  X,
} from 'lucide-vue-next'
import {
  fetchMovimientosInsumo,
  fetchReporteInsumos,
  type InsumoReporte,
  type MovimientosInsumoResponse,
  type NodoInfo,
  type PartidaReporte,
  type ReporteInsumosResponse,
} from '../api'

const SOLO_EXISTENCIA = 'SOLO EXISTENCIA EN ALMACEN'
const TOTAL_MINIMO = 0.0001

const filtros = reactive({
  obra: '',
  insumo: '',
  nombre: '',
})

const loading = ref(false)
const errorMsg = ref('')
const reporte = ref<ReporteInsumosResponse | null>(null)
const filtroAplicado = ref('')
const expandedAlmacen = ref<Record<string, boolean>>({})

// Modal de movimientos (Requisitado / Comprado / Almacén)
const movModal = reactive({
  open: false,
  loading: false,
  error: '',
  titulo: '',
  descripcion: '',
  tipo: '',
  data: null as MovimientosInsumoResponse | null,
})

function fmtNum(val: number | undefined | null): string {
  if (val === undefined || val === null || Number.isNaN(Number(val))) return '—'
  const n = Number(val)
  if (Math.abs(n) < TOTAL_MINIMO) return '0'
  return n.toLocaleString('es-MX', { minimumFractionDigits: 0, maximumFractionDigits: 4 })
}

function fmtFecha(fecha: string | undefined | null): string {
  if (!fecha) return '—'
  const p = String(fecha).split('-')
  return p.length === 3 ? `${p[2]}/${p[1]}/${p[0]}` : String(fecha)
}

function calcBase(i: InsumoReporte): number {
  const base =
    i.presupuesto_real !== undefined
      ? Number(i.presupuesto_real) - Number(i.aditiva || 0) + Number(i.deductiva || 0)
      : Number(i.total ?? i.ppto ?? 0)
  return base < TOTAL_MINIMO ? 0 : base
}

function calcReal(i: InsumoReporte): number | undefined {
  if (i.presupuesto_real === undefined || i.presupuesto_real === null) return undefined
  return Number(i.presupuesto_real) < TOTAL_MINIMO ? 0 : Number(i.presupuesto_real)
}

function calcPorComprar(i: InsumoReporte): number | undefined {
  if (i.por_comprar !== undefined) return i.por_comprar
  if (i.requisitado !== undefined) return Number(i.requisitado) - Number(i.comprado || 0)
  return undefined
}

const partidasVisibles = computed<PartidaReporte[]>(() => {
  if (!reporte.value) return []
  return reporte.value.partidas.filter((p) => p.nombre !== SOLO_EXISTENCIA)
})

const frentesAgrupados = computed(() => {
  const grupos: Array<{ key: string; frente: NodoInfo | null | undefined; partidas: PartidaReporte[] }> = []
  const mapa = new Map<string, { key: string; frente: NodoInfo | null | undefined; partidas: PartidaReporte[] }>()

  for (const p of partidasVisibles.value) {
    const id = p.frente ? String(p.frente.id ?? p.frente.codigo ?? p.frente.nombre) : '0'
    let g = mapa.get(id)
    if (!g) {
      g = { key: id, frente: p.frente, partidas: [] }
      mapa.set(id, g)
      grupos.push(g)
    }
    g.partidas.push(p)
  }

  // Sin frente al final
  const idxZero = grupos.findIndex((g) => g.key === '0')
  if (idxZero >= 0) {
    const [z] = grupos.splice(idxZero, 1)
    grupos.push(z)
  }
  return grupos
})

const tituloObra = computed(() => {
  if (!reporte.value) return ''
  const { clave, nombre } = reporte.value.obra
  return nombre.startsWith(clave) ? nombre : `${clave} - ${nombre}`
})

async function buscar() {
  errorMsg.value = ''
  const obraClean = filtros.obra.trim().toUpperCase()
  const insumoClean = filtros.insumo.trim()
  const nombreClean = filtros.nombre.trim()

  if (!obraClean) {
    errorMsg.value = 'Ingresa la clave de la OBRA (por ejemplo EY0).'
    return
  }
  if (!insumoClean && !nombreClean) {
    errorMsg.value = 'Ingresa al menos la Clave del Insumo o parte del Nombre del Insumo.'
    return
  }

  filtros.obra = obraClean
  loading.value = true
  try {
    const data = await fetchReporteInsumos({
      obra: obraClean,
      insumo: insumoClean,
      nombre: nombreClean,
    })
    reporte.value = data
    const partes: string[] = []
    if (insumoClean) partes.push(`clave ${insumoClean}`)
    if (nombreClean) partes.push(`nombre contiene "${nombreClean}"`)
    filtroAplicado.value = partes.join(' y ')
  } catch (err) {
    reporte.value = null
    errorMsg.value = err instanceof Error ? err.message : 'Error consultando el reporte.'
  } finally {
    loading.value = false
  }
}

function borrarFiltros() {
  filtros.obra = ''
  filtros.insumo = ''
  filtros.nombre = ''
  reporte.value = null
  errorMsg.value = ''
  filtroAplicado.value = ''
}

function imprimir() {
  window.print()
}

function toggleAlmacen(key: string) {
  expandedAlmacen.value[key] = !expandedAlmacen.value[key]
}

async function abrirMovimientos(
  insumo: InsumoReporte,
  partida: PartidaReporte | null,
  campo: 'requisitado' | 'comprado' | 'entradas_oc' | 'salidas_consumo' | 'existencia_cc',
) {
  if (!reporte.value) return
  const obra = reporte.value.obra.clave
  const titulos: Record<typeof campo, string> = {
    requisitado: 'Detalle de Requisiciones y Órdenes de Compra',
    comprado: 'Detalle de Compras y Requisiciones',
    entradas_oc: 'Entradas al Almacén por Orden de Compra',
    salidas_consumo: 'Salidas del Almacén por Consumo',
    existencia_cc: 'Existencia en Centro de Costo',
  }
  const donde =
    campo === 'existencia_cc'
      ? `Centro de costo de la obra ${obra}`
      : partida
        ? `Partida ${partida.codigo || ''} ${partida.nombre}`.trim()
        : `Toda la obra ${obra}`

  movModal.open = true
  movModal.loading = true
  movModal.error = ''
  movModal.data = null
  movModal.tipo = campo === 'requisitado' || campo === 'comprado' ? '' : campo
  movModal.titulo = titulos[campo]
  movModal.descripcion = `${donde} · Insumo ${insumo.clave} ${insumo.nombre}`

  try {
    const supCodes = (insumo.superiores || []).map((s) => s.codigo).filter(Boolean).join(',')
    const res = await fetchMovimientosInsumo({
      obra,
      insumo: insumo.clave,
      partida: partida?.codigo || '',
      sin_partida: partida && !partida.codigo ? '1' : '',
      superiores: supCodes,
      tipo: movModal.tipo,
    })
    movModal.data = res
  } catch (err) {
    movModal.error = err instanceof Error ? err.message : 'No se pudo cargar el detalle.'
  } finally {
    movModal.loading = false
  }
}
</script>

<template>
  <section class="space-y-4">
    <!-- Tarjeta de Filtros -->
    <div class="rounded-2xl border border-slate-200 bg-white shadow-sm p-4 sm:p-5 space-y-4 print:hidden">
      <div class="flex flex-wrap items-center justify-between gap-3 border-b border-slate-100 pb-3">
        <div class="flex items-center gap-3">
          <div class="w-9 h-9 rounded-xl bg-gradient-to-br from-violet-600 to-indigo-600 text-white flex items-center justify-center shadow-xs shrink-0">
            <FileSpreadsheet :size="18" />
          </div>
          <div>
            <h1 class="text-base font-extrabold tracking-tight text-slate-900">
              REPORTE DE INSUMOS
            </h1>
            <p class="text-xs text-slate-500">
              Control presupuestal, requisiciones, órdenes de compra y almacén por obra
            </p>
          </div>
        </div>
      </div>

      <form class="space-y-3" @submit.prevent="buscar">
        <div class="grid grid-cols-1 md:grid-cols-3 gap-3">
          <div>
            <label class="block text-[11px] font-bold uppercase tracking-wider text-slate-500 mb-1">
              Obra <span class="text-rose-500">*</span>
            </label>
            <input
              v-model="filtros.obra"
              type="text"
              placeholder="Ej. EY0"
              class="w-full rounded-xl border border-slate-200 bg-slate-50/50 px-3.5 py-2 text-sm uppercase text-slate-800 placeholder-slate-400 focus:border-indigo-500 focus:bg-white focus:outline-none"
            />
          </div>

          <div>
            <label class="block text-[11px] font-bold uppercase tracking-wider text-slate-500 mb-1">
              Clave del Insumo
            </label>
            <input
              v-model="filtros.insumo"
              type="text"
              placeholder="Ej. 1040001"
              class="w-full rounded-xl border border-slate-200 bg-slate-50/50 px-3.5 py-2 text-sm text-slate-800 placeholder-slate-400 focus:border-indigo-500 focus:bg-white focus:outline-none"
            />
          </div>

          <div>
            <label class="block text-[11px] font-bold uppercase tracking-wider text-slate-500 mb-1">
              Nombre del Insumo
            </label>
            <input
              v-model="filtros.nombre"
              type="text"
              placeholder="Ej. herramienta"
              class="w-full rounded-xl border border-slate-200 bg-slate-50/50 px-3.5 py-2 text-sm text-slate-800 placeholder-slate-400 focus:border-indigo-500 focus:bg-white focus:outline-none"
            />
          </div>
        </div>

        <div class="flex flex-wrap items-center justify-center gap-2 pt-1">
          <button
            type="submit"
            :disabled="loading"
            class="inline-flex items-center gap-1.5 rounded-xl bg-blue-600 hover:bg-blue-500 disabled:opacity-60 px-4 py-2 text-xs font-bold text-white shadow-xs transition-colors cursor-pointer"
          >
            <Loader2 v-if="loading" :size="14" class="animate-spin" />
            <Search v-else :size="14" />
            {{ loading ? 'Buscando...' : 'Buscar' }}
          </button>

          <button
            type="button"
            class="inline-flex items-center gap-1.5 rounded-xl border border-slate-200 bg-white hover:bg-slate-50 px-4 py-2 text-xs font-semibold text-slate-700 transition-colors cursor-pointer"
            @click="borrarFiltros"
          >
            <Eraser :size="14" />
            Borrar Filtros
          </button>

          <button
            v-if="reporte"
            type="button"
            class="inline-flex items-center gap-1.5 rounded-xl bg-sky-500 hover:bg-sky-400 px-4 py-2 text-xs font-bold text-white shadow-xs transition-colors cursor-pointer"
            @click="imprimir"
          >
            <Printer :size="14" />
            Imprimir
          </button>
        </div>
      </form>

      <div
        v-if="errorMsg"
        class="rounded-xl border border-rose-200 bg-rose-50 px-3.5 py-2.5 text-xs font-medium text-rose-700"
      >
        {{ errorMsg }}
      </div>
    </div>

    <!-- Estado inicial vacío -->
    <div
      v-if="!reporte && !loading && !errorMsg"
      class="rounded-2xl border border-slate-200 bg-white shadow-xs py-12 px-4 text-center flex flex-col items-center justify-center gap-2"
    >
      <svg width="76" height="64" viewBox="0 0 76 64" aria-hidden="true" class="mb-1">
        <rect x="10" y="4" width="40" height="52" rx="6" fill="#bfdcf4" />
        <rect x="18" y="14" width="24" height="4" rx="2" fill="#fff" />
        <rect x="24" y="25" width="18" height="4" rx="2" fill="#fff" />
        <rect x="24" y="36" width="18" height="4" rx="2" fill="#fff" />
        <circle cx="52" cy="44" r="14" fill="#43a047" stroke="#fff" stroke-width="3" />
        <circle cx="50" cy="42" r="5" fill="none" stroke="#fff" stroke-width="2.5" />
        <path d="M54 46l5 5" stroke="#fff" stroke-width="2.5" stroke-linecap="round" />
      </svg>
      <p class="text-sm font-bold text-slate-800">
        Captura la obra y la clave o el nombre del insumo...
      </p>
      <p class="text-xs text-slate-500">
        Después presiona BUSCAR para generar el reporte.
      </p>
    </div>

    <!-- Resultados del Reporte -->
    <div v-if="reporte" class="space-y-4">
      <!-- Aviso de suministro si existe -->
      <div
        v-if="reporte.leyenda"
        class="rounded-xl border border-amber-200 bg-amber-50 px-4 py-2.5 text-xs font-bold text-amber-800 flex items-center gap-2"
      >
        <AlertTriangle :size="15" class="shrink-0" />
        <span>{{ reporte.leyenda }}</span>
      </div>

      <!-- Meta -->
      <p class="text-xs font-medium text-slate-500 px-1">
        {{ partidasVisibles.length }} partidas en {{ frentesAgrupados.length }} frentes
        <template v-if="filtroAplicado"> · Filtro: {{ filtroAplicado }}</template>
      </p>

      <!-- Barra OBRA -->
      <div class="rounded-xl bg-gradient-to-r from-[#0069aa] to-blue-600 text-white px-4 py-2.5 shadow-xs flex items-center gap-2">
        <span class="text-[10px] font-extrabold uppercase tracking-wider px-1.5 py-0.5 rounded bg-white/15">
          OBRA
        </span>
        <span class="text-xs sm:text-sm font-bold truncate">{{ tituloObra }}</span>
      </div>

      <!-- Árbol de Frentes y Partidas -->
      <div class="space-y-4 pl-2 sm:pl-4 border-l-2 border-sky-200">
        <div v-for="grupo in frentesAgrupados" :key="grupo.key" class="space-y-3 relative">
          <!-- Pill FRENTE -->
          <div class="inline-flex items-center gap-2 rounded-lg bg-sky-50 border border-sky-200/80 px-3 py-1.5 text-sky-900">
            <span class="text-[10px] font-extrabold uppercase tracking-wider text-sky-600">FRENTE</span>
            <span v-if="grupo.frente?.codigo" class="font-mono text-xs font-bold text-sky-700">{{ grupo.frente.codigo }}</span>
            <span class="text-xs font-bold">{{ grupo.frente?.nombre || '(Sin frente)' }}</span>
          </div>

          <!-- Lista de Partidas -->
          <div class="space-y-3 pl-2 sm:pl-5 border-l-2 border-sky-100">
            <div v-for="partida in grupo.partidas" :key="partida.id" class="space-y-2">
              <div class="flex flex-wrap items-center gap-2">
                <div class="inline-flex items-center gap-2 rounded-lg bg-slate-50 border border-slate-200 px-3 py-1 text-slate-800">
                  <span class="text-[10px] font-extrabold uppercase tracking-wider text-slate-400">PARTIDA</span>
                  <span v-if="partida.codigo" class="font-mono text-xs font-bold text-slate-700">{{ partida.codigo }}</span>
                  <span class="text-xs font-semibold">{{ partida.nombre }}</span>
                </div>
                <span
                  v-if="partida.leyenda"
                  class="text-[11px] font-bold px-2.5 py-0.5 rounded-full bg-rose-50 text-rose-700 border border-rose-200"
                >
                  {{ partida.leyenda }}
                </span>
              </div>

              <!-- TABLA DESKTOP (md+) -->
              <div class="hidden md:block rounded-xl border border-slate-200 bg-white shadow-xs overflow-x-auto">
                <table class="w-full min-w-[1180px] border-collapse text-[12px]">
                  <thead>
                    <tr class="bg-slate-100/90 text-[10px] font-bold uppercase text-slate-600 border-b border-slate-200">
                      <th class="px-2.5 py-2 text-left w-[72px]">Clave</th>
                      <th class="px-2.5 py-2 text-left">Insumo</th>
                      <th class="px-2 py-2 text-right w-[88px]">Presupuesto Base</th>
                      <th class="px-2 py-2 text-right w-[74px]">Aditiva</th>
                      <th class="px-2 py-2 text-right w-[78px]">Deductiva</th>
                      <th class="px-2 py-2 text-right w-[88px]">Presupuesto Real</th>
                      <th class="px-2 py-2 text-right w-[88px]">Requisitado</th>
                      <th class="px-2 py-2 text-right w-[86px]">Comprado</th>
                      <th class="px-2 py-2 text-right w-[84px]">Por Requisitar</th>
                      <th class="px-2 py-2 text-right w-[90px]">Requisitado - Comprado</th>
                      <th class="px-2 py-2 text-right w-[82px] bg-[#ebe8fb] text-[#3c3489]">Entradas OC</th>
                      <th class="px-2 py-2 text-right w-[80px] bg-[#ebe8fb] text-[#3c3489]">Por Recibir</th>
                      <th class="px-2 py-2 text-right w-[82px] bg-[#ebe8fb] text-[#3c3489]">Salidas Consumo</th>
                    </tr>
                  </thead>
                  <tbody class="divide-y divide-slate-100">
                    <tr v-for="ins in partida.insumos" :key="ins.clave" class="hover:bg-slate-50/70">
                      <td class="px-2.5 py-2 font-mono text-slate-700">{{ ins.clave }}</td>
                      <td class="px-2.5 py-2 text-slate-800">{{ ins.nombre }}</td>
                      <td class="px-2 py-2 text-right tabular-nums">{{ fmtNum(calcBase(ins)) }}</td>
                      <td class="px-2 py-2 text-right tabular-nums">{{ fmtNum(ins.aditiva) }}</td>
                      <td class="px-2 py-2 text-right tabular-nums">{{ fmtNum(ins.deductiva) }}</td>
                      <td class="px-2 py-2 text-right tabular-nums font-semibold">{{ fmtNum(calcReal(ins)) }}</td>
                      <td class="px-2 py-2 text-right tabular-nums">
                        <button
                          v-if="Number(ins.requisitado || 0) !== 0"
                          type="button"
                          title="Ver requisiciones y órdenes de compra"
                          class="text-blue-600 hover:text-blue-800 underline font-semibold cursor-pointer"
                          @click="abrirMovimientos(ins, partida, 'requisitado')"
                        >
                          {{ fmtNum(ins.requisitado) }}
                        </button>
                        <span v-else>{{ fmtNum(ins.requisitado) }}</span>
                      </td>
                      <td class="px-2 py-2 text-right tabular-nums">
                        <button
                          v-if="Number(ins.comprado || 0) !== 0"
                          type="button"
                          title="Ver requisiciones y órdenes de compra"
                          class="text-blue-600 hover:text-blue-800 underline font-semibold cursor-pointer"
                          @click="abrirMovimientos(ins, partida, 'comprado')"
                        >
                          {{ fmtNum(ins.comprado) }}
                        </button>
                        <span v-else>{{ fmtNum(ins.comprado) }}</span>
                      </td>
                      <td
                        class="px-2 py-2 text-right tabular-nums"
                        :class="Number(ins.por_requisitar || 0) < 0 ? 'text-rose-600 font-semibold' : ''"
                      >
                        {{ fmtNum(ins.por_requisitar) }}
                      </td>
                      <td
                        class="px-2 py-2 text-right tabular-nums"
                        :class="Number(calcPorComprar(ins) || 0) < 0 ? 'text-rose-600 font-semibold' : ''"
                      >
                        {{ fmtNum(calcPorComprar(ins)) }}
                      </td>
                      <td class="px-2 py-2 text-right tabular-nums">{{ fmtNum(ins.entradas_oc) }}</td>
                      <td
                        class="px-2 py-2 text-right tabular-nums"
                        :class="Number(ins.por_recibir || 0) < 0 ? 'text-rose-600 font-semibold' : ''"
                      >
                        {{ fmtNum(ins.por_recibir) }}
                      </td>
                      <td class="px-2 py-2 text-right tabular-nums">{{ fmtNum(ins.salidas_consumo) }}</td>
                    </tr>
                  </tbody>
                </table>
              </div>

              <!-- TARJETAS MÓVIL (< md) -->
              <div class="md:hidden space-y-2.5">
                <div
                  v-for="ins in partida.insumos"
                  :key="ins.clave"
                  class="rounded-xl border border-slate-200 bg-white shadow-xs p-3 space-y-2.5"
                >
                  <div class="flex items-start justify-between gap-2">
                    <div class="min-w-0">
                      <span class="inline-block font-mono text-[11px] font-bold px-2 py-0.5 rounded bg-slate-100 text-slate-700">
                        {{ ins.clave }}
                      </span>
                      <p class="text-xs font-bold text-slate-900 mt-1 leading-snug">{{ ins.nombre }}</p>
                    </div>
                  </div>

                  <div class="grid grid-cols-2 gap-2 text-xs">
                    <div class="rounded-lg bg-slate-50 p-2 border border-slate-100">
                      <span class="block text-[10px] font-bold text-slate-400 uppercase">Ppto Base</span>
                      <span class="font-semibold text-slate-800 tabular-nums">{{ fmtNum(calcBase(ins)) }}</span>
                    </div>
                    <div class="rounded-lg bg-slate-50 p-2 border border-slate-100">
                      <span class="block text-[10px] font-bold text-slate-400 uppercase">Ppto Real</span>
                      <span class="font-bold text-slate-900 tabular-nums">{{ fmtNum(calcReal(ins)) }}</span>
                    </div>
                    <div class="rounded-lg bg-blue-50/50 p-2 border border-blue-100">
                      <span class="block text-[10px] font-bold text-blue-500 uppercase">Requisitado</span>
                      <button
                        v-if="Number(ins.requisitado || 0) !== 0"
                        type="button"
                        class="text-blue-600 underline font-bold tabular-nums cursor-pointer"
                        @click="abrirMovimientos(ins, partida, 'requisitado')"
                      >
                        {{ fmtNum(ins.requisitado) }}
                      </button>
                      <span v-else class="text-slate-700 tabular-nums">0</span>
                    </div>
                    <div class="rounded-lg bg-blue-50/50 p-2 border border-blue-100">
                      <span class="block text-[10px] font-bold text-blue-500 uppercase">Comprado</span>
                      <button
                        v-if="Number(ins.comprado || 0) !== 0"
                        type="button"
                        class="text-blue-600 underline font-bold tabular-nums cursor-pointer"
                        @click="abrirMovimientos(ins, partida, 'comprado')"
                      >
                        {{ fmtNum(ins.comprado) }}
                      </button>
                      <span v-else class="text-slate-700 tabular-nums">0</span>
                    </div>
                    <div class="rounded-lg bg-slate-50 p-2 border border-slate-100">
                      <span class="block text-[10px] font-bold text-slate-400 uppercase">Por Requisitar</span>
                      <span class="font-semibold tabular-nums" :class="Number(ins.por_requisitar || 0) < 0 ? 'text-rose-600' : 'text-slate-800'">
                        {{ fmtNum(ins.por_requisitar) }}
                      </span>
                    </div>
                    <div class="rounded-lg bg-slate-50 p-2 border border-slate-100">
                      <span class="block text-[10px] font-bold text-slate-400 uppercase">Req - Comp</span>
                      <span class="font-semibold tabular-nums" :class="Number(calcPorComprar(ins) || 0) < 0 ? 'text-rose-600' : 'text-slate-800'">
                        {{ fmtNum(calcPorComprar(ins)) }}
                      </span>
                    </div>
                  </div>

                  <button
                    type="button"
                    class="w-full flex items-center justify-between text-[11px] font-semibold text-[#3c3489] bg-[#f4f2fc] rounded-lg px-2.5 py-1.5 cursor-pointer"
                    @click="toggleAlmacen(`${partida.id}_${ins.clave}`)"
                  >
                    <span>Almacén (Entradas / Por recibir / Salidas)</span>
                    <ChevronUp v-if="expandedAlmacen[`${partida.id}_${ins.clave}`]" :size="14" />
                    <ChevronDown v-else :size="14" />
                  </button>

                  <div
                    v-if="expandedAlmacen[`${partida.id}_${ins.clave}`]"
                    class="grid grid-cols-3 gap-1.5 text-[11px] pt-1"
                  >
                    <div class="rounded bg-slate-50 p-1.5 text-center">
                      <span class="block text-[9px] text-slate-400 uppercase">Entradas OC</span>
                      <span class="font-semibold tabular-nums">{{ fmtNum(ins.entradas_oc) }}</span>
                    </div>
                    <div class="rounded bg-slate-50 p-1.5 text-center">
                      <span class="block text-[9px] text-slate-400 uppercase">Por Recibir</span>
                      <span class="font-semibold tabular-nums">{{ fmtNum(ins.por_recibir) }}</span>
                    </div>
                    <div class="rounded bg-slate-50 p-1.5 text-center">
                      <span class="block text-[9px] text-slate-400 uppercase">Salidas</span>
                      <span class="font-semibold tabular-nums">{{ fmtNum(ins.salidas_consumo) }}</span>
                    </div>
                  </div>
                </div>
              </div>
            </div>
          </div>
        </div>
      </div>

      <!-- Resumen de la Obra -->
      <div v-if="reporte.resumen?.length" class="space-y-2 pt-2">
        <h2 class="text-sm font-extrabold text-slate-800 tracking-tight px-1">Resumen de la obra</h2>

        <!-- Tabla resumen desktop -->
        <div class="hidden md:block rounded-xl border border-slate-200 bg-white shadow-xs overflow-x-auto">
          <table class="w-full min-w-[1250px] border-collapse text-[12px]">
            <thead>
              <tr class="bg-slate-100/90 text-[10px] font-bold uppercase text-slate-600 border-b border-slate-200">
                <th class="px-2.5 py-2 text-left w-[72px]">Clave</th>
                <th class="px-2.5 py-2 text-left">Insumo</th>
                <th class="px-2 py-2 text-right w-[88px]">Presupuesto Base</th>
                <th class="px-2 py-2 text-right w-[74px]">Aditiva</th>
                <th class="px-2 py-2 text-right w-[78px]">Deductiva</th>
                <th class="px-2 py-2 text-right w-[88px]">Presupuesto Real</th>
                <th class="px-2 py-2 text-right w-[88px]">Requisitado</th>
                <th class="px-2 py-2 text-right w-[86px]">Comprado</th>
                <th class="px-2 py-2 text-right w-[84px]">Por Requisitar</th>
                <th class="px-2 py-2 text-right w-[90px]">Requisitado - Comprado</th>
                <th class="px-2 py-2 text-right w-[82px] bg-[#ebe8fb] text-[#3c3489]">Entradas OC</th>
                <th class="px-2 py-2 text-right w-[80px] bg-[#ebe8fb] text-[#3c3489]">Por Recibir</th>
                <th class="px-2 py-2 text-right w-[82px] bg-[#ebe8fb] text-[#3c3489]">Salidas Consumo</th>
                <th class="px-2 py-2 text-right w-[84px] bg-[#ebe8fb] text-[#3c3489]">Existencia CC</th>
              </tr>
            </thead>
            <tbody class="divide-y divide-slate-100">
              <tr v-for="ins in reporte.resumen" :key="ins.clave" class="hover:bg-slate-50/70">
                <td class="px-2.5 py-2 font-mono text-slate-700">{{ ins.clave }}</td>
                <td class="px-2.5 py-2 font-medium text-slate-900">{{ ins.nombre }}</td>
                <td class="px-2 py-2 text-right tabular-nums">{{ fmtNum(calcBase(ins)) }}</td>
                <td class="px-2 py-2 text-right tabular-nums">{{ fmtNum(ins.aditiva) }}</td>
                <td class="px-2 py-2 text-right tabular-nums">{{ fmtNum(ins.deductiva) }}</td>
                <td class="px-2 py-2 text-right tabular-nums font-semibold">{{ fmtNum(calcReal(ins)) }}</td>
                <td class="px-2 py-2 text-right tabular-nums">
                  <button
                    v-if="Number(ins.requisitado || 0) !== 0"
                    type="button"
                    class="text-blue-600 hover:text-blue-800 underline font-semibold cursor-pointer"
                    @click="abrirMovimientos(ins, null, 'requisitado')"
                  >
                    {{ fmtNum(ins.requisitado) }}
                  </button>
                  <span v-else>{{ fmtNum(ins.requisitado) }}</span>
                </td>
                <td class="px-2 py-2 text-right tabular-nums">
                  <button
                    v-if="Number(ins.comprado || 0) !== 0"
                    type="button"
                    class="text-blue-600 hover:text-blue-800 underline font-semibold cursor-pointer"
                    @click="abrirMovimientos(ins, null, 'comprado')"
                  >
                    {{ fmtNum(ins.comprado) }}
                  </button>
                  <span v-else>{{ fmtNum(ins.comprado) }}</span>
                </td>
                <td class="px-2 py-2 text-right tabular-nums">{{ fmtNum(ins.por_requisitar) }}</td>
                <td class="px-2 py-2 text-right tabular-nums">{{ fmtNum(calcPorComprar(ins)) }}</td>
                <td class="px-2 py-2 text-right tabular-nums">{{ fmtNum(ins.entradas_oc) }}</td>
                <td class="px-2 py-2 text-right tabular-nums">{{ fmtNum(ins.por_recibir) }}</td>
                <td class="px-2 py-2 text-right tabular-nums">{{ fmtNum(ins.salidas_consumo) }}</td>
                <td class="px-2 py-2 text-right tabular-nums font-semibold">{{ fmtNum(ins.existencia_cc) }}</td>
              </tr>
            </tbody>
          </table>
        </div>

        <!-- Tarjetas resumen móvil -->
        <div class="md:hidden space-y-2.5">
          <div
            v-for="ins in reporte.resumen"
            :key="ins.clave"
            class="rounded-xl border border-indigo-200/80 bg-indigo-50/20 shadow-xs p-3 space-y-2"
          >
            <div>
              <span class="inline-block font-mono text-[11px] font-bold px-2 py-0.5 rounded bg-indigo-100 text-indigo-700">
                {{ ins.clave }} · TOTAL OBRA
              </span>
              <p class="text-xs font-bold text-slate-900 mt-1">{{ ins.nombre }}</p>
            </div>
            <div class="grid grid-cols-2 gap-2 text-xs">
              <div class="rounded-lg bg-white p-2 border border-slate-200/70">
                <span class="block text-[10px] font-bold text-slate-400 uppercase">Ppto Real</span>
                <span class="font-bold text-slate-900 tabular-nums">{{ fmtNum(calcReal(ins)) }}</span>
              </div>
              <div class="rounded-lg bg-white p-2 border border-slate-200/70">
                <span class="block text-[10px] font-bold text-slate-400 uppercase">Existencia CC</span>
                <span class="font-bold text-[#3c3489] tabular-nums">{{ fmtNum(ins.existencia_cc) }}</span>
              </div>
              <div class="rounded-lg bg-white p-2 border border-blue-100">
                <span class="block text-[10px] font-bold text-blue-500 uppercase">Requisitado</span>
                <button
                  v-if="Number(ins.requisitado || 0) !== 0"
                  type="button"
                  class="text-blue-600 underline font-bold tabular-nums cursor-pointer"
                  @click="abrirMovimientos(ins, null, 'requisitado')"
                >
                  {{ fmtNum(ins.requisitado) }}
                </button>
                <span v-else>0</span>
              </div>
              <div class="rounded-lg bg-white p-2 border border-blue-100">
                <span class="block text-[10px] font-bold text-blue-500 uppercase">Comprado</span>
                <button
                  v-if="Number(ins.comprado || 0) !== 0"
                  type="button"
                  class="text-blue-600 underline font-bold tabular-nums cursor-pointer"
                  @click="abrirMovimientos(ins, null, 'comprado')"
                >
                  {{ fmtNum(ins.comprado) }}
                </button>
                <span v-else>0</span>
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>

    <!-- Modal de Movimientos (Requisiciones y Órdenes de Compra) -->
    <Teleport to="body">
      <div
        v-if="movModal.open"
        class="fixed inset-0 z-50 flex items-end sm:items-center justify-center bg-slate-900/40 backdrop-blur-xs p-0 sm:p-4"
        @click.self="movModal.open = false"
      >
        <div class="w-full sm:max-w-5xl max-h-[88vh] bg-white rounded-t-3xl sm:rounded-2xl border border-slate-200 shadow-2xl flex flex-col overflow-hidden">
          <div class="flex items-start justify-between gap-3 px-5 py-4 border-b border-slate-100 bg-slate-50/80">
            <div class="min-w-0">
              <h3 class="text-sm font-extrabold text-slate-900">{{ movModal.titulo }}</h3>
              <p class="text-xs text-slate-500 mt-0.5 truncate">{{ movModal.descripcion }}</p>
            </div>
            <button
              type="button"
              class="p-1.5 rounded-lg text-slate-400 hover:text-rose-600 hover:bg-rose-50 cursor-pointer shrink-0"
              @click="movModal.open = false"
            >
              <X :size="17" />
            </button>
          </div>

          <div class="p-4 sm:p-5 overflow-y-auto space-y-5">
            <div v-if="movModal.loading" class="py-10 flex items-center justify-center gap-2 text-xs text-slate-500">
              <Loader2 :size="18" class="animate-spin text-indigo-600" />
              Consultando movimientos...
            </div>

            <div
              v-else-if="movModal.error"
              class="rounded-xl border border-rose-200 bg-rose-50 p-3 text-xs text-rose-700"
            >
              {{ movModal.error }}
            </div>

            <template v-else-if="movModal.data">
              <!-- Requisiciones -->
              <div class="space-y-2">
                <h4 class="text-xs font-extrabold uppercase tracking-wider text-[#0069aa]">
                  Requisiciones autorizadas
                </h4>
                <div v-if="movModal.data.requisiciones?.length" class="rounded-xl border border-slate-200 overflow-x-auto">
                  <table class="w-full min-w-[680px] border-collapse text-xs">
                    <thead>
                      <tr class="bg-slate-100 text-[10px] font-bold uppercase text-slate-600 border-b border-slate-200">
                        <th class="px-2.5 py-2 text-left">Folio</th>
                        <th class="px-2.5 py-2 text-left">Fecha</th>
                        <th class="px-2.5 py-2 text-left">Solicitante</th>
                        <th class="px-2.5 py-2 text-left">Nodo</th>
                        <th class="px-2.5 py-2 text-right">Pda</th>
                        <th class="px-2.5 py-2 text-right">Cantidad</th>
                        <th class="px-2.5 py-2 text-right">Comprada</th>
                        <th class="px-2.5 py-2 text-right">Pendiente</th>
                      </tr>
                    </thead>
                    <tbody class="divide-y divide-slate-100">
                      <tr v-for="(r, idx) in movModal.data.requisiciones" :key="idx">
                        <td class="px-2.5 py-1.5 font-mono font-semibold">{{ r.folio }}</td>
                        <td class="px-2.5 py-1.5">{{ fmtFecha(r.fecha) }}</td>
                        <td class="px-2.5 py-1.5">{{ r.solicitante }}</td>
                        <td class="px-2.5 py-1.5 font-mono">{{ r.nodo?.codigo }}</td>
                        <td class="px-2.5 py-1.5 text-right tabular-nums">{{ r.pda }}</td>
                        <td class="px-2.5 py-1.5 text-right tabular-nums">{{ fmtNum(r.cantidad) }}</td>
                        <td class="px-2.5 py-1.5 text-right tabular-nums">{{ fmtNum(r.cantidad_comprada) }}</td>
                        <td class="px-2.5 py-1.5 text-right tabular-nums">{{ fmtNum(r.cantidad_pendiente) }}</td>
                      </tr>
                    </tbody>
                    <tfoot>
                      <tr class="bg-slate-50 font-bold border-t border-slate-200">
                        <td colspan="5" class="px-2.5 py-1.5 text-right">Total</td>
                        <td class="px-2.5 py-1.5 text-right tabular-nums">{{ fmtNum(movModal.data.total_requisitado) }}</td>
                        <td colspan="2" />
                      </tr>
                    </tfoot>
                  </table>
                </div>
                <p v-else class="text-xs text-slate-400">Sin requisiciones autorizadas.</p>
              </div>

              <!-- Órdenes de Compra -->
              <div class="space-y-2">
                <h4 class="text-xs font-extrabold uppercase tracking-wider text-[#0069aa]">
                  Órdenes de compra autorizadas
                </h4>
                <div v-if="movModal.data.ordenes_compra?.length" class="rounded-xl border border-slate-200 overflow-x-auto">
                  <table class="w-full min-w-[680px] border-collapse text-xs">
                    <thead>
                      <tr class="bg-slate-100 text-[10px] font-bold uppercase text-slate-600 border-b border-slate-200">
                        <th class="px-2.5 py-2 text-left">Folio</th>
                        <th class="px-2.5 py-2 text-left">Fecha</th>
                        <th class="px-2.5 py-2 text-left">Proveedor</th>
                        <th class="px-2.5 py-2 text-left">Origen</th>
                        <th class="px-2.5 py-2 text-left">Requisición</th>
                        <th class="px-2.5 py-2 text-left">Nodo</th>
                        <th class="px-2.5 py-2 text-right">Cantidad</th>
                      </tr>
                    </thead>
                    <tbody class="divide-y divide-slate-100">
                      <tr v-for="(o, idx) in movModal.data.ordenes_compra" :key="idx">
                        <td class="px-2.5 py-1.5 font-mono font-semibold">{{ o.folio }}</td>
                        <td class="px-2.5 py-1.5">{{ fmtFecha(o.fecha) }}</td>
                        <td class="px-2.5 py-1.5">{{ o.proveedor }}</td>
                        <td class="px-2.5 py-1.5">{{ o.origen }}</td>
                        <td class="px-2.5 py-1.5 font-mono">{{ o.requisicion || '—' }}</td>
                        <td class="px-2.5 py-1.5 font-mono">{{ o.nodo?.codigo }}</td>
                        <td class="px-2.5 py-1.5 text-right tabular-nums">{{ fmtNum(o.cantidad) }}</td>
                      </tr>
                    </tbody>
                    <tfoot>
                      <tr class="bg-slate-50 font-bold border-t border-slate-200">
                        <td colspan="6" class="px-2.5 py-1.5 text-right">Total</td>
                        <td class="px-2.5 py-1.5 text-right tabular-nums">{{ fmtNum(movModal.data.total_comprado) }}</td>
                      </tr>
                    </tfoot>
                  </table>
                </div>
                <p v-else class="text-xs text-slate-400">Sin órdenes de compra autorizadas.</p>
              </div>
            </template>
          </div>
        </div>
      </div>
    </Teleport>
  </section>
</template>
