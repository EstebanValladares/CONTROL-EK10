<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import {
  CheckCircle2,
  FolderGit2,
  Loader2,
  Play,
  Plus,
  Search,
  ShieldCheck,
  Trash2,
  Upload,
  UserCheck,
  UserMinus,
  Users,
} from 'lucide-vue-next'
import {
  depurarPermisosProyectos,
  desasignarPosicionesProyecto,
  fetchPosicionesProyecto,
  fetchProyectos,
  type DepurarPermisosResp,
  type PosicionProyectoItem,
  type ProyectoItem,
} from '../api'

const KEY_PROTEGIDOS = 'ek10_proyectos_protegidos_v1'
const KEY_OBRAS = 'ek10_proyectos_obras_v1'

const tabActiva = ref<'depuracion' | 'desasignacion'>('depuracion')

// Catálogo de proyectos desde Aryve
const proyectosCatalogo = ref<ProyectoItem[]>([])
const cargandoProyectos = ref(false)
const filtroProyectoDep = ref('')

// Tab 1: Depuración de permisos
const usuariosProtegidos = ref<string[]>([])
const nuevoProtegido = ref('')
const obrasDepuracion = ref<string[]>([])
const nuevaObra = ref('')
const ejecutandoDep = ref(false)
const resultadoDep = ref<DepurarPermisosResp | null>(null)
const errorMsg = ref('')

// Tab 2: Desasignación por proyecto
const busquedaProyDesasig = ref('')
const proyectoDesasig = ref<ProyectoItem | null>(null)
const posiciones = ref<PosicionProyectoItem[]>([])
const cargandoPosiciones = ref(false)
const filtroUsuarioPos = ref('')
const seleccionadosPosIds = ref<Set<number>>(new Set())
const desasignando = ref(false)
const mensajeDesasig = ref('')
const posicionesPanelRef = ref<HTMLElement | null>(null)

const proyectosFiltradosDep = computed(() => {
  const q = filtroProyectoDep.value.trim().toLowerCase()
  if (!q) return proyectosCatalogo.value.slice(0, 25)
  return proyectosCatalogo.value
    .filter((p) => `${p.Clave} ${p.Nombre}`.toLowerCase().includes(q))
    .slice(0, 25)
})

const proyectosFiltradosDesasig = computed(() => {
  const q = busquedaProyDesasig.value.trim().toLowerCase()
  if (!q) return proyectosCatalogo.value.slice(0, 40)
  return proyectosCatalogo.value
    .filter((p) => `${p.Clave} ${p.Nombre}`.toLowerCase().includes(q))
    .slice(0, 40)
})

const posicionesFiltradas = computed(() => {
  const q = filtroUsuarioPos.value.trim().toLowerCase()
  if (!q) return posiciones.value
  return posiciones.value.filter((p) =>
    `${p.usuario_nombre} ${p.posicion_clave} ${p.posicion_nombre}`.toLowerCase().includes(q),
  )
})

async function cargarCatalogoProyectos() {
  cargandoProyectos.value = true
  errorMsg.value = ''
  try {
    const { items } = await fetchProyectos()
    proyectosCatalogo.value = items
  } catch (err: any) {
    errorMsg.value = err?.message || 'No se pudieron cargar los proyectos de Aryve.'
  } finally {
    cargandoProyectos.value = false
  }
}

function agregarProtegido() {
  const val = nuevoProtegido.value.trim().toUpperCase()
  if (!val) return
  if (!usuariosProtegidos.value.includes(val)) {
    usuariosProtegidos.value = [...usuariosProtegidos.value, val]
  }
  nuevoProtegido.value = ''
}

function eliminarProtegido(idx: number) {
  usuariosProtegidos.value = usuariosProtegidos.value.filter((_, i) => i !== idx)
}

function agregarObra(codigo?: string) {
  const val = (codigo ?? nuevaObra.value).trim().toUpperCase()
  if (!val) return
  if (!obrasDepuracion.value.includes(val)) {
    obrasDepuracion.value = [...obrasDepuracion.value, val]
  }
  if (!codigo) nuevaObra.value = ''
}

function eliminarObra(idx: number) {
  obrasDepuracion.value = obrasDepuracion.value.filter((_, i) => i !== idx)
}

function cargarObrasDesdeJSON(event: Event) {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  if (!file) return
  const reader = new FileReader()
  reader.onload = () => {
    try {
      const data = JSON.parse(String(reader.result || '[]'))
      if (Array.isArray(data)) {
        const unicos = new Set(obrasDepuracion.value)
        for (const item of data) {
          const s = String(item || '').trim().toUpperCase()
          if (s) unicos.add(s)
        }
        obrasDepuracion.value = Array.from(unicos)
      }
    } catch {
      errorMsg.value = 'El archivo JSON debe ser una lista simple de claves, ej. ["BI3", "481"].'
    }
  }
  reader.readAsText(file)
  input.value = ''
}

async function ejecutarDepuracion() {
  if (!obrasDepuracion.value.length || ejecutandoDep.value) return
  errorMsg.value = ''
  resultadoDep.value = null
  ejecutandoDep.value = true
  try {
    resultadoDep.value = await depurarPermisosProyectos({
      proyectos: obrasDepuracion.value,
      usuarios_protegidos: usuariosProtegidos.value,
    })
  } catch (err: any) {
    errorMsg.value = err?.message || 'Error ejecutando la depuración.'
  } finally {
    ejecutandoDep.value = false
  }
}

async function seleccionarProyectoDesasig(proy: ProyectoItem) {
  proyectoDesasig.value = proy
  busquedaProyDesasig.value = `${proy.Clave} ${proy.Nombre}`.trim()
  seleccionadosPosIds.value = new Set()
  mensajeDesasig.value = ''
  errorMsg.value = ''
  cargandoPosiciones.value = true
  if (window.innerWidth < 1024) {
    posicionesPanelRef.value?.scrollIntoView({ behavior: 'smooth', block: 'start' })
  }
  try {
    const { items } = await fetchPosicionesProyecto(proy.ID)
    posiciones.value = items
  } catch (err: any) {
    errorMsg.value = err?.message || 'Error cargando las posiciones del proyecto.'
    posiciones.value = []
  } finally {
    cargandoPosiciones.value = false
  }
}

function toggleTodasPosicionesFiltradas() {
  const next = new Set(seleccionadosPosIds.value)
  const todas =
    posicionesFiltradas.value.length > 0 &&
    posicionesFiltradas.value.every((p) => next.has(p.id_posicion))
  for (const p of posicionesFiltradas.value) {
    if (todas) next.delete(p.id_posicion)
    else next.add(p.id_posicion)
  }
  seleccionadosPosIds.value = next
}

function togglePosicion(idPos: number) {
  const next = new Set(seleccionadosPosIds.value)
  if (next.has(idPos)) next.delete(idPos)
  else next.add(idPos)
  seleccionadosPosIds.value = next
}

async function ejecutarDesasignacion() {
  if (!proyectoDesasig.value || seleccionadosPosIds.value.size === 0 || desasignando.value) return
  errorMsg.value = ''
  mensajeDesasig.value = ''
  desasignando.value = true
  try {
    const resp = await desasignarPosicionesProyecto(
      proyectoDesasig.value.ID,
      Array.from(seleccionadosPosIds.value),
    )
    mensajeDesasig.value = resp.mensaje
    await seleccionarProyectoDesasig(proyectoDesasig.value)
  } catch (err: any) {
    errorMsg.value = err?.message || 'Error al desasignar usuarios del proyecto.'
  } finally {
    desasignando.value = false
  }
}

watch(
  usuariosProtegidos,
  (val) => {
    try {
      localStorage.setItem(KEY_PROTEGIDOS, JSON.stringify(val))
    } catch {
      // ignore
    }
  },
  { deep: true },
)

watch(
  obrasDepuracion,
  (val) => {
    try {
      localStorage.setItem(KEY_OBRAS, JSON.stringify(val))
    } catch {
      // ignore
    }
  },
  { deep: true },
)

onMounted(() => {
  try {
    const p = localStorage.getItem(KEY_PROTEGIDOS)
    if (p) usuariosProtegidos.value = JSON.parse(p)
    const o = localStorage.getItem(KEY_OBRAS)
    if (o) obrasDepuracion.value = JSON.parse(o)
  } catch {
    // ignore
  }
  cargarCatalogoProyectos()
})
</script>

<template>
  <div class="mx-auto max-w-7xl space-y-4 p-3 sm:space-y-5 sm:p-5 lg:p-6">
    <!-- Header -->
    <div class="flex flex-wrap items-center justify-between gap-3">
      <div>
        <h1 class="flex items-center gap-2 text-xl font-bold tracking-tight text-slate-900 sm:text-2xl">
          <FolderGit2 class="h-5 w-5 text-indigo-600 sm:h-6 sm:w-6" />
          Proyectos
        </h1>
        <p class="mt-0.5 text-xs text-slate-500 sm:text-sm">
          Depuración de permisos y desasignación de posiciones en Aryve por HTTP directo.
        </p>
      </div>

      <!-- Tabs -->
      <div class="inline-flex w-full rounded-xl border border-slate-200 bg-slate-100/80 p-1 sm:w-auto">
        <button
          type="button"
          @click="tabActiva = 'depuracion'"
          class="flex flex-1 items-center justify-center gap-1.5 rounded-lg px-3.5 py-2 text-xs font-semibold transition sm:flex-initial"
          :class="
            tabActiva === 'depuracion'
              ? 'bg-white text-indigo-700 shadow-xs'
              : 'text-slate-600 hover:text-slate-900'
          "
        >
          <ShieldCheck class="h-3.5 w-3.5" />
          Depuración de Permisos
        </button>
        <button
          type="button"
          @click="tabActiva = 'desasignacion'"
          class="flex flex-1 items-center justify-center gap-1.5 rounded-lg px-3.5 py-2 text-xs font-semibold transition sm:flex-initial"
          :class="
            tabActiva === 'desasignacion'
              ? 'bg-white text-rose-700 shadow-xs'
              : 'text-slate-600 hover:text-slate-900'
          "
        >
          <UserMinus class="h-3.5 w-3.5" />
          Desasignación
        </button>
      </div>
    </div>

    <!-- Error banner -->
    <div
      v-if="errorMsg"
      class="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-700"
    >
      {{ errorMsg }}
    </div>

    <!-- TAB 1: DEPURACIÓN DE PERMISOS -->
    <div v-if="tabActiva === 'depuracion'" class="grid grid-cols-1 gap-4 sm:gap-5 lg:grid-cols-12">
      <!-- Panel de configuración -->
      <section class="space-y-4 rounded-2xl border border-slate-200 bg-white p-4 shadow-sm sm:p-5 lg:col-span-5">
        <h2 class="border-b border-slate-100 pb-2.5 text-sm font-semibold text-slate-800">
          Parámetros de depuración
        </h2>

        <!-- Agregar usuario protegido -->
        <div class="space-y-1.5">
          <label class="block text-xs font-medium text-slate-600">
            Usuario protegido (no se pondrá en NO)
          </label>
          <div class="flex gap-2">
            <input
              v-model="nuevoProtegido"
              type="text"
              placeholder="Ej. JUAN PEREZ LOPEZ"
              @keydown.enter.prevent="agregarProtegido"
              class="w-full rounded-lg border border-slate-200 px-3 py-2 text-base text-slate-800 focus:border-indigo-500 focus:outline-none sm:text-sm"
            />
            <button
              type="button"
              @click="agregarProtegido"
              class="inline-flex min-h-[40px] shrink-0 items-center gap-1 rounded-lg bg-slate-900 px-3.5 py-2 text-xs font-semibold text-white hover:bg-slate-800"
            >
              <Plus class="h-3.5 w-3.5" />
              Agregar
            </button>
          </div>
        </div>

        <!-- Agregar obra/proyecto -->
        <div class="space-y-1.5">
          <label class="block text-xs font-medium text-slate-600">
            Clave de proyecto / obra a procesar
          </label>
          <div class="flex gap-2">
            <input
              v-model="nuevaObra"
              type="text"
              placeholder="Ej. BI3, 481..."
              @keydown.enter.prevent="agregarObra()"
              class="w-full rounded-lg border border-slate-200 px-3 py-2 text-base text-slate-800 focus:border-indigo-500 focus:outline-none sm:text-sm"
            />
            <button
              type="button"
              @click="agregarObra()"
              class="inline-flex min-h-[40px] shrink-0 items-center gap-1 rounded-lg bg-indigo-600 px-3.5 py-2 text-xs font-semibold text-white hover:bg-indigo-700"
            >
              <Plus class="h-3.5 w-3.5" />
              Agregar
            </button>
          </div>
        </div>

        <!-- Selector rápido desde Aryve -->
        <div class="space-y-1.5">
          <label class="block text-xs font-medium text-slate-600">
            O buscar en catálogo de Aryve ({{ proyectosCatalogo.length }})
          </label>
          <div class="relative">
            <Search class="pointer-events-none absolute left-3 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-slate-400" />
            <input
              v-model="filtroProyectoDep"
              type="text"
              placeholder="Filtrar proyectos de Aryve..."
              class="w-full rounded-lg border border-slate-200 bg-slate-50 py-2 pl-8 pr-3 text-base text-slate-800 focus:border-indigo-500 focus:bg-white focus:outline-none sm:py-1.5 sm:text-xs"
            />
          </div>
          <div
            v-if="filtroProyectoDep.trim() && proyectosFiltradosDep.length"
            class="max-h-40 overflow-auto rounded-xl border border-slate-200 bg-white divide-y divide-slate-100"
          >
            <button
              v-for="p in proyectosFiltradosDep"
              :key="p.ID"
              type="button"
              @click="agregarObra(p.Clave); filtroProyectoDep = ''"
              class="flex w-full items-center justify-between px-3 py-2 text-left text-xs hover:bg-indigo-50"
            >
              <span class="truncate text-slate-700">
                <span class="font-mono font-semibold text-indigo-700">{{ p.Clave }}</span>
                {{ p.Nombre }}
              </span>
              <Plus class="h-3.5 w-3.5 shrink-0 text-indigo-600" />
            </button>
          </div>
        </div>

        <!-- Importar JSON -->
        <div class="border-t border-slate-100 pt-3">
          <label class="inline-flex cursor-pointer items-center gap-2 rounded-lg border border-slate-200 bg-slate-50 px-3 py-2 text-xs font-medium text-slate-700 hover:bg-slate-100">
            <Upload class="h-3.5 w-3.5 text-indigo-600" />
            <span>Importar obras (.json)</span>
            <input type="file" accept=".json" class="hidden" @change="cargarObrasDesdeJSON" />
          </label>
        </div>

        <!-- Ejecutar -->
        <button
          type="button"
          @click="ejecutarDepuracion"
          :disabled="ejecutandoDep || obrasDepuracion.length === 0"
          class="inline-flex min-h-[44px] w-full items-center justify-center gap-2 rounded-xl bg-emerald-600 px-4 py-2.5 text-sm font-semibold text-white shadow-sm transition hover:bg-emerald-700 disabled:cursor-not-allowed disabled:opacity-50"
        >
          <Loader2 v-if="ejecutandoDep" class="h-4 w-4 animate-spin" />
          <Play v-else class="h-4 w-4" />
          {{ ejecutandoDep ? 'Depurando vía HTTP...' : 'Comenzar Depuración' }}
        </button>
      </section>

      <!-- Listas y resultados -->
      <section class="space-y-4 lg:col-span-7">
        <div class="grid grid-cols-1 gap-4 sm:grid-cols-2">
          <!-- Lista usuarios protegidos -->
          <div class="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm">
            <div class="mb-2.5 flex items-center justify-between border-b border-slate-100 pb-2">
              <h3 class="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wide text-slate-700">
                <UserCheck class="h-3.5 w-3.5 text-emerald-600" />
                Protegidos ({{ usuariosProtegidos.length }})
              </h3>
            </div>
            <div class="max-h-56 space-y-1.5 overflow-auto pr-1">
              <div
                v-for="(u, idx) in usuariosProtegidos"
                :key="u"
                class="flex items-center justify-between rounded-lg border border-slate-100 bg-slate-50 px-2.5 py-1.5 text-xs"
              >
                <span class="truncate font-medium text-slate-700">{{ u }}</span>
                <button
                  type="button"
                  @click="eliminarProtegido(idx)"
                  class="p-1 text-slate-400 hover:text-rose-600"
                >
                  <Trash2 class="h-3.5 w-3.5" />
                </button>
              </div>
              <p v-if="!usuariosProtegidos.length" class="py-8 text-center text-xs text-slate-400">
                Sin usuarios protegidos agregados.
              </p>
            </div>
          </div>

          <!-- Lista obras -->
          <div class="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm">
            <div class="mb-2.5 flex items-center justify-between border-b border-slate-100 pb-2">
              <h3 class="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wide text-slate-700">
                <FolderGit2 class="h-3.5 w-3.5 text-indigo-600" />
                Obras a depurar ({{ obrasDepuracion.length }})
              </h3>
            </div>
            <div class="max-h-56 space-y-1.5 overflow-auto pr-1">
              <div
                v-for="(o, idx) in obrasDepuracion"
                :key="o"
                class="flex items-center justify-between rounded-lg border border-slate-100 bg-slate-50 px-2.5 py-1.5 text-xs"
              >
                <span class="font-mono font-semibold text-indigo-700">{{ o }}</span>
                <button
                  type="button"
                  @click="eliminarObra(idx)"
                  class="p-1 text-slate-400 hover:text-rose-600"
                >
                  <Trash2 class="h-3.5 w-3.5" />
                </button>
              </div>
              <p v-if="!obrasDepuracion.length" class="py-8 text-center text-xs text-slate-400">
                Agrega al menos una obra para depurar.
              </p>
            </div>
          </div>
        </div>

        <!-- Resultado de depuración -->
        <div
          v-if="resultadoDep"
          class="space-y-3 rounded-2xl border border-slate-200 bg-white p-4 shadow-sm"
        >
          <div class="flex flex-wrap items-center justify-between gap-2 border-b border-slate-100 pb-2.5">
            <h3 class="flex items-center gap-2 text-sm font-semibold text-slate-800">
              <CheckCircle2 class="h-4 w-4 text-emerald-600" />
              Resultado de Depuración
            </h3>
            <div class="flex flex-wrap gap-1.5 text-[11px] font-semibold">
              <span class="rounded-full bg-emerald-50 px-2.5 py-0.5 text-emerald-700">
                {{ resultadoDep.resumen.depurados }} depurados
              </span>
              <span class="rounded-full bg-indigo-50 px-2.5 py-0.5 text-indigo-700">
                {{ resultadoDep.resumen.protegidos }} protegidos
              </span>
              <span class="rounded-full bg-slate-100 px-2.5 py-0.5 text-slate-600">
                {{ resultadoDep.resumen.ya_en_no }} ya en NO
              </span>
              <span
                v-if="resultadoDep.resumen.errores"
                class="rounded-full bg-rose-50 px-2.5 py-0.5 text-rose-700"
              >
                {{ resultadoDep.resumen.errores }} errores
              </span>
            </div>
          </div>

          <div class="max-h-72 space-y-2.5 overflow-auto pr-1">
            <div
              v-for="(pr, i) in resultadoDep.proyectos"
              :key="i"
              class="rounded-xl border border-slate-200 p-3 text-xs"
            >
              <div class="font-semibold text-slate-800">
                <span v-if="pr.encontrado">{{ pr.clave }} — {{ pr.nombre }}</span>
                <span v-else class="text-rose-600">{{ pr.referencia }}: {{ pr.error }}</span>
              </div>
              <div v-if="pr.usuarios.length" class="mt-2 space-y-1">
                <div
                  v-for="u in pr.usuarios"
                  :key="u.id_posicion"
                  class="flex flex-col gap-1.5 rounded-lg bg-slate-50 px-2.5 py-2 sm:flex-row sm:items-center sm:justify-between sm:gap-2 sm:py-1.5"
                >
                  <span class="truncate font-medium text-slate-700">{{ u.usuario }}</span>
                  <span
                    class="w-fit shrink-0 rounded-full px-2 py-0.5 text-[10px] font-semibold"
                    :class="{
                      'bg-emerald-100 text-emerald-800': u.estado === 'depurado',
                      'bg-indigo-100 text-indigo-800': u.estado === 'protegido',
                      'bg-slate-200 text-slate-700': u.estado === 'ya_en_no',
                      'bg-rose-100 text-rose-800': u.estado === 'error',
                    }"
                  >
                    {{ u.detalle }}
                  </span>
                </div>
              </div>
            </div>
          </div>
        </div>
      </section>
    </div>

    <!-- TAB 2: DESASIGNACIÓN POR PROYECTO -->
    <div v-else class="grid grid-cols-1 gap-4 sm:gap-5 lg:grid-cols-12">
      <!-- Selector de proyecto -->
      <section class="space-y-3 rounded-2xl border border-slate-200 bg-white p-4 shadow-sm sm:p-5 lg:col-span-5">
        <div class="flex items-center justify-between border-b border-slate-100 pb-2.5">
          <h2 class="text-sm font-semibold text-slate-800">Seleccionar Proyecto</h2>
          <Loader2 v-if="cargandoProyectos" class="h-4 w-4 animate-spin text-indigo-600" />
        </div>

        <div class="relative">
          <Search class="pointer-events-none absolute left-3 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-slate-400" />
          <input
            v-model="busquedaProyDesasig"
            type="text"
            placeholder="Buscar proyecto por clave o nombre..."
            class="w-full rounded-lg border border-slate-200 py-2 pl-8 pr-3 text-base text-slate-800 focus:border-indigo-500 focus:outline-none sm:text-sm"
          />
        </div>

        <div class="max-h-72 space-y-1 overflow-auto pr-1">
          <button
            v-for="p in proyectosFiltradosDesasig"
            :key="p.ID"
            type="button"
            @click="seleccionarProyectoDesasig(p)"
            class="flex w-full items-center justify-between rounded-xl border px-3 py-2 text-left text-xs transition"
            :class="
              proyectoDesasig?.ID === p.ID
                ? 'border-rose-300 bg-rose-50/60 font-semibold text-rose-900'
                : 'border-slate-100 bg-slate-50/70 text-slate-700 hover:bg-slate-100'
            "
          >
            <span class="truncate">
              <span class="font-mono font-bold">{{ p.Clave }}</span>
              <span class="ml-1.5">{{ p.Nombre }}</span>
            </span>
          </button>
        </div>
      </section>

      <!-- Posiciones asignadas -->
      <section
        ref="posicionesPanelRef"
        class="flex flex-col rounded-2xl border border-slate-200 bg-white p-4 shadow-sm sm:p-5 lg:col-span-7"
      >
        <div class="flex flex-wrap items-center justify-between gap-2 border-b border-slate-100 pb-3">
          <h2 class="flex items-center gap-2 text-sm font-semibold text-slate-800">
            <Users class="h-4 w-4 text-rose-600" />
            Posiciones en Proyecto
            <span v-if="proyectoDesasig" class="font-mono text-xs text-rose-700">
              ({{ proyectoDesasig.Clave }})
            </span>
          </h2>
          <Loader2 v-if="cargandoPosiciones" class="h-4 w-4 animate-spin text-rose-600" />
        </div>

        <div
          v-if="mensajeDesasig"
          class="mt-3 rounded-xl border border-emerald-200 bg-emerald-50 px-3 py-2.5 text-xs font-medium text-emerald-800"
        >
          {{ mensajeDesasig }}
        </div>

        <div v-if="posiciones.length" class="mt-3 flex items-center gap-2">
          <input
            v-model="filtroUsuarioPos"
            type="text"
            placeholder="Filtrar por nombre o posición..."
            class="w-full rounded-lg border border-slate-200 bg-slate-50 px-3 py-2 text-base text-slate-800 focus:border-rose-500 focus:bg-white focus:outline-none sm:py-1.5 sm:text-xs"
          />
          <button
            type="button"
            @click="toggleTodasPosicionesFiltradas"
            class="shrink-0 rounded-lg border border-slate-200 bg-white px-2.5 py-2 text-[11px] font-medium text-slate-600 hover:bg-slate-50 sm:py-1.5"
          >
            {{
              posicionesFiltradas.length > 0 &&
              posicionesFiltradas.every((p) => seleccionadosPosIds.has(p.id_posicion))
                ? 'Desmarcar'
                : 'Marcar todas'
            }}
          </button>
        </div>

        <div class="mt-3 max-h-80 flex-1 space-y-2 overflow-auto pr-1">
          <div
            v-if="!proyectoDesasig"
            class="rounded-xl border border-dashed border-slate-200 py-10 text-center text-xs text-slate-400"
          >
            Elige un proyecto del panel izquierdo para ver sus usuarios asignados.
          </div>
          <div
            v-else-if="!cargandoPosiciones && !posicionesFiltradas.length"
            class="rounded-xl border border-dashed border-slate-200 py-10 text-center text-xs text-slate-400"
          >
            No hay posiciones que coincidan con el filtro.
          </div>
          <div
            v-for="pos in posicionesFiltradas"
            :key="pos.id_posicion"
            @click="togglePosicion(pos.id_posicion)"
            class="flex cursor-pointer items-center justify-between gap-3 rounded-xl border p-3 text-xs transition"
            :class="
              seleccionadosPosIds.has(pos.id_posicion)
                ? 'border-rose-300 bg-rose-50/60'
                : 'border-slate-200 bg-white hover:bg-slate-50'
            "
          >
            <div class="flex min-w-0 items-center gap-2.5">
              <input
                type="checkbox"
                :checked="seleccionadosPosIds.has(pos.id_posicion)"
                @click.stop
                @change="togglePosicion(pos.id_posicion)"
                class="h-4 w-4 shrink-0 rounded border-slate-300 text-rose-600"
              />
              <div class="min-w-0">
                <p class="truncate font-semibold text-slate-800">
                  {{ pos.usuario_nombre || pos.posicion_nombre }}
                </p>
                <p class="truncate text-[11px] text-slate-400">
                  {{ pos.posicion_clave }} · {{ pos.posicion_nombre }}
                </p>
              </div>
            </div>
            <span class="shrink-0 rounded-full bg-slate-100 px-2 py-0.5 font-mono text-[10px] text-slate-600">
              {{ pos.cantidad_permisos_procesos }}/{{ pos.cantidad_procesos }} proc.
            </span>
          </div>
        </div>

        <div class="mt-4 flex flex-col gap-3 border-t border-slate-100 pt-4 sm:flex-row sm:items-center sm:justify-between">
          <span class="text-xs text-slate-600">
            <strong class="text-slate-900">{{ seleccionadosPosIds.size }}</strong> seleccionado(s) para desasignar
          </span>
          <button
            type="button"
            @click="ejecutarDesasignacion"
            :disabled="desasignando || seleccionadosPosIds.size === 0"
            class="inline-flex min-h-[44px] w-full items-center justify-center gap-2 rounded-xl bg-rose-600 px-5 py-2.5 text-sm font-semibold text-white shadow-sm transition hover:bg-rose-700 disabled:cursor-not-allowed disabled:opacity-50 sm:w-auto"
          >
            <Loader2 v-if="desasignando" class="h-4 w-4 animate-spin" />
            <UserMinus v-else class="h-4 w-4" />
            {{ desasignando ? 'Desasignando...' : 'Desasignar seleccionados' }}
          </button>
        </div>
      </section>
    </div>
  </div>
</template>
