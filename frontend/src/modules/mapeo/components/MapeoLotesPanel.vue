<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import {
  CheckCircle2,
  ChevronLeft,
  ChevronRight,
  Eraser,
  Fingerprint,
  Loader2,
  RefreshCw,
  Search,
} from 'lucide-vue-next'
import {
  fetchMapeoLotes,
  fetchMapeoResumen,
  syncMapeoFuentes,
  type MapeoLoteRow,
  type MapeoResumen,
} from '../api'

const resumen = ref<MapeoResumen | null>(null)
const lotes = ref<MapeoLoteRow[]>([])
const totalFiltrados = ref(0)
const cargando = ref(false)
const sincronizando = ref(false)
const feedback = ref<{ type: 'ok' | 'err'; text: string } | null>(null)

// Filtros limpios
const filtroCC = ref('')
const filtroManzana = ref('')
const filtroLote = ref('')
const filtroNoInt = ref('')
const filtroId = ref('')
const filtroBusqueda = ref('')

// Paginación
const pagina = ref(1)
const limite = ref(50)
const totalPaginas = computed(() => Math.max(1, Math.ceil((totalFiltrados.value || 0) / limite.value)))

let debounceTimer: ReturnType<typeof setTimeout> | null = null

async function cargarResumen() {
  try {
    resumen.value = await fetchMapeoResumen()
  } catch {
    // Silencioso si falla resumen inicial
  }
}

async function consultar(resetPagina = false) {
  if (resetPagina) pagina.value = 1
  cargando.value = true
  try {
    const offset = (pagina.value - 1) * limite.value
    const res = await fetchMapeoLotes({
      cc: filtroCC.value,
      manzana: filtroManzana.value,
      lote: filtroLote.value,
      no_int: filtroNoInt.value,
      id_lote_ek: filtroId.value,
      busqueda: filtroBusqueda.value,
      limite: limite.value,
      offset,
    })
    lotes.value = res.registros || []
    totalFiltrados.value = res.total || 0
  } catch (err) {
    feedback.value = {
      type: 'err',
      text: err instanceof Error ? err.message : 'Error consultando lotes',
    }
  } finally {
    cargando.value = false
  }
}

function alCambiarFiltro() {
  if (debounceTimer) clearTimeout(debounceTimer)
  debounceTimer = setTimeout(() => {
    consultar(true)
  }, 240)
}

function limpiar() {
  filtroCC.value = ''
  filtroManzana.value = ''
  filtroLote.value = ''
  filtroNoInt.value = ''
  filtroId.value = ''
  filtroBusqueda.value = ''
  feedback.value = null
  consultar(true)
}

function cambiarPagina(delta: number) {
  const next = pagina.value + delta
  if (next >= 1 && next <= totalPaginas.value) {
    pagina.value = next
    consultar(false)
  }
}

async function sincronizar() {
  if (sincronizando.value) return
  sincronizando.value = true
  feedback.value = null
  try {
    const res = await syncMapeoFuentes()
    feedback.value = {
      type: 'ok',
      text: res.mensaje || 'Sincronización completada.',
    }
    await Promise.all([cargarResumen(), consultar(true)])
  } catch (err) {
    feedback.value = {
      type: 'err',
      text: err instanceof Error ? err.message : 'Error sincronizando fuentes',
    }
  } finally {
    sincronizando.value = false
  }
}

onMounted(() => {
  cargarResumen()
  consultar(true)
})
</script>

<template>
  <div class="space-y-3">
    <!-- Barra superior minimalista -->
    <div class="flex flex-wrap items-center justify-between gap-2">
      <div class="text-[11px] text-slate-400">
        <span v-if="resumen?.fecha_sincronizacion_ek10 && resumen.fecha_sincronizacion_ek10 !== '-'">
          Última sync EK10: {{ resumen.fecha_sincronizacion_ek10 }}
        </span>
      </div>

      <div class="flex items-center gap-1.5">
        <button
          type="button"
          :disabled="sincronizando"
          class="inline-flex items-center gap-1.5 rounded-xl border border-indigo-200 bg-indigo-50 hover:bg-indigo-100 disabled:opacity-50 px-3 py-1.5 text-xs font-bold text-indigo-700 cursor-pointer"
          title="Actualizar EK10 (HTTP) y EK09 (si está en red)"
          @click="sincronizar"
        >
          <RefreshCw :size="13" :class="sincronizando ? 'animate-spin' : ''" />
          {{ sincronizando ? 'Sincronizando...' : 'Sincronizar' }}
        </button>

        <button
          type="button"
          class="inline-flex items-center gap-1.5 rounded-xl border border-slate-200 bg-white hover:bg-slate-50 px-2.5 py-1.5 text-xs font-semibold text-slate-600 cursor-pointer"
          @click="limpiar"
        >
          <Eraser :size="13" />
          Limpiar
        </button>
      </div>
    </div>

    <p
      v-if="feedback"
      class="rounded-xl px-3 py-2 text-xs font-medium border"
      :class="
        feedback.type === 'ok'
          ? 'bg-emerald-50 border-emerald-200 text-emerald-700'
          : 'bg-rose-50 border-rose-200 text-rose-700'
      "
    >
      {{ feedback.text }}
    </p>

    <!-- Filtros limpios (sin placeholders de ejemplo ni botones de obras rápidas) -->
    <div class="rounded-2xl border border-slate-200 bg-slate-50/70 p-3">
      <div class="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-2">
        <div>
          <label class="block text-[10px] font-bold uppercase tracking-wider text-slate-500 mb-1">
            Obra / CC
          </label>
          <input
            v-model="filtroCC"
            type="text"
            class="w-full rounded-xl border border-slate-200 bg-white px-2.5 py-1.5 text-xs font-mono uppercase text-slate-800 focus:border-indigo-500 focus:outline-none"
            @input="alCambiarFiltro"
          />
        </div>

        <div>
          <label class="block text-[10px] font-bold uppercase tracking-wider text-slate-500 mb-1">
            Manzana
          </label>
          <input
            v-model="filtroManzana"
            type="text"
            class="w-full rounded-xl border border-slate-200 bg-white px-2.5 py-1.5 text-xs font-mono text-slate-800 focus:border-indigo-500 focus:outline-none"
            @input="alCambiarFiltro"
          />
        </div>

        <div>
          <label class="block text-[10px] font-bold uppercase tracking-wider text-slate-500 mb-1">
            Lote
          </label>
          <input
            v-model="filtroLote"
            type="text"
            class="w-full rounded-xl border border-slate-200 bg-white px-2.5 py-1.5 text-xs font-mono text-slate-800 focus:border-indigo-500 focus:outline-none"
            @input="alCambiarFiltro"
          />
        </div>

        <div>
          <label class="block text-[10px] font-bold uppercase tracking-wider text-slate-500 mb-1">
            No. Int
          </label>
          <input
            v-model="filtroNoInt"
            type="text"
            class="w-full rounded-xl border border-slate-200 bg-white px-2.5 py-1.5 text-xs font-mono text-slate-800 focus:border-indigo-500 focus:outline-none"
            @input="alCambiarFiltro"
          />
        </div>

        <div>
          <label class="block text-[10px] font-bold uppercase tracking-wider text-sky-700 mb-1">
            ID EK09 / EK10
          </label>
          <input
            v-model="filtroId"
            type="text"
            class="w-full rounded-xl border border-sky-200 bg-white px-2.5 py-1.5 text-xs font-mono text-slate-800 focus:border-sky-500 focus:outline-none"
            @input="alCambiarFiltro"
          />
        </div>

        <div class="col-span-2 sm:col-span-1">
          <label class="flex items-center gap-1 text-[10px] font-bold uppercase tracking-wider text-slate-500 mb-1">
            <Search :size="10" />
            Buscar
          </label>
          <input
            v-model="filtroBusqueda"
            type="text"
            class="w-full rounded-xl border border-slate-200 bg-white px-2.5 py-1.5 text-xs text-slate-800 focus:border-indigo-500 focus:outline-none"
            @input="alCambiarFiltro"
          />
        </div>
      </div>
    </div>

    <!-- Barra de paginación -->
    <div class="flex flex-wrap items-center justify-between gap-2 text-xs text-slate-500">
      <div class="flex items-center gap-2">
        <Loader2 v-if="cargando" :size="14" class="animate-spin text-indigo-600" />
        <span>
          Mostrando <strong class="text-slate-800">{{ lotes.length }}</strong> de
          <strong class="text-indigo-700">{{ totalFiltrados.toLocaleString() }}</strong> lotes
        </span>
      </div>

      <div class="flex items-center gap-1.5">
        <span class="font-mono text-[11px]">Pág {{ pagina }} / {{ totalPaginas }}</span>
        <button
          type="button"
          :disabled="pagina <= 1 || cargando"
          class="p-1.5 rounded-lg border border-slate-200 bg-white hover:bg-slate-50 disabled:opacity-40 cursor-pointer"
          @click="cambiarPagina(-1)"
        >
          <ChevronLeft :size="14" />
        </button>
        <button
          type="button"
          :disabled="pagina >= totalPaginas || cargando"
          class="p-1.5 rounded-lg border border-slate-200 bg-white hover:bg-slate-50 disabled:opacity-40 cursor-pointer"
          @click="cambiarPagina(1)"
        >
          <ChevronRight :size="14" />
        </button>
        <select
          v-model="limite"
          class="rounded-lg border border-slate-200 bg-white px-2 py-1 text-[11px] font-mono text-slate-700 cursor-pointer"
          @change="consultar(true)"
        >
          <option :value="50">50 / pág</option>
          <option :value="100">100 / pág</option>
          <option :value="200">200 / pág</option>
        </select>
      </div>
    </div>

    <!-- ====================================================== -->
    <!-- VISTA MÓVIL (< md): Tarjetas limpias EK09 vs EK10      -->
    <!-- ====================================================== -->
    <div class="md:hidden space-y-2.5">
      <div
        v-if="!cargando && lotes.length === 0"
        class="rounded-2xl border border-dashed border-slate-200 bg-slate-50 p-6 text-center text-xs text-slate-500"
      >
        No se encontraron lotes con esos filtros.
      </div>

      <article
        v-for="l in lotes"
        :key="`mob_${l.id_lote_ek}_${l.cc}`"
        class="rounded-2xl border border-slate-200 bg-white shadow-xs overflow-hidden"
      >
        <div class="flex items-center justify-between gap-2 px-3 py-2 bg-slate-50 border-b border-slate-100">
          <div class="flex items-center gap-2">
            <span class="text-[10px] font-bold uppercase text-slate-400">OBRA</span>
            <span class="px-2 py-0.5 rounded-md bg-indigo-600 text-white font-mono text-xs font-extrabold">
              {{ l.cc || '-' }}
            </span>
          </div>

          <span
            v-if="l.ek10_coincide_id"
            class="inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-emerald-50 border border-emerald-200 text-[10px] font-bold text-emerald-700"
          >
            <CheckCircle2 :size="11" />
            ID coincide
          </span>
          <span
            v-else-if="l.ek10_homologado"
            class="px-2 py-0.5 rounded-full bg-indigo-50 border border-indigo-200 text-[10px] font-bold text-indigo-700"
          >
            EK10 vinculado
          </span>
          <span
            v-else
            class="px-2 py-0.5 rounded-full bg-slate-100 border border-slate-200 text-[10px] font-semibold text-slate-500"
          >
            Solo EK09
          </span>
        </div>

        <div class="p-2.5 space-y-2">
          <!-- Bloque EK09 -->
          <div class="rounded-xl border border-sky-200/80 bg-sky-50/40 p-2 space-y-1.5">
            <div class="flex items-center justify-between">
              <span class="text-[10px] font-extrabold uppercase tracking-wider text-sky-800 bg-sky-100 px-2 py-0.5 rounded-md">
                EK09
              </span>
              <span class="inline-flex items-center gap-1 font-mono text-[11px] font-bold text-sky-800 bg-white border border-sky-200 px-2 py-0.5 rounded-md">
                <Fingerprint :size="11" />
                ID LOTE EK: {{ l.id_lote_ek }}
              </span>
            </div>

            <div class="grid grid-cols-3 gap-1.5 text-center">
              <div class="rounded-lg bg-white border border-slate-200/70 py-1 px-1">
                <span class="block text-[9px] font-bold text-slate-400">MANZANA</span>
                <span class="font-mono text-xs font-extrabold text-orange-600">{{ l.manzana || '-' }}</span>
              </div>
              <div class="rounded-lg bg-white border border-slate-200/70 py-1 px-1">
                <span class="block text-[9px] font-bold text-slate-400">LOTE</span>
                <span class="font-mono text-xs font-extrabold text-emerald-700">{{ l.lote || '-' }}</span>
              </div>
              <div class="rounded-lg bg-white border border-slate-200/70 py-1 px-1">
                <span class="block text-[9px] font-bold text-slate-400">NO. INT</span>
                <span class="font-mono text-xs font-extrabold text-purple-700">{{ l.no_int || '-' }}</span>
              </div>
            </div>

            <div class="flex items-center justify-between gap-2 bg-white rounded-lg border border-sky-200/70 px-2 py-1">
              <span class="text-[9px] font-bold text-slate-400 uppercase shrink-0">CLAVE CONSECUTIVO</span>
              <span class="font-mono text-[11px] font-bold text-sky-800 select-all truncate">
                {{ l.clave_lote || '-' }}
              </span>
            </div>
          </div>

          <!-- Bloque EK10 -->
          <div class="rounded-xl border border-indigo-200/80 bg-indigo-50/40 p-2 space-y-1.5">
            <div class="flex items-center justify-between">
              <span class="text-[10px] font-extrabold uppercase tracking-wider text-white bg-indigo-600 px-2 py-0.5 rounded-md">
                EK10
              </span>
              <span class="inline-flex items-center gap-1 font-mono text-[11px] font-bold text-indigo-800 bg-white border border-indigo-200 px-2 py-0.5 rounded-md">
                <Fingerprint :size="11" />
                ID ENK: {{ l.ek10_id_enk || '-' }}
              </span>
            </div>

            <div class="grid grid-cols-3 gap-1.5 text-center">
              <div class="rounded-lg bg-white border border-slate-200/70 py-1 px-1">
                <span class="block text-[9px] font-bold text-slate-400">MANZANA</span>
                <span class="font-mono text-xs font-extrabold text-amber-600">
                  {{ l.ek10_homologado && l.ek10_manzana !== '' ? l.ek10_manzana : '-' }}
                </span>
              </div>
              <div class="rounded-lg bg-white border border-slate-200/70 py-1 px-1">
                <span class="block text-[9px] font-bold text-slate-400">LOTE</span>
                <span class="font-mono text-xs font-extrabold text-teal-700">
                  {{ l.ek10_homologado && l.ek10_lote !== '' ? l.ek10_lote : '-' }}
                </span>
              </div>
              <div class="rounded-lg bg-white border border-slate-200/70 py-1 px-1">
                <span class="block text-[9px] font-bold text-slate-400">NO. INT</span>
                <span class="font-mono text-xs font-extrabold text-purple-700">
                  {{ l.ek10_homologado && l.ek10_no_int !== '' ? l.ek10_no_int : '-' }}
                </span>
              </div>
            </div>

            <div class="flex items-center justify-between gap-2 bg-white rounded-lg border border-indigo-200/70 px-2 py-1">
              <span class="text-[9px] font-bold text-slate-400 uppercase shrink-0">CLAVE CONSECUTIVO</span>
              <span
                class="font-mono text-[11px] font-bold select-all truncate"
                :class="l.ek10_coincide_id ? 'text-emerald-700' : 'text-indigo-800'"
              >
                {{ l.ek10_clave || '-' }}
              </span>
            </div>
          </div>
        </div>
      </article>
    </div>

    <!-- ====================================================== -->
    <!-- VISTA PC (md+): Tabla completa sin scroll horizontal   -->
    <!-- ====================================================== -->
    <div class="hidden md:block rounded-2xl border border-slate-200 bg-white overflow-hidden shadow-xs">
      <div class="overflow-y-auto max-h-[62vh]">
        <table class="w-full text-left text-[11px] border-collapse">
          <thead class="sticky top-0 z-10 bg-slate-50 border-b border-slate-200">
            <tr class="text-[10px] uppercase tracking-wider">
              <th rowspan="2" class="py-2 px-1.5 text-center font-extrabold text-slate-700 border-r border-slate-200 bg-slate-100/80">
                OBRA
              </th>
              <th colspan="5" class="py-1.5 px-1.5 text-center font-extrabold text-sky-800 bg-sky-50 border-r border-slate-200">
                EK09 (ENKONTROL 9)
              </th>
              <th colspan="5" class="py-1.5 px-1.5 text-center font-extrabold text-white bg-indigo-600 border-r border-slate-200">
                EK10 (SUITE CLOUD)
              </th>
              <th colspan="3" class="py-1.5 px-1.5 text-center font-bold text-slate-500 bg-slate-50">
                DETALLES
              </th>
            </tr>
            <tr class="text-[10px] font-bold text-slate-600 border-t border-slate-200 bg-slate-50">
              <!-- EK09 -->
              <th class="py-1.5 px-1 text-center text-orange-700">MZA</th>
              <th class="py-1.5 px-1 text-center text-emerald-700">LOTE</th>
              <th class="py-1.5 px-1 text-center text-purple-700">INT</th>
              <th class="py-1.5 px-1.5 text-center text-sky-800 bg-sky-50/70">ID LOTE EK</th>
              <th class="py-1.5 px-1.5 text-center text-sky-800 border-r border-slate-200">CLAVE CONSECUTIVO</th>
              <!-- EK10 -->
              <th class="py-1.5 px-1 text-center text-amber-700 bg-indigo-50/40">MZA</th>
              <th class="py-1.5 px-1 text-center text-teal-700 bg-indigo-50/40">LOTE</th>
              <th class="py-1.5 px-1 text-center text-purple-700 bg-indigo-50/40">INT</th>
              <th class="py-1.5 px-1.5 text-center text-indigo-800 bg-indigo-50/70">ID ENK</th>
              <th class="py-1.5 px-1.5 text-center text-indigo-800 bg-indigo-50/40 border-r border-slate-200">CLAVE CONSECUTIVO</th>
              <!-- Detalles -->
              <th class="py-1.5 px-1.5">CALLE</th>
              <th class="py-1.5 px-1.5">FRACCIONAMIENTO</th>
              <th class="py-1.5 px-1.5 text-center">MODELO</th>
            </tr>
          </thead>

          <tbody class="divide-y divide-slate-100">
            <tr v-if="!cargando && lotes.length === 0">
              <td colspan="14" class="py-8 text-center text-xs text-slate-400">
                No se encontraron lotes con esos filtros.
              </td>
            </tr>
            <tr
              v-for="l in lotes"
              :key="`pc_${l.id_lote_ek}_${l.cc}`"
              class="hover:bg-slate-50/80 transition-colors"
            >
              <td class="py-1.5 px-1.5 text-center border-r border-slate-100">
                <span class="inline-block px-1.5 py-0.5 rounded-md bg-indigo-600 text-white font-mono text-[11px] font-bold">
                  {{ l.cc || '-' }}
                </span>
              </td>

              <!-- EK09 -->
              <td class="py-1.5 px-1 text-center font-mono font-bold text-orange-700">{{ l.manzana || '-' }}</td>
              <td class="py-1.5 px-1 text-center font-mono font-bold text-emerald-700">{{ l.lote || '-' }}</td>
              <td class="py-1.5 px-1 text-center font-mono font-bold text-purple-700">{{ l.no_int || '-' }}</td>
              <td class="py-1.5 px-1 text-center font-mono bg-sky-50/40">
                <span class="inline-flex items-center px-1.5 py-0.5 rounded-md bg-sky-100 text-sky-900 font-bold text-[11px] select-all">
                  {{ l.id_lote_ek }}
                </span>
              </td>
              <td class="py-1.5 px-1.5 text-center font-mono border-r border-slate-200">
                <span class="px-1.5 py-0.5 rounded border border-sky-200 bg-sky-50/70 text-sky-900 font-semibold text-[10.5px] select-all whitespace-nowrap">
                  {{ l.clave_lote || '-' }}
                </span>
              </td>

              <!-- EK10 -->
              <td class="py-1.5 px-1 text-center font-mono font-bold text-amber-700 bg-indigo-50/20">
                {{ l.ek10_homologado && l.ek10_manzana !== '' ? l.ek10_manzana : '-' }}
              </td>
              <td class="py-1.5 px-1 text-center font-mono font-bold text-teal-700 bg-indigo-50/20">
                {{ l.ek10_homologado && l.ek10_lote !== '' ? l.ek10_lote : '-' }}
              </td>
              <td class="py-1.5 px-1 text-center font-mono font-bold text-purple-700 bg-indigo-50/20">
                {{ l.ek10_homologado && l.ek10_no_int !== '' ? l.ek10_no_int : '-' }}
              </td>
              <td class="py-1.5 px-1 text-center font-mono bg-indigo-50/40">
                <span
                  v-if="l.ek10_id_enk"
                  class="inline-flex items-center px-1.5 py-0.5 rounded-md bg-indigo-100 text-indigo-900 font-bold text-[11px] select-all"
                >
                  {{ l.ek10_id_enk }}
                </span>
                <span v-else class="text-slate-400">-</span>
              </td>
              <td class="py-1.5 px-1.5 text-center font-mono border-r border-slate-200 bg-indigo-50/20">
                <span
                  v-if="l.ek10_clave"
                  class="px-1.5 py-0.5 rounded border font-semibold text-[10.5px] select-all whitespace-nowrap"
                  :class="
                    l.ek10_coincide_id
                      ? 'border-emerald-300 bg-emerald-50 text-emerald-800'
                      : 'border-indigo-200 bg-white text-indigo-800'
                  "
                >
                  {{ l.ek10_clave }}
                </span>
                <span v-else class="text-slate-400">-</span>
              </td>

              <!-- Detalles -->
              <td class="py-1.5 px-1.5 text-slate-700 truncate max-w-[130px]" :title="l.calle">
                {{ l.calle || '-' }}
              </td>
              <td class="py-1.5 px-1.5 text-slate-500 truncate max-w-[130px]" :title="l.fraccionamiento">
                {{ l.fraccionamiento || '-' }}
              </td>
              <td class="py-1.5 px-1.5 text-center">
                <span v-if="l.modelo" class="px-1.5 py-0.5 rounded bg-slate-100 text-slate-700 font-semibold text-[10px]">
                  {{ l.modelo }}
                </span>
                <span v-else class="text-slate-400">-</span>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>
  </div>
</template>
