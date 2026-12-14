<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { CheckCircle2, Eraser, Layers, Loader2, Play, RefreshCw, Tag, XCircle } from 'lucide-vue-next'
import {
  asignarClasificadoresAryve,
  fetchClasificadoresPuesto,
  subscribeCrearAryve,
  type ClasificadoresPlantilla,
} from '../api'
import { useUsuariosStore } from '../store'

const store = useUsuariosStore()

const loadingPlantilla = ref(false)
const loadError = ref('')
const plantilla = ref<ClasificadoresPlantilla | null>(null)
const status = ref<'idle' | 'running' | 'done' | 'error'>('idle')
const errorText = ref('')
let loadSeq = 0

const user = computed(() => store.selectedUsuario)
const puestoActual = computed(() => (user.value?.posicion || '').trim().toUpperCase())
const idAryveActual = computed(() => (user.value?.id_aryve || '').trim())

async function cargarPlantilla(forzar = false) {
  const seq = ++loadSeq
  if (!puestoActual.value) {
    plantilla.value = null
    loadError.value = ''
    loadingPlantilla.value = false
    return
  }
  loadingPlantilla.value = true
  loadError.value = ''
  try {
    const data = await fetchClasificadoresPuesto(puestoActual.value, forzar, 12000)
    if (seq !== loadSeq) return
    plantilla.value = data
  } catch (err) {
    if (seq !== loadSeq) return
    plantilla.value = null
    loadError.value = err instanceof Error ? err.message : 'No se pudieron cargar los clasificadores.'
  } finally {
    if (seq === loadSeq) {
      loadingPlantilla.value = false
    }
  }
}

watch(puestoActual, () => {
  status.value = 'idle'
  errorText.value = ''
  cargarPlantilla(false)
}, { immediate: true })

function limpiarEstado() {
  status.value = 'idle'
  errorText.value = ''
}

async function iniciarAsignacion() {
  if (!idAryveActual.value || !puestoActual.value || status.value === 'running') return
  status.value = 'running'
  errorText.value = ''
  try {
    const { job_id } = await asignarClasificadoresAryve(idAryveActual.value, puestoActual.value)
    await new Promise<void>((resolve, reject) => {
      subscribeCrearAryve(
        job_id,
        (data) => {
          if (data.status === 'done') {
            status.value = 'done'
            resolve()
          } else if (data.status === 'error') {
            status.value = 'error'
            errorText.value = data.error || data.message || 'Error asignando clasificadores'
            reject(new Error(errorText.value))
          }
        },
        () => {
          status.value = 'error'
          errorText.value = 'Se perdió la conexión SSE.'
          reject(new Error(errorText.value))
        },
      )
    })
  } catch (err) {
    status.value = 'error'
    errorText.value = err instanceof Error ? err.message : 'Error asignando clasificadores'
  }
}
</script>

<template>
  <section class="rounded-2xl border border-slate-200 bg-white shadow-sm p-4 space-y-3">
    <!-- Encabezado compacto -->
    <div class="flex items-center justify-between gap-2">
      <div class="flex items-center gap-2.5 min-w-0" data-mc-hide>
        <div class="w-8 h-8 rounded-full bg-indigo-50 border border-indigo-100 text-indigo-600 flex items-center justify-center shrink-0">
          <Tag :size="15" />
        </div>
        <h3 class="text-xs sm:text-sm font-extrabold tracking-tight text-slate-900 uppercase">
          CLASIFICADORES
        </h3>
      </div>

      <span class="inline-flex items-center gap-1.5 rounded-full border border-indigo-200 bg-indigo-50/70 px-2.5 py-0.5 text-[11px] font-bold text-indigo-700 shrink-0">
        <Layers :size="12" />
        {{ plantilla?.total ?? 0 }} asignados
      </span>
    </div>

    <!-- Puesto y resumen -->
    <div class="rounded-xl border border-slate-200/80 bg-slate-50/50 p-3 space-y-1.5">
      <div class="flex items-center justify-between gap-2">
        <div class="min-w-0">
          <span class="block text-[10px] font-bold uppercase tracking-wider text-slate-400">
            PUESTO ASIGNADO
          </span>
          <p class="text-xs sm:text-sm font-extrabold text-slate-900 truncate mt-0.5">
            {{ puestoActual || 'Selecciona un usuario en el buscador' }}
          </p>
        </div>

        <span
          v-if="plantilla?.area || user?.area"
          class="text-[11px] font-bold text-emerald-700 shrink-0"
        >
          ✓ {{ plantilla?.area || user?.area }}
        </span>
      </div>

      <div v-if="loadingPlantilla" class="text-[11px] text-slate-400 flex items-center gap-1.5">
        <Loader2 :size="12" class="animate-spin" />
        Cargando clasificadores...
      </div>

      <div v-else-if="loadError" class="flex items-center justify-between gap-2 text-[11px] text-rose-600">
        <span class="truncate" :title="loadError">{{ loadError }}</span>
        <button
          type="button"
          class="shrink-0 font-bold underline hover:text-rose-700 cursor-pointer"
          @click="cargarPlantilla(false)"
        >
          Reintentar
        </button>
      </div>

      <p v-else-if="plantilla && plantilla.total > 0" class="text-[11px] font-medium text-slate-500">
        {{ plantilla.total }} clasificadores asignados al puesto.
      </p>

      <p v-else-if="puestoActual" class="text-[11px] text-slate-400">
        Sin clasificadores registrados para este puesto.
      </p>
    </div>

    <!-- Barra inferior: indicador silencioso + botones -->
    <div class="flex flex-wrap items-center justify-between gap-2 pt-0.5">
      <!-- Indicador discreto -->
      <div class="flex items-center gap-2 min-w-0">
        <span
          class="inline-flex items-center gap-1.5 text-xs font-semibold"
          :class="
            status === 'done'
              ? 'text-emerald-600'
              : status === 'error'
                ? 'text-rose-600'
                : status === 'running'
                  ? 'text-indigo-600'
                  : 'text-slate-400'
          "
          :title="errorText || undefined"
        >
          <Loader2 v-if="status === 'running'" :size="15" class="animate-spin shrink-0" />
          <CheckCircle2 v-else-if="status === 'done'" :size="15" class="shrink-0" />
          <XCircle v-else-if="status === 'error'" :size="15" class="shrink-0" />
          <span
            v-else
            class="w-2.5 h-2.5 rounded-full bg-slate-300 inline-block shrink-0"
          />

          <span v-if="status === 'running'" class="truncate">Asignando en Aryve...</span>
          <span v-else-if="status === 'done'" class="truncate">Listo en #{{ idAryveActual }}</span>
          <span v-else-if="status === 'error'" class="truncate max-w-[200px]">{{ errorText }}</span>
          <span v-else class="truncate text-[11px]">
            {{ idAryveActual ? `Usuario #${idAryveActual}` : 'Sin ID Aryve' }}
          </span>
        </span>
      </div>

      <!-- Botones -->
      <div class="flex items-center gap-2">
        <button
          type="button"
          :disabled="loadingPlantilla || !puestoActual"
          class="inline-flex items-center gap-1.5 rounded-xl border border-slate-200 bg-white hover:bg-slate-50 disabled:opacity-50 px-3 py-1.5 text-xs font-semibold text-indigo-700 cursor-pointer"
          @click="cargarPlantilla(true)"
        >
          <RefreshCw :size="13" :class="loadingPlantilla ? 'animate-spin' : ''" />
          Actualizar
        </button>

        <button
          type="button"
          class="inline-flex items-center gap-1.5 rounded-xl border border-slate-200 bg-white hover:bg-slate-50 px-3 py-1.5 text-xs font-semibold text-slate-600 cursor-pointer"
          @click="limpiarEstado"
        >
          <Eraser :size="13" />
          Borrar
        </button>

        <button
          type="button"
          :disabled="status === 'running' || !idAryveActual || !puestoActual || !(plantilla?.total)"
          class="inline-flex items-center gap-1.5 rounded-xl bg-gradient-to-r from-indigo-600 to-blue-600 hover:from-indigo-500 hover:to-blue-500 disabled:opacity-50 px-4 py-1.5 text-xs font-bold text-white shadow-xs cursor-pointer"
          @click="iniciarAsignacion"
        >
          <Play :size="12" fill="currentColor" />
          Iniciar
        </button>
      </div>
    </div>
  </section>
</template>
