<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import {
  AlertCircle,
  CalendarClock,
  Check,
  Clock,
  ExternalLink,
  Loader2,
  Play,
  Plus,
  Search,
  Square,
  Trash2,
  X,
} from 'lucide-vue-next'
import {
  detenerProgramacionAhora,
  ejecutarProgramacionAhora,
  fetchProgramacionPptoKontrol,
  guardarProgramacionPptoKontrol,
  type EstadoObraProgramada,
  type ObraKontrol,
  type ObraProgramada,
  type ProgramacionPptoKontrol,
} from '../api'

const props = defineProps<{
  obrasCatalogo: ObraKontrol[]
  loadingObras: boolean
}>()

const emit = defineEmits<{
  (e: 'ver-historial', clave: string): void
  (e: 'ejecucion-completada'): void
  (e: 'estado-actualizado', info: { activo: boolean; enCurso: boolean; totalObras: number }): void
}>()

const DIAS_SEMANA = [
  { idx: 0, corto: 'L', nombre: 'Lunes' },
  { idx: 1, corto: 'M', nombre: 'Martes' },
  { idx: 2, corto: 'M', nombre: 'Miércoles' },
  { idx: 3, corto: 'J', nombre: 'Jueves' },
  { idx: 4, corto: 'V', nombre: 'Viernes' },
  { idx: 5, corto: 'S', nombre: 'Sábado' },
  { idx: 6, corto: 'D', nombre: 'Domingo' },
]

const HORAS_RAPIDAS = ['08:00', '09:00', '13:00', '18:00', '21:00']
const bloquearPeticionesAryve = true

const cargando = ref(true)
const guardando = ref(false)
const guardadoReciente = ref(false)
const accionando = ref(false)
const errorMsg = ref('')

const activo = ref(false)
const obrasSeleccionadas = ref<ObraProgramada[]>([])
const horas = ref<string[]>(['09:00', '18:00'])
const dias = ref<number[]>([0, 1, 2, 3, 4])
const estadoObras = ref<Record<string, EstadoObraProgramada>>({})
const ejecucion = ref<ProgramacionPptoKontrol['ejecucion']>({
  en_curso: false,
  origen: '',
  iniciada_en: '',
  terminada_en: '',
  hora_objetivo: '',
  total: 0,
  completadas: 0,
  errores: 0,
  obra_actual: null,
})
const horaServidor = ref('')
const proximaEjecucion = ref<ProgramacionPptoKontrol['proxima_ejecucion']>(null)

const busquedaCatalogo = ref('')
const nuevaHora = ref('09:00')
const soloMarcadasCatalogo = ref(false)

let saveTimer: number | null = null
let savedBadgeTimer: number | null = null
let pollTimer: number | null = null
let estabaEnCurso = false

const clavesSeleccionadasSet = computed(() => {
  const s = new Set<string>()
  for (const o of obrasSeleccionadas.value) s.add(o.clave.toUpperCase())
  return s
})

const obrasCatalogoFiltradas = computed(() => {
  const q = busquedaCatalogo.value.trim().toLowerCase()
  const base = soloMarcadasCatalogo.value
    ? props.obrasCatalogo.filter((o) => clavesSeleccionadasSet.value.has(o.clave.toUpperCase()))
    : props.obrasCatalogo
  if (!q) return base
  return base.filter(
    (o) => o.clave.toLowerCase().includes(q) || (o.nombre || '').toLowerCase().includes(q),
  )
})

const conteoEstados = computed(() => {
  let completadas = 0
  let errores = 0
  let escaneando = 0
  for (const o of obrasSeleccionadas.value) {
    const st = estadoObras.value[o.clave]?.estado
    if (st === 'completado') completadas += 1
    else if (st === 'error') errores += 1
    else if (st === 'escaneando') escaneando += 1
  }
  return { completadas, errores, escaneando, total: obrasSeleccionadas.value.length }
})

const progresoGlobal = computed(() => {
  const total = obrasSeleccionadas.value.length
  if (!total) return 0
  let suma = 0
  for (const o of obrasSeleccionadas.value) {
    const st = estadoObras.value[o.clave]
    if (!st) continue
    if (st.estado === 'completado' || st.estado === 'error') suma += 100
    else if (st.estado === 'escaneando') suma += Math.min(99, Math.max(5, st.progreso || 10))
  }
  return Math.round(suma / total)
})

function aplicarRespuesta(data: ProgramacionPptoKontrol, sincronizarConfig = true) {
  if (sincronizarConfig) {
    activo.value = Boolean(data.activo)
    obrasSeleccionadas.value = data.obras || []
    horas.value = data.horas || []
    dias.value = data.dias || []
  }
  estadoObras.value = data.estado_obras || {}
  ejecucion.value = data.ejecucion
  horaServidor.value = data.hora_servidor || ''
  proximaEjecucion.value = data.proxima_ejecucion ?? null

  const ahoraEnCurso = Boolean(data.ejecucion?.en_curso)
  if (estabaEnCurso && !ahoraEnCurso) {
    emit('ejecucion-completada')
  }
  estabaEnCurso = ahoraEnCurso

  emit('estado-actualizado', {
    activo: activo.value,
    enCurso: ahoraEnCurso,
    totalObras: obrasSeleccionadas.value.length,
  })
}

async function cargarProgramacion(sincronizarConfig = true) {
  try {
    const data = await fetchProgramacionPptoKontrol()
    aplicarRespuesta(data, sincronizarConfig)
    errorMsg.value = ''
  } catch (err) {
    errorMsg.value = err instanceof Error ? err.message : 'No se pudo cargar la programación.'
  } finally {
    cargando.value = false
    programarSiguientePoll()
  }
}

function programarSiguientePoll() {
  if (pollTimer !== null) {
    window.clearTimeout(pollTimer)
    pollTimer = null
  }
  const intervalo = ejecucion.value.en_curso ? 1500 : 15000
  pollTimer = window.setTimeout(() => {
    void cargarProgramacion(!guardando.value && saveTimer === null)
  }, intervalo)
}

function agendarGuardado(inmediato = false) {
  if (saveTimer !== null) {
    window.clearTimeout(saveTimer)
    saveTimer = null
  }
  const ejecutarGuardado = async () => {
    saveTimer = null
    guardando.value = true
    errorMsg.value = ''
    try {
      const res = await guardarProgramacionPptoKontrol({
        activo: activo.value,
        obras: obrasSeleccionadas.value,
        horas: horas.value,
        dias: dias.value,
      })
      aplicarRespuesta(res, false)
      guardadoReciente.value = true
      if (savedBadgeTimer !== null) window.clearTimeout(savedBadgeTimer)
      savedBadgeTimer = window.setTimeout(() => {
        guardadoReciente.value = false
      }, 2200)
    } catch (err) {
      errorMsg.value = err instanceof Error ? err.message : 'No se pudo guardar la programación.'
    } finally {
      guardando.value = false
    }
  }
  if (inmediato) {
    void ejecutarGuardado()
  } else {
    saveTimer = window.setTimeout(() => {
      void ejecutarGuardado()
    }, 350)
  }
}

function toggleActivo() {
  if (bloquearPeticionesAryve) return
  activo.value = !activo.value
  agendarGuardado(true)
}

function toggleObra(obra: ObraKontrol) {
  if (ejecucion.value.en_curso) return
  const clave = obra.clave.trim().toUpperCase()
  const idx = obrasSeleccionadas.value.findIndex((o) => o.clave.toUpperCase() === clave)
  if (idx >= 0) {
    obrasSeleccionadas.value.splice(idx, 1)
  } else {
    obrasSeleccionadas.value.push({
      clave,
      nombre: obra.nombre || '',
      id_obra: obra.id_obra,
    })
    if (!estadoObras.value[clave]) {
      estadoObras.value[clave] = { estado: 'pendiente', progreso: 0, mensaje: 'En espera' }
    }
  }
  agendarGuardado()
}

function quitarObra(clave: string) {
  if (ejecucion.value.en_curso) return
  const c = clave.toUpperCase()
  obrasSeleccionadas.value = obrasSeleccionadas.value.filter((o) => o.clave.toUpperCase() !== c)
  agendarGuardado()
}

function limpiarSeleccion() {
  if (ejecucion.value.en_curso || obrasSeleccionadas.value.length === 0) return
  obrasSeleccionadas.value = []
  agendarGuardado(true)
}

function agregarHora(valor?: string) {
  const h = (valor ?? nuevaHora.value ?? '').trim()
  if (!/^\d{2}:\d{2}$/.test(h)) return
  if (horas.value.includes(h)) {
    // Si vino de chip rápido y ya estaba, lo quitamos (toggle cómodo)
    if (valor) {
      horas.value = horas.value.filter((x) => x !== h)
      agendarGuardado()
    }
    return
  }
  horas.value = [...horas.value, h].sort()
  agendarGuardado()
}

function quitarHora(h: string) {
  horas.value = horas.value.filter((x) => x !== h)
  agendarGuardado()
}

function toggleDia(idx: number) {
  if (dias.value.includes(idx)) {
    if (dias.value.length <= 1) return
    dias.value = dias.value.filter((d) => d !== idx)
  } else {
    dias.value = [...dias.value, idx].sort((a, b) => a - b)
  }
  agendarGuardado()
}

function setDiasPreset(preset: 'lv' | 'todos') {
  dias.value = preset === 'lv' ? [0, 1, 2, 3, 4] : [0, 1, 2, 3, 4, 5, 6]
  agendarGuardado()
}

async function lanzarAhora() {
  if (bloquearPeticionesAryve) return
  if (accionando.value || obrasSeleccionadas.value.length === 0) return
  accionando.value = true
  errorMsg.value = ''
  try {
    // Guardar cambios pendientes antes de lanzar
    if (saveTimer !== null) {
      window.clearTimeout(saveTimer)
      saveTimer = null
      await guardarProgramacionPptoKontrol({
        activo: activo.value,
        obras: obrasSeleccionadas.value,
        horas: horas.value,
        dias: dias.value,
      })
    }
    const res = await ejecutarProgramacionAhora()
    aplicarRespuesta(res, false)
    programarSiguientePoll()
  } catch (err) {
    errorMsg.value = err instanceof Error ? err.message : 'No se pudo iniciar el escaneo programado.'
  } finally {
    accionando.value = false
  }
}

async function detenerAhora() {
  if (accionando.value) return
  accionando.value = true
  try {
    const res = await detenerProgramacionAhora()
    aplicarRespuesta(res, false)
  } catch (err) {
    errorMsg.value = err instanceof Error ? err.message : 'No se pudo detener el escaneo.'
  } finally {
    accionando.value = false
  }
}

function estadoDe(clave: string): EstadoObraProgramada {
  return estadoObras.value[clave.toUpperCase()] || { estado: 'pendiente', progreso: 0, mensaje: 'En espera' }
}

watch(
  () => ejecucion.value.en_curso,
  () => {
    programarSiguientePoll()
  },
)

onMounted(() => {
  void cargarProgramacion(true)
})

onBeforeUnmount(() => {
  if (pollTimer !== null) window.clearTimeout(pollTimer)
  if (saveTimer !== null) window.clearTimeout(saveTimer)
  if (savedBadgeTimer !== null) window.clearTimeout(savedBadgeTimer)
})
</script>

<template>
  <div class="mx-auto max-w-[96rem] w-full space-y-4">
    <!-- Banner superior de estado y controles -->
    <div class="relative overflow-hidden rounded-2xl bg-white border border-slate-200/80 shadow-sm">
      <div class="px-4 sm:px-5 py-4 flex flex-wrap items-center justify-between gap-4">
        <div class="flex items-start sm:items-center gap-3.5 min-w-0">
          <div
            class="h-11 w-11 rounded-2xl flex items-center justify-center shrink-0 transition-colors"
            :class="
              ejecucion.en_curso
                ? 'bg-amber-50 text-amber-600 border border-amber-200/80'
                : activo
                  ? 'bg-emerald-50 text-emerald-600 border border-emerald-200/80'
                  : 'bg-slate-100 text-slate-500 border border-slate-200/80'
            "
          >
            <Loader2 v-if="ejecucion.en_curso" :size="20" class="animate-spin" />
            <CalendarClock v-else :size="20" />
          </div>

          <div class="min-w-0">
            <div class="flex flex-wrap items-center gap-2">
              <h2 class="text-base sm:text-lg font-bold text-slate-900 tracking-tight">
                Programación de Escaneos
              </h2>
              <span
                v-if="ejecucion.en_curso"
                class="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-[11px] font-semibold bg-amber-50 text-amber-700 border border-amber-200/70"
              >
                <span class="relative flex h-2 w-2">
                  <span class="animate-ping absolute inline-flex h-full w-full rounded-full bg-amber-400 opacity-75" />
                  <span class="relative inline-flex rounded-full h-2 w-2 bg-amber-500" />
                </span>
                Escaneando {{ ejecucion.obra_actual || '...' }}
              </span>
              <span
                v-else-if="activo && proximaEjecucion"
                class="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-[11px] font-semibold bg-emerald-50 text-emerald-700 border border-emerald-200/70"
              >
                <span class="h-1.5 w-1.5 rounded-full bg-emerald-500" />
                Activa
              </span>
              <span
                v-else
                class="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-[11px] font-semibold bg-slate-100 text-slate-500"
              >
                <span class="h-1.5 w-1.5 rounded-full bg-slate-400" />
                Pausada
              </span>

              <span
                v-if="guardando"
                class="inline-flex items-center gap-1 text-[11px] font-medium text-slate-400"
              >
                <Loader2 :size="11" class="animate-spin" />
                Guardando...
              </span>
              <span
                v-else-if="guardadoReciente"
                class="inline-flex items-center gap-1 text-[11px] font-medium text-emerald-600"
              >
                <Check :size="12" />
                Guardado
              </span>
            </div>

            <p class="text-xs text-slate-500 mt-0.5 truncate">
              <template v-if="ejecucion.en_curso">
                Progreso del lote: {{ conteoEstados.completadas + conteoEstados.errores }} de {{ conteoEstados.total }} obras · {{ progresoGlobal }}%
              </template>
              <template v-else-if="activo && proximaEjecucion">
                Próximo escaneo automático: <strong class="text-slate-700 font-semibold">{{ proximaEjecucion.etiqueta }}</strong> · {{ obrasSeleccionadas.length }} {{ obrasSeleccionadas.length === 1 ? 'obra' : 'obras' }}
              </template>
              <template v-else-if="activo && obrasSeleccionadas.length === 0">
                Selecciona al menos una obra y una hora para que el servidor inicie escaneos automáticos.
              </template>
              <template v-else>
                Activa el interruptor para ejecutar automáticamente las obras seleccionadas en los horarios elegidos.
              </template>
            </p>
          </div>
        </div>

        <div class="w-full sm:w-auto flex flex-wrap items-center gap-2 sm:gap-3">
          <!-- Switch Activo / Pausado -->
          <button
            type="button"
            role="switch"
            :aria-checked="activo"
            :disabled="bloquearPeticionesAryve"
            title="Activación automática bloqueada temporalmente mientras se optimiza la auditoría"
            class="flex-1 sm:flex-initial inline-flex items-center justify-between sm:justify-center gap-2.5 px-3 py-2 rounded-xl border text-xs font-semibold transition cursor-pointer disabled:opacity-45 disabled:cursor-not-allowed"
            :class="
              activo
                ? 'bg-emerald-50/70 border-emerald-200 text-emerald-800 hover:bg-emerald-50'
                : 'bg-slate-50 border-slate-200 text-slate-600 hover:bg-slate-100'
            "
            @click="toggleActivo"
          >
            <span>{{ activo ? 'Automático ON' : 'Automático OFF' }}</span>
            <span
              class="relative inline-flex h-5 w-9 shrink-0 rounded-full transition-colors duration-200"
              :class="activo ? 'bg-emerald-500' : 'bg-slate-300'"
            >
              <span
                class="pointer-events-none inline-block h-4 w-4 transform rounded-full bg-white shadow-xs transition duration-200 mt-0.5"
                :class="activo ? 'translate-x-4.5' : 'translate-x-0.5'"
              />
            </span>
          </button>

          <!-- Botón Ejecutar ahora / Detener -->
          <button
            v-if="!ejecucion.en_curso"
            type="button"
            :disabled="bloquearPeticionesAryve || accionando || obrasSeleccionadas.length === 0"
            title="Ejecución bloqueada temporalmente mientras se optimiza la auditoría"
            class="flex-1 sm:flex-initial inline-flex items-center justify-center gap-2 px-4 py-2 rounded-xl text-xs font-semibold bg-slate-900 text-white hover:bg-slate-800 disabled:opacity-40 disabled:cursor-not-allowed transition cursor-pointer shadow-xs"
            @click="lanzarAhora"
          >
            <Loader2 v-if="accionando" :size="14" class="animate-spin" />
            <Play v-else :size="14" />
            <span>Ejecutar ahora</span>
          </button>
          <button
            v-else
            type="button"
            :disabled="accionando"
            class="flex-1 sm:flex-initial inline-flex items-center justify-center gap-2 px-4 py-2 rounded-xl text-xs font-semibold bg-rose-600 text-white hover:bg-rose-700 disabled:opacity-50 transition cursor-pointer shadow-xs"
            @click="detenerAhora"
          >
            <Square :size="13" />
            <span>Detener lote</span>
          </button>
        </div>
      </div>

      <!-- Barra de progreso global cuando el lote corre -->
      <div v-if="ejecucion.en_curso" class="h-1 w-full bg-slate-100 overflow-hidden">
        <div
          class="h-full bg-gradient-to-r from-amber-400 via-amber-500 to-emerald-500 transition-all duration-500 ease-out"
          :style="{ width: `${Math.max(4, progresoGlobal)}%` }"
        />
      </div>
    </div>

    <!-- Error banner -->
    <div
      v-if="errorMsg"
      class="rounded-xl bg-rose-50 border border-rose-200 px-4 py-2.5 text-xs text-rose-700 flex items-center justify-between gap-3"
    >
      <div class="flex items-center gap-2 min-w-0">
        <AlertCircle :size="15" class="shrink-0" />
        <span class="truncate">{{ errorMsg }}</span>
      </div>
      <button type="button" class="text-rose-500 hover:text-rose-700 cursor-pointer" @click="errorMsg = ''">
        <X :size="14" />
      </button>
    </div>

    <!-- Grid principal de 3 recuadros -->
    <div class="grid grid-cols-1 lg:grid-cols-12 gap-4 items-start">
      <!-- 1. RECUADRO IZQUIERDO: Catálogo de todas las obras -->
      <section class="lg:col-span-4 rounded-2xl bg-white border border-slate-200/80 shadow-sm flex flex-col overflow-hidden">
        <div class="px-4 py-3.5 border-b border-slate-100 space-y-2.5">
          <div class="flex items-center justify-between gap-2">
            <div>
              <h3 class="text-sm font-bold text-slate-900">Catálogo de obras</h3>
              <p class="text-[11px] text-slate-400">
                {{ props.obrasCatalogo.length }} obras disponibles · {{ obrasSeleccionadas.length }} marcadas
              </p>
            </div>
            <button
              type="button"
              class="px-2.5 py-1 rounded-lg text-[11px] font-semibold transition cursor-pointer"
              :class="
                soloMarcadasCatalogo
                  ? 'bg-slate-900 text-white'
                  : 'bg-slate-100 text-slate-600 hover:bg-slate-200/70'
              "
              @click="soloMarcadasCatalogo = !soloMarcadasCatalogo"
            >
              {{ soloMarcadasCatalogo ? 'Ver todas' : 'Solo marcadas' }}
            </button>
          </div>

          <div class="relative">
            <Search :size="14" class="absolute left-3 top-1/2 -translate-y-1/2 text-slate-400 pointer-events-none" />
            <input
              v-model="busquedaCatalogo"
              type="text"
              placeholder="Buscar por clave o nombre..."
              class="w-full pl-9 pr-8 py-2 rounded-xl border border-slate-200 bg-slate-50 text-xs text-slate-800 placeholder:text-slate-400 focus:outline-none focus:ring-2 focus:ring-slate-300 focus:bg-white transition"
            />
            <button
              v-if="busquedaCatalogo"
              type="button"
              class="absolute right-2.5 top-1/2 -translate-y-1/2 text-slate-400 hover:text-slate-600 cursor-pointer"
              @click="busquedaCatalogo = ''"
            >
              <X :size="13" />
            </button>
          </div>
        </div>

        <div class="max-h-[42vh] lg:max-h-[29rem] overflow-y-auto divide-y divide-slate-100/80 p-1.5">
          <div
            v-if="props.loadingObras && props.obrasCatalogo.length === 0"
            class="py-12 flex flex-col items-center justify-center gap-2 text-slate-400 text-xs"
          >
            <Loader2 :size="18" class="animate-spin" />
            <span>Cargando catálogo de obras...</span>
          </div>

          <div
            v-else-if="obrasCatalogoFiltradas.length === 0"
            class="py-10 text-center text-xs text-slate-400"
          >
            No se encontraron obras con ese filtro.
          </div>

          <button
            v-for="obra in obrasCatalogoFiltradas"
            :key="obra.clave"
            type="button"
            :disabled="ejecucion.en_curso"
            class="w-full text-left px-3 py-2.5 rounded-xl flex items-center gap-3 transition cursor-pointer disabled:opacity-60 disabled:cursor-not-allowed"
            :class="
              clavesSeleccionadasSet.has(obra.clave.toUpperCase())
                ? 'bg-slate-900/[0.04] hover:bg-slate-900/[0.07]'
                : 'hover:bg-slate-50'
            "
            @click="toggleObra(obra)"
          >
            <span
              class="h-4.5 w-4.5 rounded-md border flex items-center justify-center shrink-0 transition-all"
              :class="
                clavesSeleccionadasSet.has(obra.clave.toUpperCase())
                  ? 'bg-slate-900 border-slate-900 text-white shadow-xs'
                  : 'bg-white border-slate-300 text-transparent'
              "
            >
              <Check :size="12" :stroke-width="3" />
            </span>
            <div class="min-w-0 flex-1">
              <p class="text-xs font-bold text-slate-800 leading-tight">{{ obra.clave }}</p>
              <p class="text-[11px] text-slate-400 truncate mt-0.5">{{ obra.nombre || 'Sin descripción' }}</p>
            </div>
          </button>
        </div>
      </section>

      <!-- 2. RECUADRO CENTRAL: Obras seleccionadas + Bolita de estado en vivo -->
      <section class="lg:col-span-5 rounded-2xl bg-white border border-slate-200/80 shadow-sm flex flex-col overflow-hidden">
        <div class="px-4 py-3.5 border-b border-slate-100 flex items-center justify-between gap-2">
          <div>
            <div class="flex items-center gap-2">
              <h3 class="text-sm font-bold text-slate-900">Obras programadas</h3>
              <span class="px-2 py-0.5 rounded-full text-[11px] font-bold bg-slate-100 text-slate-700 tabular-nums">
                {{ obrasSeleccionadas.length }}
              </span>
            </div>
            <p class="text-[11px] text-slate-400 mt-0.5">
              Se escanean en orden y cada bolita se marca en verde al terminar.
            </p>
          </div>

          <div class="flex items-center gap-2">
            <span
              v-if="conteoEstados.completadas > 0"
              class="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] font-semibold bg-emerald-50 text-emerald-700 tabular-nums"
            >
              <span class="h-1.5 w-1.5 rounded-full bg-emerald-500" />
              {{ conteoEstados.completadas }}/{{ conteoEstados.total }}
            </span>
            <button
              v-if="obrasSeleccionadas.length > 0 && !ejecucion.en_curso"
              type="button"
              class="inline-flex items-center gap-1 px-2 py-1 rounded-lg text-[11px] font-medium text-slate-400 hover:text-rose-600 hover:bg-rose-50 transition cursor-pointer"
              title="Quitar todas las obras"
              @click="limpiarSeleccion"
            >
              <Trash2 :size="12" />
              <span>Limpiar</span>
            </button>
          </div>
        </div>

        <div class="max-h-[42vh] lg:max-h-[29rem] overflow-y-auto p-3 space-y-2">
          <div
            v-if="cargando"
            class="py-14 flex flex-col items-center justify-center gap-2 text-slate-400 text-xs"
          >
            <Loader2 :size="18" class="animate-spin" />
            <span>Cargando programación...</span>
          </div>

          <div
            v-else-if="obrasSeleccionadas.length === 0"
            class="py-14 px-4 text-center rounded-xl border border-dashed border-slate-200 bg-slate-50/50 space-y-1.5"
          >
            <p class="text-xs font-semibold text-slate-600">Aún no has marcado obras</p>
            <p class="text-[11px] text-slate-400 max-w-xs mx-auto">
              Marca dos, cuatro o las obras que necesites en el catálogo de la izquierda para agregarlas a esta lista.
            </p>
          </div>

          <div
            v-for="obra in obrasSeleccionadas"
            :key="obra.clave"
            class="group rounded-xl border px-3.5 py-2.5 transition-all"
            :class="
              estadoDe(obra.clave).estado === 'escaneando'
                ? 'border-amber-200 bg-amber-50/40 shadow-xs'
                : estadoDe(obra.clave).estado === 'completado'
                  ? 'border-emerald-200/80 bg-emerald-50/20 hover:bg-emerald-50/40'
                  : estadoDe(obra.clave).estado === 'error'
                    ? 'border-rose-200 bg-rose-50/30'
                    : 'border-slate-200/80 bg-white hover:border-slate-300'
            "
          >
            <div class="flex items-center gap-3">
              <!-- Bolita de estado -->
              <div class="shrink-0 flex items-center justify-center" :title="estadoDe(obra.clave).mensaje || estadoDe(obra.clave).estado">
                <span
                  v-if="estadoDe(obra.clave).estado === 'escaneando'"
                  class="relative flex h-3 w-3"
                >
                  <span class="animate-ping absolute inline-flex h-full w-full rounded-full bg-amber-400 opacity-75" />
                  <span class="relative inline-flex rounded-full h-3 w-3 bg-amber-500" />
                </span>
                <span
                  v-else-if="estadoDe(obra.clave).estado === 'completado'"
                  class="h-3 w-3 rounded-full bg-emerald-500 ring-4 ring-emerald-500/15"
                />
                <span
                  v-else-if="estadoDe(obra.clave).estado === 'error'"
                  class="h-3 w-3 rounded-full bg-rose-500 ring-4 ring-rose-500/15"
                />
                <span
                  v-else
                  class="h-3 w-3 rounded-full bg-slate-300"
                />
              </div>

              <!-- Info de obra -->
              <div class="min-w-0 flex-1">
                <div class="flex items-center gap-2">
                  <span class="text-xs font-bold text-slate-900">{{ obra.clave }}</span>
                  <span
                    v-if="estadoDe(obra.clave).estado === 'escaneando'"
                    class="text-[10px] font-semibold text-amber-700 tabular-nums"
                  >
                    {{ estadoDe(obra.clave).progreso }}%
                  </span>
                  <span
                    v-else-if="estadoDe(obra.clave).estado === 'completado' && estadoDe(obra.clave).hora_fin"
                    class="text-[10px] text-slate-400 tabular-nums"
                  >
                    {{ estadoDe(obra.clave).hora_fin }}
                  </span>
                </div>
                <p class="text-[11px] text-slate-500 truncate">{{ obra.nombre || 'Obra seleccionada' }}</p>
                <p
                  v-if="estadoDe(obra.clave).estado === 'error' && estadoDe(obra.clave).error"
                  class="text-[10px] text-rose-600 truncate mt-0.5"
                >
                  {{ estadoDe(obra.clave).error }}
                </p>
              </div>

              <!-- Resultado y acciones -->
              <div class="flex items-center gap-1.5 shrink-0">
                <button
                  v-if="estadoDe(obra.clave).estado === 'completado'"
                  type="button"
                  class="inline-flex items-center gap-1 px-2 py-1 rounded-lg text-[11px] font-bold transition cursor-pointer"
                  :class="
                    (estadoDe(obra.clave).negativos ?? 0) > 0
                      ? 'bg-rose-50 text-rose-700 hover:bg-rose-100'
                      : 'bg-emerald-50 text-emerald-700 hover:bg-emerald-100'
                  "
                  title="Ver detalle en Historial"
                  @click="emit('ver-historial', obra.clave)"
                >
                  <span class="tabular-nums">{{ estadoDe(obra.clave).negativos ?? 0 }} neg.</span>
                  <ExternalLink :size="10" class="opacity-70" />
                </button>

                <button
                  v-if="!ejecucion.en_curso"
                  type="button"
                  class="p-1 rounded-lg text-slate-300 hover:text-rose-600 hover:bg-rose-50 transition cursor-pointer"
                  title="Quitar de la lista"
                  @click="quitarObra(obra.clave)"
                >
                  <X :size="14" />
                </button>
              </div>
            </div>

            <!-- Mini barra de progreso solo para la obra que se está escaneando -->
            <div v-if="estadoDe(obra.clave).estado === 'escaneando'" class="mt-2 space-y-1">
              <div class="h-1.5 w-full rounded-full bg-amber-100 overflow-hidden">
                <div
                  class="h-full rounded-full bg-amber-500 transition-all duration-300"
                  :style="{ width: `${Math.max(8, estadoDe(obra.clave).progreso || 10)}%` }"
                />
              </div>
              <p class="text-[10px] text-amber-700/90 truncate">
                {{ estadoDe(obra.clave).mensaje }}
              </p>
            </div>
          </div>
        </div>

        <!-- Leyenda de bolitas -->
        <div class="px-4 py-2.5 border-t border-slate-100 bg-slate-50/60 flex flex-wrap items-center justify-between gap-2 text-[11px] text-slate-500">
          <div class="flex flex-wrap items-center gap-3">
            <span class="inline-flex items-center gap-1.5"><span class="h-2 w-2 rounded-full bg-slate-300" />Pendiente</span>
            <span class="inline-flex items-center gap-1.5"><span class="h-2 w-2 rounded-full bg-amber-500" />Escaneando</span>
            <span class="inline-flex items-center gap-1.5"><span class="h-2 w-2 rounded-full bg-emerald-500" />Terminada</span>
            <span class="inline-flex items-center gap-1.5"><span class="h-2 w-2 rounded-full bg-rose-500" />Error</span>
          </div>
          <span v-if="ejecucion.terminada_en && !ejecucion.en_curso" class="text-[10px] text-slate-400 tabular-nums">
            Última corrida: {{ ejecucion.terminada_en.slice(0, 16) }}
          </span>
        </div>
      </section>

      <!-- 3. RECUADRO DERECHO: Selector de horarios y días -->
      <section class="lg:col-span-3 rounded-2xl bg-white border border-slate-200/80 shadow-sm p-4 space-y-4">
        <div class="flex items-center justify-between gap-2">
          <div>
            <h3 class="text-sm font-bold text-slate-900">Horarios</h3>
            <p class="text-[11px] text-slate-400">Hora local México (UTC-6)</p>
          </div>
          <span
            v-if="horaServidor"
            class="inline-flex items-center gap-1 px-2 py-1 rounded-lg bg-slate-100 text-[11px] font-bold text-slate-600 tabular-nums"
          >
            <Clock :size="11" />
            {{ horaServidor }}
          </span>
        </div>

        <!-- Agregar hora personalizada -->
        <div class="flex items-center gap-2">
          <input
            v-model="nuevaHora"
            type="time"
            class="flex-1 min-w-0 px-3 py-2 rounded-xl border border-slate-200 bg-slate-50 text-xs font-semibold text-slate-800 focus:outline-none focus:ring-2 focus:ring-slate-300 focus:bg-white tabular-nums"
          />
          <button
            type="button"
            class="inline-flex items-center gap-1 px-3 py-2 rounded-xl bg-slate-900 text-white text-xs font-semibold hover:bg-slate-800 transition cursor-pointer shrink-0"
            @click="agregarHora()"
          >
            <Plus :size="14" />
            <span>Agregar</span>
          </button>
        </div>

        <!-- Horas rápidas -->
        <div class="space-y-1.5">
          <p class="text-[11px] font-medium text-slate-400">Accesos rápidos</p>
          <div class="flex flex-wrap gap-1.5">
            <button
              v-for="h in HORAS_RAPIDAS"
              :key="h"
              type="button"
              class="px-2.5 py-1 rounded-lg text-[11px] font-semibold border transition cursor-pointer tabular-nums"
              :class="
                horas.includes(h)
                  ? 'bg-slate-900 text-white border-slate-900'
                  : 'bg-slate-50 text-slate-600 border-slate-200 hover:bg-slate-100'
              "
              @click="agregarHora(h)"
            >
              {{ h }}
            </button>
          </div>
        </div>

        <!-- Horas programadas activas -->
        <div class="space-y-2 pt-1 border-t border-slate-100">
          <div class="flex items-center justify-between">
            <p class="text-[11px] font-semibold text-slate-600">Horas configuradas</p>
            <span class="text-[11px] text-slate-400 tabular-nums">{{ horas.length }}</span>
          </div>

          <div v-if="horas.length === 0" class="text-[11px] text-slate-400 py-2">
            Agrega al menos una hora para programar escaneos.
          </div>
          <div v-else class="flex flex-wrap gap-1.5">
            <span
              v-for="h in horas"
              :key="h"
              class="inline-flex items-center gap-1.5 pl-2.5 pr-1.5 py-1 rounded-xl bg-emerald-50 border border-emerald-200/80 text-emerald-800 text-xs font-bold tabular-nums"
            >
              <Clock :size="11" class="text-emerald-600" />
              <span>{{ h }}</span>
              <button
                type="button"
                class="p-0.5 rounded-md text-emerald-600/70 hover:text-rose-600 hover:bg-white/80 transition cursor-pointer"
                title="Quitar horario"
                @click="quitarHora(h)"
              >
                <X :size="12" />
              </button>
            </span>
          </div>
        </div>

        <!-- Selector de días de la semana -->
        <div class="space-y-2 pt-3 border-t border-slate-100">
          <div class="flex items-center justify-between">
            <p class="text-[11px] font-semibold text-slate-600">Días de ejecución</p>
            <div class="flex items-center gap-1.5 text-[10px] font-semibold">
              <button type="button" class="text-slate-500 hover:text-slate-900 cursor-pointer" @click="setDiasPreset('lv')">
                L–V
              </button>
              <span class="text-slate-300">·</span>
              <button type="button" class="text-slate-500 hover:text-slate-900 cursor-pointer" @click="setDiasPreset('todos')">
                Todos
              </button>
            </div>
          </div>

          <div class="grid grid-cols-7 gap-1.5 sm:gap-1">
            <button
              v-for="d in DIAS_SEMANA"
              :key="d.idx"
              type="button"
              :title="d.nombre"
              class="h-9 sm:h-8 rounded-xl text-xs font-bold transition cursor-pointer"
              :class="
                dias.includes(d.idx)
                  ? 'bg-slate-900 text-white shadow-xs'
                  : 'bg-slate-100 text-slate-400 hover:bg-slate-200/70 hover:text-slate-600'
              "
              @click="toggleDia(d.idx)"
            >
              {{ d.corto }}
            </button>
          </div>
        </div>

        <p class="text-[11px] text-slate-400 leading-relaxed pt-2 border-t border-slate-100">
          Cada escaneo completado se guarda automáticamente en la pestaña <strong class="text-slate-600">Historial</strong>.
        </p>
      </section>
    </div>
  </div>
</template>
