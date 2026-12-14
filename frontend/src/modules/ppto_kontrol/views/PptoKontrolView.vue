<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import {
  AlertTriangle,
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  GitBranch,
  Layers,
  Loader2,
  RefreshCw,
  Search,
  ShieldAlert,
} from 'lucide-vue-next'
import {
  consultarEstadoEscaneoPptoKontrol,
  fetchObrasKontrol,
  iniciarEscaneoPptoKontrol,
  type EscanearPptoKontrolResponse,
  type ObraKontrol,
  type TarjetaKontrol,
} from '../api'

type FiltroVista = 'anomalias' | 'fraccionadas' | 'todas'

const obras = ref<ObraKontrol[]>([])
const loadingObras = ref(false)
const claveInput = ref('KB2')
const loadingScan = ref(false)
const scanProgress = ref(0)
const scanMessage = ref('')
const errorMsg = ref('')
const resultado = ref<EscanearPptoKontrolResponse | null>(null)
const filtroVista = ref<FiltroVista>('anomalias')
const busquedaTexto = ref('')
let pollTimer: number | null = null
let activeScanSeq = 0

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
}

async function ejecutarEscaneo() {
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

  try {
    const start = await iniciarEscaneoPptoKontrol(clave)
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

onMounted(() => {
  void cargarObras()
})

onBeforeUnmount(() => {
  detenerPolling()
})
</script>

<template>
  <div class="mx-auto max-w-7xl px-3 sm:px-6 py-4 sm:py-6 space-y-5">
    <!-- Encabezado y Buscador -->
    <section
      class="rounded-2xl bg-white border border-slate-200/80 shadow-sm p-4 sm:p-6 space-y-4"
    >
      <div class="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
        <div class="flex items-start gap-3">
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

        <button
          type="submit"
          :disabled="loadingScan"
          class="inline-flex items-center justify-center gap-2 px-5 py-2.5 rounded-xl bg-slate-900 hover:bg-slate-800 disabled:opacity-60 text-white text-sm font-semibold shadow-sm transition cursor-pointer shrink-0"
        >
          <Loader2 v-if="loadingScan" :size="16" class="animate-spin" />
          <RefreshCw v-else :size="16" />
          <span>{{ loadingScan ? 'Escaneando obra...' : 'Escanear obra' }}</span>
        </button>
      </form>

      <p
        v-if="loadingObras"
        class="text-[11px] text-slate-400"
      >
        Cargando catálogo de obras vigentes...
      </p>

      <div
        v-if="loadingScan"
        class="rounded-xl bg-slate-50 border border-slate-200/80 px-3.5 py-2.5 space-y-2"
      >
        <div class="flex items-center justify-between gap-2 text-xs text-slate-600 font-medium">
          <span class="flex items-center gap-2 min-w-0">
            <Loader2 :size="14" class="animate-spin text-rose-500 shrink-0" />
            <span class="truncate">{{ scanMessage || 'Escaneando obra...' }}</span>
          </span>
          <span class="font-bold text-slate-800 shrink-0">{{ scanProgress }}%</span>
        </div>
        <div class="h-1.5 w-full rounded-full bg-slate-200 overflow-hidden">
          <div
            class="h-full rounded-full bg-slate-900 transition-all duration-300"
            :style="{ width: `${Math.min(100, Math.max(5, scanProgress))}%` }"
          />
        </div>
      </div>

      <div
        v-if="errorMsg"
        class="rounded-xl bg-rose-50 border border-rose-200 text-rose-700 px-3.5 py-2.5 text-xs sm:text-sm flex items-center gap-2"
      >
        <AlertTriangle :size="16" class="shrink-0" />
        <span>{{ errorMsg }}</span>
      </div>
    </section>

    <!-- Estado inicial vacío -->
    <section
      v-if="!resultado && !loadingScan"
      class="rounded-2xl bg-white border border-dashed border-slate-200 p-8 sm:p-12 text-center space-y-2"
    >
      <Layers :size="28" class="mx-auto text-slate-300" />
      <p class="text-sm font-semibold text-slate-700">
        Selecciona o escribe una obra vigente para auditar su Presupuesto Kontrol
      </p>
      <p class="text-xs text-slate-400 max-w-md mx-auto">
        Analiza en segundos todas las tarjetas del árbol WBS, identifica contratos fraccionados y señala saldos negativos o topes en $0.
      </p>
    </section>

    <!-- Resultados -->
    <template v-if="resultado">
      <!-- Obra activa + KPIs -->
      <div class="space-y-3">
        <div class="flex flex-wrap items-center gap-2 px-1">
          <span
            class="inline-flex items-center px-2.5 py-1 rounded-lg bg-slate-900 text-white text-xs font-bold"
          >
            {{ resultado.obra.clave }}
          </span>
          <span class="text-xs sm:text-sm font-medium text-slate-700">
            {{ resultado.obra.nombre }}
          </span>
        </div>

        <div class="grid grid-cols-2 lg:grid-cols-4 gap-3">
          <div class="rounded-2xl bg-white border border-slate-200/80 p-3.5 sm:p-4 shadow-sm">
            <p class="text-[11px] font-medium text-slate-500 uppercase tracking-wide">
              Tarjetas WBS
            </p>
            <p class="mt-1 text-xl sm:text-2xl font-bold text-slate-900">
              {{ resultado.resumen.total_tarjetas_wbs }}
            </p>
            <p class="text-[11px] text-slate-400 mt-0.5">
              {{ resultado.resumen.total_con_kontrol }} con Kontrol asignado
            </p>
          </div>

          <div class="rounded-2xl bg-white border border-slate-200/80 p-3.5 sm:p-4 shadow-sm">
            <p class="text-[11px] font-medium text-slate-500 uppercase tracking-wide">
              Fraccionadas
            </p>
            <p class="mt-1 text-xl sm:text-2xl font-bold text-amber-600">
              {{ resultado.resumen.total_fraccionadas }}
            </p>
            <p class="text-[11px] text-slate-400 mt-0.5">
              2 o más contratos (#1, #2...)
            </p>
          </div>

          <div class="rounded-2xl bg-white border border-slate-200/80 p-3.5 sm:p-4 shadow-sm">
            <p class="text-[11px] font-medium text-slate-500 uppercase tracking-wide">
              Tarjetas c/ Negativos
            </p>
            <p class="mt-1 text-xl sm:text-2xl font-bold text-rose-600">
              {{ resultado.resumen.total_anomalias }}
            </p>
            <p class="text-[11px] text-slate-400 mt-0.5">
              Con IDs negativos en Suministros
            </p>
          </div>

          <div class="rounded-2xl bg-white border border-slate-200/80 p-3.5 sm:p-4 shadow-sm">
            <p class="text-[11px] font-medium text-slate-500 uppercase tracking-wide">
              Suministros Negativos
            </p>
            <p class="mt-1 text-xl sm:text-2xl font-bold text-rose-700">
              {{ resultado.resumen.total_suministros_negativos ?? resultado.resumen.monto_negativo_total }}
            </p>
            <p class="text-[11px] text-slate-400 mt-0.5">
              Total de insumos con ID &lt; 0
            </p>
          </div>
        </div>
      </div>

      <!-- Filtros -->
      <section class="rounded-2xl bg-white border border-slate-200/80 shadow-sm p-3.5 sm:p-4 space-y-3">
        <div class="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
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

          <div class="relative w-full sm:w-72">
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

        <!-- Vista seccionada por Frente (1.1, 1.2, 2.1...) y Partida -->
        <div v-else class="space-y-4">
          <!-- Banner de Obra estilo reporte -->
          <div class="flex flex-wrap items-center justify-between gap-2 rounded-xl bg-sky-700 text-white px-3.5 py-2.5 shadow-sm">
            <div class="flex items-center gap-2.5 min-w-0">
              <span class="px-2 py-0.5 rounded bg-sky-500/40 border border-sky-300/40 text-[10px] font-bold uppercase tracking-wider shrink-0">
                Obra
              </span>
              <span class="text-xs sm:text-sm font-bold truncate">
                {{ resultado.obra.clave }} — {{ resultado.obra.nombre }}
              </span>
            </div>
            <span class="text-[11px] text-sky-100 font-medium shrink-0">
              {{ tarjetasFiltradas.length }} tarjetas en {{ gruposPorFrente.length }} frentes
            </span>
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
      </section>
    </template>
  </div>
</template>
