<script setup lang="ts">
import { computed, ref } from 'vue'
import {
  ArrowRight,
  ArrowRightLeft,
  Check,
  CheckCircle2,
  Copy,
  Database,
  FileText,
  Link2,
  Loader2,
  Search,
} from 'lucide-vue-next'
import { buscarCentrosCosto, type CatalogItem } from '@/modules/orden_compra/api'
import {
  buscarProveedoresEk9,
  consultarOcEk10,
  guardarMapeoOcEk9,
  type Ek9ProveedorItem,
  type OcEk10Item,
} from '../api'

const activeTab = ref<'EK10' | 'EK9'>('EK10')

// --- Estado EK10 ---
const obraQuery = ref('')
const selectedCc = ref<CatalogItem | null>(null)
const ccOpciones = ref<CatalogItem[]>([])
const showCcDropdown = ref(false)
const loadingCc = ref(false)
let ccTimer: ReturnType<typeof setTimeout> | null = null

const ocQuery = ref('')
const loadingEk10 = ref(false)
const errorEk10 = ref('')
const ocActual = ref<OcEk10Item | null>(null)
const coincidencias = ref<OcEk10Item[]>([])

// --- Estado EK9 ---
const ek9Empresa = ref<'01' | '14' | 'AMBAS'>('01')
const ek9Query = ref('')
const loadingEk9 = ref(false)
const errorEk9 = ref('')
const ek9Items = ref<Ek9ProveedorItem[]>([])
const ek9Seleccionado = ref<Ek9ProveedorItem | null>(null)

// --- Estado Mapear y UI ---
const mappingLoading = ref(false)
const mappingFeedback = ref<{ type: 'ok' | 'err'; text: string } | null>(null)
const copiedKey = ref('')

const canMapear = computed(() => Boolean(ocActual.value && ek9Seleccionado.value?.numpro))

function onObraInput() {
  selectedCc.value = null
  if (ccTimer) clearTimeout(ccTimer)
  const q = obraQuery.value.trim()
  if (!q) {
    ccOpciones.value = []
    showCcDropdown.value = false
    return
  }
  ccTimer = setTimeout(async () => {
    loadingCc.value = true
    try {
      const res = await buscarCentrosCosto(q)
      ccOpciones.value = (res.items || []).slice(0, 15)
      showCcDropdown.value = ccOpciones.value.length > 0
    } catch {
      ccOpciones.value = []
    } finally {
      loadingCc.value = false
    }
  }, 260)
}

function seleccionarCc(cc: CatalogItem) {
  selectedCc.value = cc
  obraQuery.value = `${cc.Clave || ''} · ${cc.Nombre || ''}`.replace(/^ · /, '')
  showCcDropdown.value = false
}

function handleBlurCc() {
  setTimeout(() => {
    showCcDropdown.value = false
  }, 160)
}

async function ejecutarBusquedaEk9(q: string, emp: '01' | '14' | 'AMBAS') {
  errorEk9.value = ''
  loadingEk9.value = true
  try {
    const res = await buscarProveedoresEk9(emp, q.trim(), 50)
    ek9Items.value = res.items || []
    ek9Seleccionado.value = ek9Items.value[0] ?? null
    if (res.errores?.length && ek9Items.value.length === 0) {
      errorEk9.value = res.errores.join(' | ')
    }
  } catch (err) {
    errorEk9.value = err instanceof Error ? err.message : 'Error consultando EK9.'
    ek9Items.value = []
    ek9Seleccionado.value = null
  } finally {
    loadingEk9.value = false
  }
}

async function autoBuscarEk9DesdeOc(oc: OcEk10Item) {
  const emp: '01' | '14' = oc.empresa_ek9_sugerida === '14' ? '14' : '01'
  ek9Empresa.value = emp
  const nombre = (oc.proveedor.nombre_completo || oc.proveedor.nombre || '').trim()
  const rfc = (oc.proveedor.rfc || '').trim()
  const primaryQuery = nombre || rfc
  if (!primaryQuery) return

  ek9Query.value = primaryQuery
  await ejecutarBusquedaEk9(primaryQuery, emp)

  // Si por nombre en la compañía no hubo coincidencia exacta, intenta con RFC o en ambas bases
  if (ek9Items.value.length === 0 && rfc && primaryQuery !== rfc) {
    ek9Query.value = rfc
    await ejecutarBusquedaEk9(rfc, emp)
  }
  if (ek9Items.value.length === 0) {
    ek9Empresa.value = 'AMBAS'
    ek9Query.value = nombre || rfc
    await ejecutarBusquedaEk9(ek9Query.value, 'AMBAS')
  }
}

async function handleConsultarEk10() {
  errorEk10.value = ''
  mappingFeedback.value = null
  const obraVal = selectedCc.value?.Clave || obraQuery.value.trim()
  if (!obraVal && !selectedCc.value?.ID) {
    errorEk10.value = 'Ingresa o selecciona una Obra (Centro de Costo).'
    return
  }
  loadingEk10.value = true
  try {
    const res = await consultarOcEk10(obraVal, ocQuery.value.trim(), selectedCc.value?.ID ?? null)
    coincidencias.value = res.coincidencias || []
    ocActual.value = res.oc
    if (!res.ok || !res.oc) {
      errorEk10.value = res.mensaje || 'No se encontró la OC.'
      return
    }
    // Automáticamente busca el proveedor en EK9 en segundo plano
    void autoBuscarEk9DesdeOc(res.oc)
  } catch (err) {
    errorEk10.value = err instanceof Error ? err.message : 'Error al consultar EK10.'
    ocActual.value = null
    coincidencias.value = []
  } finally {
    loadingEk10.value = false
  }
}

function seleccionarCoincidencia(item: OcEk10Item) {
  ocActual.value = item
  mappingFeedback.value = null
  void autoBuscarEk9DesdeOc(item)
}

function handleBuscarEk9Manual() {
  mappingFeedback.value = null
  void ejecutarBusquedaEk9(ek9Query.value, ek9Empresa.value)
}

async function handleMapear() {
  if (!ocActual.value || !ek9Seleccionado.value) return
  mappingFeedback.value = null
  mappingLoading.value = true
  try {
    const res = await guardarMapeoOcEk9({
      obra_clave: ocActual.value.centro_costo.clave,
      folio_oc: ocActual.value.folio,
      compania_clave: ocActual.value.compania.clave,
      compania_nombre: ocActual.value.compania.nombre,
      ek10_prov_id: ocActual.value.proveedor.id,
      ek10_prov_clave: ocActual.value.proveedor.clave,
      ek10_prov_nombre: ocActual.value.proveedor.nombre_completo || ocActual.value.proveedor.nombre,
      ek10_prov_rfc: ocActual.value.proveedor.rfc,
      ek9_empresa: ek9Seleccionado.value.empresa,
      ek9_numpro: ek9Seleccionado.value.numpro,
      ek9_nombre: ek9Seleccionado.value.nombre,
      ek9_rfc: ek9Seleccionado.value.rfc,
    })
    mappingFeedback.value = { type: 'ok', text: res.mensaje }
  } catch (err) {
    mappingFeedback.value = {
      type: 'err',
      text: err instanceof Error ? err.message : 'Error al guardar mapeo.',
    }
  } finally {
    mappingLoading.value = false
  }
}

async function copiarTexto(key: string, val: string) {
  if (!val) return
  try {
    await navigator.clipboard.writeText(val)
    copiedKey.value = key
    setTimeout(() => {
      if (copiedKey.value === key) copiedKey.value = ''
    }, 1500)
  } catch {
    // ignore
  }
}

function formatFecha(iso: string): string {
  if (!iso) return '—'
  return iso.split('T')[0] || iso
}
</script>

<template>
  <section class="h-full flex flex-col rounded-2xl border border-slate-200 bg-white shadow-sm p-3.5 sm:p-5 gap-3.5">
    <!-- Encabezado + Botones EK10 / EK9 -->
    <div class="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2.5 border-b border-slate-100 pb-3">
      <div class="hidden xl:flex items-center gap-2.5">
        <div class="h-9 w-9 rounded-xl bg-indigo-50 text-indigo-600 flex items-center justify-center shrink-0">
          <ArrowRightLeft :size="18" />
        </div>
        <div>
          <h2 class="text-sm font-bold tracking-wide text-slate-900 uppercase">MAPEO OC A EK9</h2>
          <p class="text-xs text-slate-500">Consulta OC en EK10 y ubica su ID en EK9</p>
        </div>
      </div>

      <!-- Selector EK10 / EK9 (adaptado a móvil y escritorio) -->
      <div class="grid grid-cols-2 sm:inline-flex rounded-xl bg-slate-100 p-1 gap-1 w-full sm:w-auto">
        <button
          type="button"
          class="inline-flex items-center justify-center gap-1.5 px-3.5 py-2 sm:py-1.5 rounded-lg text-xs font-bold transition-all cursor-pointer"
          :class="
            activeTab === 'EK10'
              ? 'bg-white text-indigo-700 shadow-sm'
              : 'text-slate-600 hover:text-slate-900'
          "
          @click="activeTab = 'EK10'"
        >
          <span>EK10</span>
          <CheckCircle2 v-if="ocActual" :size="13" class="text-emerald-600" />
        </button>

        <button
          type="button"
          class="inline-flex items-center justify-center gap-1.5 px-3.5 py-2 sm:py-1.5 rounded-lg text-xs font-bold transition-all cursor-pointer"
          :class="
            activeTab === 'EK9'
              ? 'bg-white text-emerald-700 shadow-sm'
              : 'text-slate-600 hover:text-slate-900'
          "
          @click="activeTab = 'EK9'"
        >
          <span>EK9</span>
          <Loader2 v-if="loadingEk9" :size="12" class="animate-spin text-emerald-600" />
          <span
            v-else-if="ek9Seleccionado"
            class="px-1.5 py-0.5 rounded-md bg-emerald-100 text-emerald-800 font-mono text-[10px]"
          >
            #{{ ek9Seleccionado.numpro }}
          </span>
        </button>
      </div>
    </div>

    <!-- ==================== PESTAÑA EK10 ==================== -->
    <div v-show="activeTab === 'EK10'" class="flex-1 flex flex-col gap-3">
      <form class="grid grid-cols-1 sm:grid-cols-12 gap-2.5 sm:gap-3" @submit.prevent="handleConsultarEk10">
        <div class="sm:col-span-6 relative">
          <label class="block text-[11px] font-semibold uppercase tracking-wider text-slate-500 mb-1">
            Obra / Centro de Costo
          </label>
          <div class="relative">
            <input
              v-model="obraQuery"
              type="text"
              placeholder="Ej. EDA o nombre de obra..."
              class="w-full rounded-xl border border-slate-200 bg-slate-50/60 px-3 py-2.5 sm:py-2 text-sm text-slate-800 placeholder-slate-400 focus:border-indigo-500 focus:bg-white focus:outline-none transition-colors"
              @input="onObraInput"
              @focus="showCcDropdown = ccOpciones.length > 0"
              @blur="handleBlurCc"
            />
            <Loader2
              v-if="loadingCc"
              :size="14"
              class="animate-spin text-slate-400 absolute right-3 top-1/2 -translate-y-1/2"
            />
          </div>

          <ul
            v-if="showCcDropdown && ccOpciones.length"
            class="absolute z-20 mt-1 w-full max-h-56 overflow-y-auto rounded-xl border border-slate-200 bg-white shadow-lg py-1 text-xs"
          >
            <li
              v-for="cc in ccOpciones"
              :key="cc.ID"
              class="px-3 py-2.5 sm:py-2 hover:bg-indigo-50 cursor-pointer flex items-center justify-between gap-2"
              @mousedown.prevent="seleccionarCc(cc)"
            >
              <span class="font-semibold text-indigo-700 shrink-0">{{ cc.Clave }}</span>
              <span class="text-slate-600 truncate">{{ cc.Nombre }}</span>
            </li>
          </ul>
        </div>

        <div class="sm:col-span-4">
          <label class="block text-[11px] font-semibold uppercase tracking-wider text-slate-500 mb-1">
            No. OC / Folio
          </label>
          <input
            v-model="ocQuery"
            type="text"
            placeholder="Ej. EDA-00000058 o 58"
            class="w-full rounded-xl border border-slate-200 bg-slate-50/60 px-3 py-2.5 sm:py-2 text-sm text-slate-800 placeholder-slate-400 focus:border-indigo-500 focus:bg-white focus:outline-none transition-colors"
          />
        </div>

        <div class="sm:col-span-2 flex items-end">
          <button
            type="submit"
            :disabled="loadingEk10"
            class="w-full inline-flex items-center justify-center gap-1.5 rounded-xl bg-slate-900 hover:bg-slate-800 disabled:opacity-50 px-3 py-2.5 sm:py-2 text-sm font-semibold text-white transition-colors cursor-pointer"
          >
            <Loader2 v-if="loadingEk10" :size="15" class="animate-spin" />
            <Search v-else :size="15" />
            <span>Buscar</span>
          </button>
        </div>
      </form>

      <p v-if="errorEk10" class="rounded-xl bg-rose-50 border border-rose-200 px-3 py-2 text-xs text-rose-700">
        {{ errorEk10 }}
      </p>

      <!-- Coincidencias múltiples -->
      <div v-if="coincidencias.length > 1" class="flex flex-wrap items-center gap-1.5">
        <span class="text-[11px] font-semibold text-slate-500 mr-1">Coincidencias ({{ coincidencias.length }}):</span>
        <button
          v-for="item in coincidencias.slice(0, 8)"
          :key="item.id_oc ?? item.folio"
          type="button"
          class="px-2.5 py-1 rounded-lg text-xs font-medium border transition-colors cursor-pointer"
          :class="
            ocActual?.folio === item.folio
              ? 'bg-indigo-600 text-white border-indigo-600'
              : 'bg-slate-50 text-slate-700 border-slate-200 hover:bg-slate-100'
          "
          @click="seleccionarCoincidencia(item)"
        >
          {{ item.folio }}
        </button>
      </div>

      <!-- Resultado EK10 compacto (solo Datos de la OC) -->
      <div v-if="ocActual" class="rounded-xl border border-slate-200 bg-slate-50/50 p-3 space-y-2.5">
        <div class="flex items-center justify-between gap-2 border-b border-slate-200/70 pb-2">
          <div class="flex items-center gap-1.5">
            <FileText :size="14" class="text-indigo-600" />
            <span class="text-xs font-bold uppercase tracking-wider text-slate-800">Datos de la OC</span>
          </div>
          <button
            type="button"
            class="inline-flex items-center gap-1.5 text-[11px] font-semibold text-emerald-700 hover:text-emerald-800 cursor-pointer"
            @click="activeTab = 'EK9'"
          >
            <Loader2 v-if="loadingEk9" :size="12" class="animate-spin text-emerald-600" />
            <span
              v-else-if="ek9Seleccionado"
              class="px-2 py-0.5 rounded-md bg-emerald-600 text-white font-mono font-bold"
            >
              ID EK9: {{ ek9Seleccionado.numpro }}
            </span>
            <span v-else>Ir a EK9</span>
            <ArrowRight :size="12" />
          </button>
        </div>

        <div class="grid grid-cols-2 gap-2 text-xs">
          <div class="bg-white rounded-lg border border-slate-200/80 px-2.5 py-1.5">
            <span class="block text-[10px] font-semibold uppercase text-slate-400">Folio</span>
            <span class="font-mono font-bold text-slate-900">{{ ocActual.folio }}</span>
          </div>

          <div class="bg-white rounded-lg border border-slate-200/80 px-2.5 py-1.5">
            <span class="block text-[10px] font-semibold uppercase text-slate-400">Fecha</span>
            <span class="font-medium text-slate-800">{{ formatFecha(ocActual.fecha) }}</span>
          </div>

          <div class="col-span-2 bg-white rounded-lg border border-slate-200/80 px-2.5 py-1.5">
            <span class="block text-[10px] font-semibold uppercase text-slate-400">Compañía</span>
            <span class="font-semibold text-slate-900 block truncate">
              {{ ocActual.compania.clave ? `${ocActual.compania.clave} · ` : '' }}{{ ocActual.compania.nombre || '—' }}
            </span>
          </div>

          <div class="col-span-2 bg-white rounded-lg border border-indigo-200 px-2.5 py-1.5">
            <span class="block text-[10px] font-semibold uppercase text-indigo-600">Clave EK10 Proveedor</span>
            <div class="flex items-center justify-between gap-2 mt-0.5">
              <div class="min-w-0">
                <span class="font-mono font-bold text-slate-900 block truncate">
                  {{ ocActual.proveedor.clave || '—' }}
                </span>
                <span
                  v-if="ocActual.proveedor.nombre_completo || ocActual.proveedor.nombre"
                  class="text-[11px] text-slate-500 block truncate"
                >
                  {{ ocActual.proveedor.nombre_completo || ocActual.proveedor.nombre }}
                </span>
              </div>
              <button
                v-if="ocActual.proveedor.clave"
                type="button"
                class="text-slate-400 hover:text-indigo-600 cursor-pointer shrink-0 p-1"
                title="Copiar clave EK10"
                @click="copiarTexto('ek10_clave', ocActual.proveedor.clave)"
              >
                <Check v-if="copiedKey === 'ek10_clave'" :size="14" class="text-emerald-600" />
                <Copy v-else :size="14" />
              </button>
            </div>
          </div>
        </div>
      </div>

      <div
        v-else-if="!loadingEk10 && !errorEk10"
        class="flex-1 flex flex-col items-center justify-center text-center py-8 px-4 rounded-xl border border-dashed border-slate-200 bg-slate-50/40"
      >
        <Search :size="22" class="text-slate-300 mb-2" />
        <p class="text-sm font-medium text-slate-600">Ingresa Obra y número de OC</p>
        <p class="text-xs text-slate-400 mt-0.5">
          Se obtendrá Proveedor y Compañía, y se buscará automáticamente en EK9.
        </p>
      </div>
    </div>

    <!-- ==================== PESTAÑA EK9 ==================== -->
    <div v-show="activeTab === 'EK9'" class="flex-1 flex flex-col gap-3">
      <form class="space-y-2.5" @submit.prevent="handleBuscarEk9Manual">
        <div class="flex flex-wrap items-center gap-1.5">
          <span class="text-[11px] font-semibold uppercase tracking-wider text-slate-500 mr-1">Base EK9:</span>
          <button
            v-for="opt in [
              { value: '01', label: '01 · Aryve' },
              { value: '14', label: '14 · Velas' },
              { value: 'AMBAS', label: 'Ambas' },
            ] as const"
            :key="opt.value"
            type="button"
            class="px-2.5 py-1 rounded-lg text-xs font-semibold border transition-colors cursor-pointer"
            :class="
              ek9Empresa === opt.value
                ? 'bg-emerald-600 text-white border-emerald-600'
                : 'bg-slate-50 text-slate-700 border-slate-200 hover:bg-slate-100'
            "
            @click="ek9Empresa = opt.value"
          >
            {{ opt.label }}
          </button>
        </div>

        <div class="flex flex-col sm:flex-row items-stretch sm:items-center gap-2">
          <div class="relative flex-1">
            <Search
              :size="15"
              class="text-slate-400 absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none"
            />
            <input
              v-model="ek9Query"
              type="text"
              placeholder="Ej. LEYDI HER, 11598 o RFC..."
              class="w-full rounded-xl border border-slate-200 bg-slate-50/60 pl-9 pr-3 py-2.5 sm:py-2 text-sm text-slate-800 placeholder-slate-400 focus:border-emerald-500 focus:bg-white focus:outline-none transition-colors"
            />
          </div>
          <button
            type="submit"
            :disabled="loadingEk9"
            class="inline-flex items-center justify-center gap-1.5 rounded-xl bg-emerald-600 hover:bg-emerald-500 disabled:opacity-50 px-4 py-2.5 sm:py-2 text-sm font-semibold text-white transition-colors cursor-pointer shrink-0"
          >
            <Loader2 v-if="loadingEk9" :size="15" class="animate-spin" />
            <Search v-else :size="15" />
            <span>Buscar EK9</span>
          </button>
        </div>
      </form>

      <p v-if="errorEk9" class="rounded-xl bg-rose-50 border border-rose-200 px-3 py-2 text-xs text-rose-700">
        {{ errorEk9 }}
      </p>

      <div v-if="ek9Items.length" class="flex-1 overflow-y-auto max-h-[340px] space-y-2 pr-0.5">
        <div
          v-for="item in ek9Items"
          :key="`${item.empresa}-${item.numpro}`"
          class="rounded-xl border p-3 transition-colors cursor-pointer"
          :class="
            ek9Seleccionado?.numpro === item.numpro && ek9Seleccionado?.empresa === item.empresa
              ? 'border-emerald-500 bg-emerald-50/40 ring-1 ring-emerald-500/30'
              : 'border-slate-200 bg-slate-50/40 hover:border-emerald-300'
          "
          @click="ek9Seleccionado = item"
        >
          <div class="flex flex-wrap items-center justify-between gap-2">
            <div class="flex flex-wrap items-center gap-1.5">
              <button
                type="button"
                class="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg bg-emerald-600 hover:bg-emerald-500 text-white font-mono text-xs font-bold cursor-pointer transition-colors"
                title="Copiar ID EK9 (numpro)"
                @click.stop="copiarTexto(`numpro-${item.empresa}-${item.numpro}`, item.numpro)"
              >
                <span>ID EK9: {{ item.numpro }}</span>
                <Check v-if="copiedKey === `numpro-${item.empresa}-${item.numpro}`" :size="12" />
                <Copy v-else :size="12" />
              </button>

              <span class="px-2 py-0.5 rounded-md bg-slate-200/70 text-slate-700 text-[11px] font-semibold">
                Cía {{ item.empresa }}
              </span>

              <span
                class="px-2 py-0.5 rounded-md text-[11px] font-semibold"
                :class="
                  item.estatus === 'Vigente'
                    ? 'bg-emerald-100 text-emerald-800'
                    : 'bg-rose-100 text-rose-700'
                "
              >
                {{ item.estatus }}
              </span>
            </div>
          </div>

          <p class="text-sm font-bold text-slate-900 mt-1.5">{{ item.nombre || '—' }}</p>
          <p v-if="item.nomcorto" class="text-xs text-slate-500">
            Nombre corto: <span class="font-semibold text-slate-700">{{ item.nomcorto }}</span>
          </p>

          <div class="grid grid-cols-1 sm:grid-cols-3 gap-2 mt-2 pt-2 border-t border-slate-200/70 text-[11px] text-slate-600">
            <div>
              <span class="text-slate-400 uppercase block text-[10px]">RFC</span>
              <span class="font-mono font-semibold text-slate-800">{{ item.rfc || '—' }}</span>
            </div>
            <div>
              <span class="text-slate-400 uppercase block text-[10px]">CURP</span>
              <span class="font-mono text-slate-700 break-all">{{ item.curp || '—' }}</span>
            </div>
            <div>
              <span class="text-slate-400 uppercase block text-[10px]">Ciudad / C.P.</span>
              <span>{{ [item.ciudad, item.cp].filter(Boolean).join(' · ') || '—' }}</span>
            </div>
          </div>
        </div>
      </div>

      <div
        v-else-if="!loadingEk9 && !errorEk9"
        class="flex-1 flex flex-col items-center justify-center text-center py-8 px-4 rounded-xl border border-dashed border-slate-200 bg-slate-50/40"
      >
        <Database :size="22" class="text-slate-300 mb-2" />
        <p class="text-sm font-medium text-slate-600">Sin resultados en EK9</p>
        <p class="text-xs text-slate-400 mt-0.5">
          Consulta una OC en EK10 o busca aquí por nombre, nombre corto, RFC o número.
        </p>
      </div>

      <!-- Barra inferior: Mapear (solo en EK9) -->
      <div class="mt-auto pt-3 border-t border-slate-100 space-y-2">
        <div class="flex items-center justify-between gap-2 rounded-xl bg-slate-50 border border-slate-200 px-3 py-2">
          <div class="flex flex-wrap items-center gap-1.5 text-xs min-w-0">
            <span class="font-mono font-semibold text-slate-800 truncate max-w-[160px] sm:max-w-[200px]">
              {{ ocActual ? (ocActual.proveedor.clave || ocActual.folio) : 'Sin OC EK10' }}
            </span>
            <ArrowRight :size="13" class="text-slate-400 shrink-0" />
            <span
              v-if="ek9Seleccionado"
              class="inline-flex items-center gap-1 px-2 py-0.5 rounded-md bg-emerald-600 text-white font-mono text-[11px] font-bold"
            >
              #{{ ek9Seleccionado.numpro }}
            </span>
            <span v-else class="text-slate-400 text-[11px]">Sin ID EK9</span>
          </div>

          <button
            type="button"
            :disabled="!canMapear || mappingLoading"
            class="inline-flex items-center justify-center gap-1.5 rounded-lg bg-indigo-600 hover:bg-indigo-500 disabled:bg-slate-200 disabled:text-slate-400 px-3.5 py-1.5 text-xs font-semibold text-white transition-colors cursor-pointer shrink-0"
            @click="handleMapear"
          >
            <Loader2 v-if="mappingLoading" :size="13" class="animate-spin" />
            <Link2 v-else :size="13" />
            <span>Mapear</span>
          </button>
        </div>

        <!-- Indicador circular de estado abajo -->
        <div class="flex items-center gap-2 px-1 text-[11px]">
          <span
            class="h-2.5 w-2.5 rounded-full shrink-0 transition-colors"
            :class="
              mappingLoading
                ? 'bg-amber-400 animate-pulse'
                : mappingFeedback?.type === 'ok'
                  ? 'bg-emerald-500 ring-2 ring-emerald-200'
                  : mappingFeedback?.type === 'err'
                    ? 'bg-rose-500 ring-2 ring-rose-200'
                    : 'bg-slate-300'
            "
          />
          <span
            :class="
              mappingFeedback?.type === 'ok'
                ? 'text-emerald-700 font-semibold'
                : mappingFeedback?.type === 'err'
                  ? 'text-rose-700 font-medium'
                  : 'text-slate-500'
            "
          >
            {{
              mappingLoading
                ? 'Guardando mapeo...'
                : mappingFeedback
                  ? mappingFeedback.text
                  : 'Listo para mapear'
            }}
          </span>
        </div>
      </div>
    </div>
  </section>
</template>
