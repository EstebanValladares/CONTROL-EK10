<script setup lang="ts">
import { onMounted, ref } from 'vue'
import {
  Building2,
  Calendar,
  ChevronLeft,
  Eraser,
  ExternalLink,
  FileText,
  History,
  Loader2,
  RefreshCw,
} from 'lucide-vue-next'
import {
  fetchEscalatoriaDetalle,
  fetchEscalatoriasResumen,
  fetchEscalatoriasTabla,
  syncEscalatoriasEnkontrol,
  type EscalatoriaDetalle,
  type EscalatoriaGrupoOC,
  type EscalatoriaResumen,
} from '../api'

const resumen = ref<EscalatoriaResumen | null>(null)
const grupos = ref<EscalatoriaGrupoOC[]>([])
const totalInsumos = ref(0)
const cargando = ref(false)
const sincronizando = ref(false)
const errorMsg = ref('')

// Solo 2 buscadores simples: Obra y Folio OC
const filtroObra = ref('')
const filtroFolioOc = ref('')
const verHistorico = ref(false)

// Vista simple de detalle al hacer clic en "Ver detalle"
const detalleActivo = ref<EscalatoriaDetalle | null>(null)
const cargandoDetalle = ref(false)

let debounceTimer: ReturnType<typeof setTimeout> | null = null

function fmtPrecio(val: number | null | undefined): string {
  if (val === null || val === undefined || Number.isNaN(val)) return '—'
  return '$ ' + Number(val).toLocaleString('es-MX', { minimumFractionDigits: 2, maximumFractionDigits: 2 })
}

function fmtFecha(raw: string | null | undefined): string {
  if (!raw) return 'Sin fecha'
  return String(raw).split('T')[0].split(' ')[0]
}

async function cargarResumen() {
  try {
    resumen.value = await fetchEscalatoriasResumen()
  } catch {
    // Silencioso si aún no está disponible
  }
}

async function buscar() {
  cargando.value = true
  errorMsg.value = ''
  try {
    const res = await fetchEscalatoriasTabla({
      obra: filtroObra.value,
      folio_oc: filtroFolioOc.value,
      ver_todo: verHistorico.value,
    })
    grupos.value = res.grupos_oc || []
    totalInsumos.value = res.total || 0
  } catch (err) {
    errorMsg.value = err instanceof Error ? err.message : 'No se pudo consultar escalatorias'
  } finally {
    cargando.value = false
  }
}

function onInputCambio() {
  if (debounceTimer) clearTimeout(debounceTimer)
  debounceTimer = setTimeout(() => {
    buscar()
  }, 260)
}

function limpiar() {
  filtroObra.value = ''
  filtroFolioOc.value = ''
  verHistorico.value = false
  detalleActivo.value = null
  buscar()
}

async function sincronizar() {
  sincronizando.value = true
  errorMsg.value = ''
  try {
    const res = await syncEscalatoriasEnkontrol()
    if (!res.ok) {
      errorMsg.value = res.mensaje || 'No se pudo sincronizar'
    } else {
      await Promise.all([cargarResumen(), buscar()])
    }
  } catch (err) {
    errorMsg.value = err instanceof Error ? err.message : 'Error al sincronizar'
  } finally {
    sincronizando.value = false
  }
}

async function abrirDetalle(idEsc: number) {
  if (!idEsc) return
  cargandoDetalle.value = true
  errorMsg.value = ''
  try {
    detalleActivo.value = await fetchEscalatoriaDetalle(idEsc)
  } catch (err) {
    errorMsg.value = err instanceof Error ? err.message : 'No se pudo cargar el detalle'
  } finally {
    cargandoDetalle.value = false
  }
}

onMounted(() => {
  cargarResumen()
  buscar()
})
</script>

<template>
  <div class="space-y-4">
    <!-- Vista de Detalle simple (cuando el usuario abre una clave) -->
    <template v-if="detalleActivo">
      <div class="flex flex-wrap items-center justify-between gap-2 pb-2 border-b border-slate-100">
        <button
          type="button"
          class="inline-flex items-center gap-1.5 rounded-xl border border-slate-200 bg-white hover:bg-slate-50 px-3 py-1.5 text-xs font-bold text-slate-700 cursor-pointer"
          @click="detalleActivo = null"
        >
          <ChevronLeft :size="15" />
          Volver a resultados
        </button>

        <div class="flex items-center gap-2 text-xs">
          <span
            class="px-2.5 py-0.5 rounded-full font-bold border"
            :class="
              detalleActivo.es_mes_cerrado
                ? 'bg-amber-50 text-amber-700 border-amber-200'
                : 'bg-emerald-50 text-emerald-700 border-emerald-200'
            "
          >
            {{ detalleActivo.motivo_cierre }}
          </span>
        </div>
      </div>

      <div class="rounded-2xl border border-slate-200 bg-slate-50/70 p-3.5 space-y-1">
        <p class="text-sm font-extrabold text-slate-900">{{ detalleActivo.clave }}</p>
        <p class="text-xs text-slate-600">{{ detalleActivo.nombre || 'Sin descripción' }}</p>
        <p class="text-[11px] text-slate-400">
          Autorizada: {{ fmtFecha(detalleActivo.fecha_autorizacion) }}
          <span v-if="detalleActivo.creado_por"> · {{ detalleActivo.creado_por }}</span>
        </p>
      </div>

      <div v-if="detalleActivo.obras?.length" class="space-y-1.5">
        <p class="text-[11px] font-bold uppercase tracking-wider text-slate-400">
          Obras vinculadas ({{ detalleActivo.obras.length }})
        </p>
        <div class="flex flex-wrap gap-1.5">
          <span
            v-for="(o, idx) in detalleActivo.obras"
            :key="idx"
            class="text-[11px] font-semibold px-2.5 py-1 rounded-lg bg-indigo-50 text-indigo-700 border border-indigo-100"
          >
            {{ o.centro_costo || o.obra }}
          </span>
        </div>
      </div>

      <div class="space-y-1.5">
        <p class="text-[11px] font-bold uppercase tracking-wider text-slate-400">
          Insumos autorizados ({{ detalleActivo.insumos?.length ?? 0 }})
        </p>
        <div class="rounded-xl border border-slate-200 overflow-x-auto">
          <table class="w-full text-left text-xs">
            <thead class="bg-slate-50 text-[10px] uppercase tracking-wider text-slate-500 border-b border-slate-200">
              <tr>
                <th class="py-2 px-3">Código</th>
                <th class="py-2 px-3">Material / Insumo</th>
                <th class="py-2 px-3 text-right">Presupuesto</th>
                <th class="py-2 px-3 text-right">Autorizado</th>
              </tr>
            </thead>
            <tbody class="divide-y divide-slate-100">
              <tr v-for="(ins, idx) in detalleActivo.insumos" :key="idx" class="hover:bg-slate-50/70">
                <td class="py-2 px-3 font-mono font-semibold text-indigo-700 whitespace-nowrap">{{ ins.clave }}</td>
                <td class="py-2 px-3 text-slate-800">{{ ins.nombre }}</td>
                <td class="py-2 px-3 text-right font-mono text-slate-500 whitespace-nowrap">
                  {{ fmtPrecio(ins.precio_ppto || null) }}
                </td>
                <td class="py-2 px-3 text-right font-mono font-bold text-amber-700 whitespace-nowrap">
                  {{ fmtPrecio(ins.precio) }}
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>
    </template>

    <!-- Vista principal limpia: Solo Obra + Folio OC -->
    <template v-else>
      <!-- Barra compacta de estado y acciones -->
      <div class="flex flex-wrap items-center justify-between gap-2">
        <div class="flex flex-wrap items-center gap-2 text-xs text-slate-500">
          <span
            v-if="resumen"
            class="inline-flex items-center gap-1.5 rounded-full bg-amber-50 border border-amber-200 px-2.5 py-0.5 text-[11px] font-bold text-amber-800"
          >
            {{ resumen.total_escalatorias }} claves · {{ resumen.obras_vinculadas }} obras
          </span>
          <span v-if="resumen?.ultima_sincronizacion" class="text-[11px] text-slate-400">
            Sync: {{ resumen.ultima_sincronizacion }}
          </span>
        </div>

        <div class="flex items-center gap-2">
          <button
            type="button"
            :disabled="sincronizando"
            class="inline-flex items-center gap-1.5 rounded-xl border border-amber-200 bg-amber-50 hover:bg-amber-100 disabled:opacity-50 px-3 py-1.5 text-xs font-bold text-amber-800 cursor-pointer"
            @click="sincronizar"
          >
            <RefreshCw :size="13" :class="sincronizando ? 'animate-spin' : ''" />
            {{ sincronizando ? 'Sincronizando...' : 'Sincronizar' }}
          </button>
          <button
            type="button"
            class="inline-flex items-center gap-1.5 rounded-xl border border-slate-200 bg-white hover:bg-slate-50 px-3 py-1.5 text-xs font-semibold text-slate-600 cursor-pointer"
            @click="limpiar"
          >
            <Eraser :size="13" />
            Limpiar
          </button>
        </div>
      </div>

      <!-- Solo 2 filtros claros: Obra y Folio OC + Histórico -->
      <div class="grid grid-cols-1 sm:grid-cols-12 gap-2.5 items-end rounded-2xl border border-slate-200 bg-slate-50/70 p-3">
        <div class="sm:col-span-5">
          <label class="flex items-center gap-1.5 text-[10px] font-bold uppercase tracking-wider text-slate-500 mb-1">
            <Building2 :size="12" class="text-indigo-600" />
            Obra / CC
          </label>
          <input
            v-model="filtroObra"
            type="text"
            placeholder="Ej. KA8, KBP, AUU, AT0..."
            class="w-full rounded-xl border border-slate-200 bg-white px-3 py-2 text-xs sm:text-sm text-slate-800 placeholder-slate-400 focus:border-indigo-500 focus:outline-none"
            @input="onInputCambio"
          />
        </div>

        <div class="sm:col-span-4">
          <label class="flex items-center gap-1.5 text-[10px] font-bold uppercase tracking-wider text-slate-500 mb-1">
            <FileText :size="12" class="text-sky-600" />
            Folio OC / Clave
          </label>
          <input
            v-model="filtroFolioOc"
            type="text"
            placeholder="Ej. KBP-000003, 93..."
            class="w-full rounded-xl border border-slate-200 bg-white px-3 py-2 text-xs sm:text-sm text-slate-800 placeholder-slate-400 focus:border-indigo-500 focus:outline-none"
            @input="onInputCambio"
          />
        </div>

        <div class="sm:col-span-3">
          <label
            class="flex items-center gap-2 rounded-xl border px-3 py-2 text-xs font-bold cursor-pointer select-none transition-colors"
            :class="
              verHistorico
                ? 'border-amber-300 bg-amber-50 text-amber-800'
                : 'border-slate-200 bg-white text-slate-600'
            "
          >
            <input
              v-model="verHistorico"
              type="checkbox"
              class="accent-amber-600"
              @change="buscar"
            />
            <History :size="13" />
            <span>Ver histórico</span>
          </label>
        </div>
      </div>

      <p v-if="errorMsg" class="rounded-xl border border-rose-200 bg-rose-50 px-3 py-2 text-xs font-medium text-rose-700">
        {{ errorMsg }}
      </p>

      <!-- Estado de carga o conteo -->
      <div class="flex items-center justify-between text-xs text-slate-500">
        <span v-if="cargando || cargandoDetalle" class="inline-flex items-center gap-1.5 font-semibold text-indigo-600">
          <Loader2 :size="14" class="animate-spin" />
          Consultando escalatorias...
        </span>
        <span v-else>
          Mostrando <strong class="text-slate-800">{{ totalInsumos }}</strong> insumos en
          <strong class="text-slate-800">{{ grupos.length }}</strong> tarjetas
        </span>
      </div>

      <!-- Sin resultados -->
      <div
        v-if="!cargando && grupos.length === 0"
        class="rounded-2xl border border-dashed border-slate-200 bg-slate-50/60 p-6 text-center text-xs text-slate-500"
      >
        No se encontraron escalatorias para esos filtros. Prueba con otra obra (ej. <code class="font-mono">AUU</code>, <code class="font-mono">AT0</code>) o activa <strong>Ver histórico</strong>.
      </div>

      <!-- Tarjetas por OC / Escalatoria -->
      <div v-else class="space-y-3">
        <article
          v-for="grupo in grupos"
          :key="`${grupo.orden_compra}_${grupo.id_escalatoria}`"
          class="rounded-2xl border border-slate-200 bg-white shadow-xs overflow-hidden"
        >
          <!-- Cabecera de tarjeta -->
          <div class="flex flex-wrap items-center justify-between gap-2 px-4 py-2.5 bg-slate-50/80 border-b border-slate-100">
            <div class="flex flex-wrap items-center gap-2 min-w-0">
              <span class="text-xs sm:text-sm font-extrabold text-sky-700 truncate">
                {{ grupo.orden_compra }}
              </span>
              <span class="text-[11px] font-bold px-2 py-0.5 rounded-lg bg-indigo-50 text-indigo-700 border border-indigo-100">
                Obra: {{ grupo.obra }}
              </span>
              <span
                class="inline-flex items-center gap-1 text-[11px] font-bold px-2 py-0.5 rounded-lg border"
                :class="
                  grupo.es_mes_cerrado
                    ? 'bg-rose-50 text-rose-700 border-rose-200'
                    : 'bg-emerald-50 text-emerald-700 border-emerald-200'
                "
                :title="grupo.motivo_cierre"
              >
                <Calendar :size="11" />
                {{ grupo.es_mes_cerrado ? 'Mes cerrado' : 'Vigente' }}
                <span v-if="grupo.fecha_autorizacion" class="font-mono text-[10px] opacity-80">
                  · {{ fmtFecha(grupo.fecha_autorizacion) }}
                </span>
              </span>
            </div>

            <button
              v-if="grupo.id_escalatoria"
              type="button"
              class="inline-flex items-center gap-1 rounded-lg border border-slate-200 bg-white hover:bg-slate-50 px-2.5 py-1 text-[11px] font-bold text-slate-700 cursor-pointer"
              @click="abrirDetalle(grupo.id_escalatoria)"
            >
              Ver detalle
              <ExternalLink :size="11" />
            </button>
          </div>

          <!-- Tabla clara de precios -->
          <div class="overflow-x-auto">
            <table class="w-full text-left text-xs">
              <thead class="text-[10px] uppercase tracking-wider text-slate-400 border-b border-slate-100">
                <tr>
                  <th class="py-2 px-3">Código</th>
                  <th class="py-2 px-3">Insumo</th>
                  <th class="py-2 px-3 text-right">Original</th>
                  <th class="py-2 px-3 text-right">Escalatoria 1</th>
                  <th class="py-2 px-3 text-right">Escalatoria 2</th>
                </tr>
              </thead>
              <tbody class="divide-y divide-slate-100">
                <tr v-for="ins in grupo.insumos" :key="ins.id" class="hover:bg-slate-50/60">
                  <td class="py-2 px-3 font-mono font-bold text-sky-700 whitespace-nowrap">
                    {{ ins.codigo }}
                  </td>
                  <td class="py-2 px-3 font-medium text-slate-800">
                    {{ ins.nombre }}
                  </td>
                  <td class="py-2 px-3 text-right font-mono text-slate-500 whitespace-nowrap">
                    {{ fmtPrecio(ins.original) }}
                  </td>
                  <td class="py-2 px-3 text-right font-mono whitespace-nowrap">
                    <span class="inline-block rounded-lg bg-amber-50 border border-amber-200 px-2 py-0.5 font-bold text-amber-800">
                      {{ fmtPrecio(ins.escalatoria_1) }}
                    </span>
                  </td>
                  <td class="py-2 px-3 text-right font-mono font-bold text-emerald-700 whitespace-nowrap">
                    {{ fmtPrecio(ins.escalatoria_2) }}
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
        </article>
      </div>
    </template>
  </div>
</template>
