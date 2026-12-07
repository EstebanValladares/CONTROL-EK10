<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import {
  CheckCircle2,
  ClipboardList,
  Copy,
  FilePlus2,
  Loader2,
  RotateCcw,
  Search,
  ShoppingCart,
  SlidersHorizontal,
  Sparkles,
} from 'lucide-vue-next'
import {
  buscarCentrosCosto,
  buscarProveedores,
  buscarRequisiciones,
  buscarSolicitantes,
  crearOrdenCompra,
  getCatalogos,
  getDependenciasCC,
  type CatalogItem,
  type CatalogosIniciales,
  type CrearOrdenCompraResp,
  type RequisicionDetalleItem,
} from '../api'

const DRAFT_KEY = 'ek10_oc_draft_v2'

const catalogos = ref<CatalogosIniciales | null>(null)
const cargandoCatalogos = ref(false)

// Selectores principales
const ccQuery = ref('')
const centrosCosto = ref<CatalogItem[]>([])
const cargandoCC = ref(false)
const ccSeleccionado = ref<CatalogItem | null>(null)

const companias = ref<CatalogItem[]>([])
const companiaSeleccionada = ref<CatalogItem | null>(null)
const contrataciones = ref<CatalogItem[]>([])
const contratacionQuery = ref('')
const mostrarListaContrataciones = ref(false)
const contratacionSeleccionada = ref<CatalogItem | null>(null)
const cargandoDeps = ref(false)

const comercializadora = ref(true)

const provQuery = ref('')
const proveedores = ref<CatalogItem[]>([])
const cargandoProv = ref(false)
const proveedorSeleccionado = ref<CatalogItem | null>(null)

const solQuery = ref('')
const solicitantes = ref<CatalogItem[]>([])
const cargandoSol = ref(false)
const solicitanteSeleccionado = ref<CatalogItem | null>(null)

const tipoProcesoSeleccionado = ref<CatalogItem | null>(null)
const labSeleccionado = ref<CatalogItem | null>(null)
const prioridadSeleccionada = ref<CatalogItem | null>(null)
const fechaOC = ref(new Date().toISOString().slice(0, 10))
const comentarios = ref('')
const mostrarAvanzado = ref(false)

// Requisiciones
const folioRequisicion = ref('')
const buscadorInsumo = ref('')
const cargandoReqs = ref(false)
const reqs = ref<RequisicionDetalleItem[]>([])
const seleccionadosIds = ref<Set<number>>(new Set())

// Envío
const creandoOC = ref(false)
const errorMsg = ref('')
const resultado = ref<CrearOrdenCompraResp | null>(null)
const copiadoFolio = ref(false)

const reqsFiltradas = computed(() => {
  const q = buscadorInsumo.value.trim().toLowerCase()
  if (!q) return reqs.value
  return reqs.value.filter(
    (r) =>
      r.insumo_clave.toLowerCase().includes(q) ||
      r.insumo_nombre.toLowerCase().includes(q) ||
      r.folio_requisicion.toLowerCase().includes(q),
  )
})

const contratacionesFiltradas = computed(() => {
  const q = contratacionQuery.value.trim().toLowerCase()
  if (!q) return contrataciones.value
  return contrataciones.value.filter((ct) =>
    formatContratacion(ct).toLowerCase().includes(q),
  )
})

const itemsSeleccionados = computed(() =>
  reqs.value.filter((r) => seleccionadosIds.value.has(r.id)),
)

const totalEstimado = computed(() =>
  itemsSeleccionados.value.reduce(
    (acc, r) => acc + (Number(r.cantidad_a_comprar) || 0) * (Number(r.precio) || 0),
    0,
  ),
)

const puedeGenerar = computed(() => {
  if (creandoOC.value) return false
  if (!ccSeleccionado.value || !companiaSeleccionada.value || !proveedorSeleccionado.value) return false
  if (!tipoProcesoSeleccionado.value || !solicitanteSeleccionado.value) return false
  if (comercializadora.value && !contratacionSeleccionada.value) return false
  return itemsSeleccionados.value.length > 0
})

function formatMoney(val: number): string {
  return new Intl.NumberFormat('es-MX', { style: 'currency', currency: 'MXN' }).format(val || 0)
}

function formatContratacion(ct: CatalogItem): string {
  return [
    ct.Clave,
    ct.ContratistaClave,
    ct.ContratistaNombre || ct.Nombre || ct.Descripcion,
  ]
    .filter(Boolean)
    .join(' · ')
}

function guardarBorrador() {
  try {
    localStorage.setItem(
      DRAFT_KEY,
      JSON.stringify({
        comercializadora: comercializadora.value,
        folioRequisicion: folioRequisicion.value,
        comentarios: comentarios.value,
        ccQuery: ccQuery.value,
        provQuery: provQuery.value,
        solQuery: solQuery.value,
      }),
    )
  } catch {
    // ignore storage errors
  }
}

function limpiarTodo() {
  folioRequisicion.value = ''
  buscadorInsumo.value = ''
  comentarios.value = ''
  reqs.value = []
  seleccionadosIds.value = new Set()
  resultado.value = null
  errorMsg.value = ''
  localStorage.removeItem(DRAFT_KEY)
}

async function cargarCatalogos() {
  cargandoCatalogos.value = true
  errorMsg.value = ''
  try {
    const data = await getCatalogos()
    catalogos.value = data
    if (!tipoProcesoSeleccionado.value && data.tipos_documento.length) {
      tipoProcesoSeleccionado.value =
        data.tipos_documento.find((t) => t.Clave === 'OC' || t.Nombre?.includes('Orden de Compra')) ||
        data.tipos_documento[0]
    }
    if (!labSeleccionado.value && data.labs.length) {
      labSeleccionado.value = data.labs.find((l) => l.Clave === 'LAB-0001') || data.labs[0]
    }
    if (!prioridadSeleccionada.value && data.prioridades.length) {
      prioridadSeleccionada.value =
        data.prioridades.find((p) => p.Clave === 'M') || data.prioridades[0]
    }
    if (data.fecha_servidor) {
      fechaOC.value = data.fecha_servidor.slice(0, 10)
    }
  } catch (err: any) {
    errorMsg.value = err?.message || 'No se pudieron cargar los catálogos de Aryve.'
  } finally {
    cargandoCatalogos.value = false
  }
}

async function onBuscarCC() {
  cargandoCC.value = true
  try {
    const { items } = await buscarCentrosCosto(ccQuery.value)
    centrosCosto.value = items
  } catch (err: any) {
    errorMsg.value = err?.message || 'Error buscando Centros de Costo.'
  } finally {
    cargandoCC.value = false
  }
}

async function seleccionarCC(cc: CatalogItem) {
  ccSeleccionado.value = cc
  ccQuery.value = [cc.Clave, cc.Nombre].filter(Boolean).join(' ')
  centrosCosto.value = []
  companiaSeleccionada.value = null
  contratacionSeleccionada.value = null
  contratacionQuery.value = ''
  mostrarListaContrataciones.value = false
  companias.value = []
  contrataciones.value = []
  reqs.value = []
  seleccionadosIds.value = new Set()

  cargandoDeps.value = true
  try {
    const deps = await getDependenciasCC(cc.ID)
    companias.value = deps.companias
    contrataciones.value = deps.contrataciones
    if (deps.companias.length === 1) {
      companiaSeleccionada.value = deps.companias[0]
    }
    if (deps.contrataciones.length === 1) {
      seleccionarContratacion(deps.contrataciones[0])
    }
  } catch (err: any) {
    errorMsg.value = err?.message || 'Error cargando compañías y contrataciones.'
  } finally {
    cargandoDeps.value = false
  }
}

function seleccionarContratacion(ct: CatalogItem) {
  contratacionSeleccionada.value = ct
  contratacionQuery.value = formatContratacion(ct)
  mostrarListaContrataciones.value = false
}

async function onBuscarProveedores() {
  cargandoProv.value = true
  try {
    const { items } = await buscarProveedores(provQuery.value)
    proveedores.value = items
  } catch (err: any) {
    errorMsg.value = err?.message || 'Error buscando proveedores.'
  } finally {
    cargandoProv.value = false
  }
}

function seleccionarProveedor(p: CatalogItem) {
  proveedorSeleccionado.value = p
  provQuery.value = [p.Clave, p.Nombre].filter(Boolean).join(' ')
  proveedores.value = []
}

async function onBuscarSolicitantes() {
  cargandoSol.value = true
  try {
    const { items } = await buscarSolicitantes(solQuery.value)
    solicitantes.value = items
  } catch (err: any) {
    errorMsg.value = err?.message || 'Error buscando solicitantes.'
  } finally {
    cargandoSol.value = false
  }
}

function seleccionarSolicitante(u: CatalogItem) {
  solicitanteSeleccionado.value = u
  solQuery.value = `${u.Nombre || ''} (${u.Clave || ''})`.trim()
  solicitantes.value = []
}

async function onBuscarRequisiciones() {
  if (!ccSeleccionado.value) {
    errorMsg.value = 'Primero selecciona un Centro de Costo.'
    return
  }
  errorMsg.value = ''
  resultado.value = null
  cargandoReqs.value = true
  try {
    const { items } = await buscarRequisiciones({
      id_centro_costo: ccSeleccionado.value.ID,
      comercializadora: comercializadora.value,
      id_contratacion: contratacionSeleccionada.value?.ID ?? null,
      folio_requisicion: folioRequisicion.value.trim(),
    })
    reqs.value = items
    // Si filtró por un folio específico, pre-seleccionamos automáticamente sus partidas
    if (folioRequisicion.value.trim() && items.length > 0) {
      seleccionadosIds.value = new Set(items.map((i) => i.id))
    } else {
      seleccionadosIds.value = new Set()
    }
  } catch (err: any) {
    errorMsg.value = err?.message || 'No se pudieron consultar las requisiciones pendientes.'
  } finally {
    cargandoReqs.value = false
  }
}

function toggleItem(id: number) {
  const next = new Set(seleccionadosIds.value)
  if (next.has(id)) next.delete(id)
  else next.add(id)
  seleccionadosIds.value = next
}

function toggleTodosFiltrados() {
  const next = new Set(seleccionadosIds.value)
  const todosMarcados =
    reqsFiltradas.value.length > 0 && reqsFiltradas.value.every((r) => next.has(r.id))
  for (const r of reqsFiltradas.value) {
    if (todosMarcados) next.delete(r.id)
    else next.add(r.id)
  }
  seleccionadosIds.value = next
}

async function onGenerarOC() {
  if (!puedeGenerar.value) return
  errorMsg.value = ''
  resultado.value = null
  creandoOC.value = true
  try {
    const resp = await crearOrdenCompra({
      centro_costo: ccSeleccionado.value!,
      compania: companiaSeleccionada.value?._raw || companiaSeleccionada.value!,
      proveedor: proveedorSeleccionado.value?._raw || proveedorSeleccionado.value!,
      tipo_proceso: tipoProcesoSeleccionado.value!,
      solicitante: solicitanteSeleccionado.value?._raw || solicitanteSeleccionado.value!,
      comercializadora: comercializadora.value,
      contratacion: comercializadora.value
        ? contratacionSeleccionada.value?._raw || contratacionSeleccionada.value
        : null,
      lab: labSeleccionado.value,
      prioridad: prioridadSeleccionada.value,
      moneda_base: catalogos.value?.moneda_base || null,
      tipo_cambio: 1.0,
      fecha: fechaOC.value,
      comentarios: comentarios.value,
      detalles_seleccionados: itemsSeleccionados.value,
    })
    resultado.value = resp
    // Recargar requisiciones pendientes para reflejar lo ya comprado
    await onBuscarRequisiciones()
  } catch (err: any) {
    errorMsg.value = err?.message || 'Error al generar la Orden de Compra.'
  } finally {
    creandoOC.value = false
  }
}

async function copiarFolio() {
  if (!resultado.value?.folio) return
  await navigator.clipboard.writeText(resultado.value.folio)
  copiadoFolio.value = true
  setTimeout(() => (copiadoFolio.value = false), 2000)
}

watch([comercializadora, folioRequisicion, comentarios, ccQuery, provQuery, solQuery], guardarBorrador)

onMounted(async () => {
  try {
    const raw = localStorage.getItem(DRAFT_KEY)
    if (raw) {
      const d = JSON.parse(raw)
      if (typeof d.comercializadora === 'boolean') comercializadora.value = d.comercializadora
      if (typeof d.folioRequisicion === 'string') folioRequisicion.value = d.folioRequisicion
      if (typeof d.comentarios === 'string') comentarios.value = d.comentarios
    }
  } catch {
    // ignore
  }
  await cargarCatalogos()
})
</script>

<template>
  <div class="mx-auto max-w-7xl space-y-4 p-3 sm:space-y-5 sm:p-5 lg:p-6">
    <!-- Encabezado -->
    <div class="flex flex-wrap items-center justify-between gap-3">
      <div>
        <h1 class="flex items-center gap-2 text-xl font-bold tracking-tight text-slate-900 sm:text-2xl">
          <ShoppingCart class="h-5 w-5 text-indigo-600 sm:h-6 sm:w-6" />
          Órdenes de Compra
        </h1>
        <p class="mt-0.5 text-xs text-slate-500 sm:text-sm">
          Generación directa por HTTP a partir de requisiciones autorizadas en Aryve.
        </p>
      </div>
      <button
        type="button"
        @click="limpiarTodo"
        class="inline-flex min-h-[36px] items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-600 shadow-sm transition hover:bg-slate-50"
      >
        <RotateCcw class="h-3.5 w-3.5" />
        Limpiar
      </button>
    </div>

    <!-- Alertas -->
    <div
      v-if="errorMsg"
      class="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-700"
    >
      {{ errorMsg }}
    </div>

    <div
      v-if="resultado?.ok"
      class="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-emerald-900"
    >
      <div class="flex items-center gap-2.5">
        <CheckCircle2 class="h-5 w-5 shrink-0 text-emerald-600" />
        <div>
          <p class="text-sm font-semibold">{{ resultado.mensaje }}</p>
          <p v-if="resultado.folio" class="text-xs text-emerald-700">
            Folio generado: <span class="font-mono font-bold">{{ resultado.folio }}</span>
          </p>
        </div>
      </div>
      <button
        v-if="resultado.folio"
        type="button"
        @click="copiarFolio"
        class="inline-flex items-center gap-1.5 rounded-lg bg-emerald-600 px-3 py-1.5 text-xs font-medium text-white transition hover:bg-emerald-700"
      >
        <Copy class="h-3.5 w-3.5" />
        {{ copiadoFolio ? '¡Copiado!' : 'Copiar folio' }}
      </button>
    </div>

    <div class="grid grid-cols-1 gap-4 sm:gap-5 lg:grid-cols-12">
      <!-- Columna izquierda: Configuración de OC -->
      <section class="space-y-4 rounded-2xl border border-slate-200 bg-white p-4 shadow-sm sm:p-5 lg:col-span-5">
        <div class="flex items-center justify-between border-b border-slate-100 pb-3">
          <h2 class="flex items-center gap-2 text-sm font-semibold text-slate-800">
            <FilePlus2 class="h-4 w-4 text-indigo-600" />
            Datos de la Orden
          </h2>
          <label class="inline-flex cursor-pointer items-center gap-2 text-xs font-medium text-slate-700">
            <input
              v-model="comercializadora"
              type="checkbox"
              class="h-4 w-4 rounded border-slate-300 text-indigo-600 focus:ring-indigo-500"
            />
            Comercializadora
          </label>
        </div>

        <!-- Centro de Costo -->
        <div class="relative space-y-1">
          <label class="block text-xs font-medium text-slate-600">Centro de Costo *</label>
          <div class="flex gap-2">
            <input
              v-model="ccQuery"
              type="text"
              placeholder="Buscar por clave o nombre (ej. 481, TORRE)..."
              @keydown.enter.prevent="onBuscarCC"
              class="w-full rounded-lg border border-slate-200 px-3 py-2 text-sm text-slate-800 focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-100"
            />
            <button
              type="button"
              @click="onBuscarCC"
              :disabled="cargandoCC"
              class="inline-flex shrink-0 items-center gap-1 rounded-lg bg-slate-900 px-3 py-2 text-xs font-medium text-white hover:bg-slate-800 disabled:opacity-50"
            >
              <Loader2 v-if="cargandoCC" class="h-3.5 w-3.5 animate-spin" />
              <Search v-else class="h-3.5 w-3.5" />
            </button>
          </div>
          <ul
            v-if="centrosCosto.length"
            class="absolute z-20 mt-1 max-h-52 w-full overflow-auto rounded-xl border border-slate-200 bg-white py-1 shadow-lg"
          >
            <li
              v-for="cc in centrosCosto"
              :key="cc.ID"
              @click="seleccionarCC(cc)"
              class="cursor-pointer px-3 py-2 text-xs hover:bg-indigo-50"
            >
              <span class="font-mono font-semibold text-indigo-700">{{ cc.Clave }}</span>
              <span class="ml-1.5 text-slate-700">{{ cc.Nombre }}</span>
            </li>
          </ul>
        </div>

        <!-- Compañía -->
        <div class="space-y-1">
          <label class="block text-xs font-medium text-slate-600">
            Compañía *
            <span v-if="cargandoDeps" class="ml-1 text-indigo-600">(cargando...)</span>
          </label>
          <select
            v-model="companiaSeleccionada"
            :disabled="!companias.length"
            class="w-full rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm text-slate-800 focus:border-indigo-500 focus:outline-none disabled:bg-slate-50"
          >
            <option :value="null" disabled>
              {{ ccSeleccionado ? 'Selecciona una compañía...' : 'Primero elige un Centro de Costo' }}
            </option>
            <option v-for="c in companias" :key="c.ID" :value="c">
              {{ [c.Clave, c.Nombre].filter(Boolean).join(' ') }}
            </option>
          </select>
        </div>

        <!-- Contratación (solo si Comercializadora) -->
        <div v-if="comercializadora" class="relative space-y-1">
          <label class="block text-xs font-medium text-slate-600">
            Contratación *
            <span v-if="contrataciones.length" class="ml-1 font-normal text-slate-400">
              ({{ contrataciones.length }} disponibles)
            </span>
          </label>
          <input
            v-model="contratacionQuery"
            type="text"
            :disabled="!contrataciones.length"
            :placeholder="
              ccSeleccionado
                ? contrataciones.length
                  ? 'Buscar por contrato, clave o contratista...'
                  : 'Sin contrataciones en este CC'
                : 'Primero elige un Centro de Costo'
            "
            @focus="mostrarListaContrataciones = true"
            @input="mostrarListaContrataciones = true"
            class="w-full rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm text-slate-800 focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-100 disabled:bg-slate-50"
          />
          <ul
            v-if="mostrarListaContrataciones && contratacionesFiltradas.length"
            class="absolute z-20 mt-1 max-h-56 w-full overflow-auto rounded-xl border border-slate-200 bg-white py-1 shadow-lg"
          >
            <li
              v-for="ct in contratacionesFiltradas"
              :key="ct.ID"
              @click="seleccionarContratacion(ct)"
              class="cursor-pointer px-3 py-2 text-xs hover:bg-indigo-50"
              :class="contratacionSeleccionada?.ID === ct.ID ? 'bg-indigo-50 font-semibold text-indigo-700' : 'text-slate-700'"
            >
              {{ formatContratacion(ct) }}
            </li>
          </ul>
        </div>

        <!-- Proveedor -->
        <div class="relative space-y-1">
          <label class="block text-xs font-medium text-slate-600">Proveedor *</label>
          <div class="flex gap-2">
            <input
              v-model="provQuery"
              type="text"
              placeholder="Buscar proveedor por nombre, clave o RFC..."
              @keydown.enter.prevent="onBuscarProveedores"
              class="w-full rounded-lg border border-slate-200 px-3 py-2 text-sm text-slate-800 focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-100"
            />
            <button
              type="button"
              @click="onBuscarProveedores"
              :disabled="cargandoProv"
              class="inline-flex shrink-0 items-center gap-1 rounded-lg bg-slate-900 px-3 py-2 text-xs font-medium text-white hover:bg-slate-800 disabled:opacity-50"
            >
              <Loader2 v-if="cargandoProv" class="h-3.5 w-3.5 animate-spin" />
              <Search v-else class="h-3.5 w-3.5" />
            </button>
          </div>
          <ul
            v-if="proveedores.length"
            class="absolute z-20 mt-1 max-h-52 w-full overflow-auto rounded-xl border border-slate-200 bg-white py-1 shadow-lg"
          >
            <li
              v-for="p in proveedores"
              :key="p.ID"
              @click="seleccionarProveedor(p)"
              class="cursor-pointer px-3 py-2 text-xs hover:bg-indigo-50"
            >
              <div class="font-medium text-slate-800">{{ p.Nombre }}</div>
              <div class="text-[11px] text-slate-500">{{ p.Clave }} · {{ p.RFC || 'Sin RFC' }}</div>
            </li>
          </ul>
        </div>

        <!-- Tipo de Documento & Solicitante -->
        <div class="grid grid-cols-1 gap-3 sm:grid-cols-2">
          <div class="space-y-1">
            <label class="block text-xs font-medium text-slate-600">Tipo de Documento *</label>
            <select
              v-model="tipoProcesoSeleccionado"
              :disabled="cargandoCatalogos"
              class="w-full rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm text-slate-800 focus:border-indigo-500 focus:outline-none"
            >
              <option v-for="t in catalogos?.tipos_documento || []" :key="t.ID" :value="t">
                {{ t.Nombre }}
              </option>
            </select>
          </div>

          <div class="relative space-y-1">
            <label class="block text-xs font-medium text-slate-600">Solicitante *</label>
            <div class="flex gap-1.5">
              <input
                v-model="solQuery"
                type="text"
                placeholder="Buscar usuario..."
                @keydown.enter.prevent="onBuscarSolicitantes"
                class="w-full rounded-lg border border-slate-200 px-3 py-2 text-sm text-slate-800 focus:border-indigo-500 focus:outline-none"
              />
              <button
                type="button"
                @click="onBuscarSolicitantes"
                :disabled="cargandoSol"
                class="inline-flex shrink-0 items-center rounded-lg bg-slate-900 px-2.5 py-2 text-xs text-white hover:bg-slate-800 disabled:opacity-50"
              >
                <Loader2 v-if="cargandoSol" class="h-3.5 w-3.5 animate-spin" />
                <Search v-else class="h-3.5 w-3.5" />
              </button>
            </div>
            <ul
              v-if="solicitantes.length"
              class="absolute z-20 mt-1 max-h-48 w-full overflow-auto rounded-xl border border-slate-200 bg-white py-1 shadow-lg"
            >
              <li
                v-for="u in solicitantes"
                :key="u.ID"
                @click="seleccionarSolicitante(u)"
                class="cursor-pointer px-3 py-2 text-xs hover:bg-indigo-50"
              >
                <div class="font-medium text-slate-800">{{ u.Nombre }}</div>
                <div class="text-[11px] text-slate-500">{{ u.Clave }}</div>
              </li>
            </ul>
          </div>
        </div>

        <!-- Opciones avanzadas colapsables -->
        <div class="pt-1">
          <button
            type="button"
            @click="mostrarAvanzado = !mostrarAvanzado"
            class="inline-flex items-center gap-1.5 text-xs font-medium text-slate-500 hover:text-indigo-600"
          >
            <SlidersHorizontal class="h-3.5 w-3.5" />
            {{ mostrarAvanzado ? 'Ocultar opciones adicionales' : 'Mostrar fecha, LAB, prioridad y comentarios' }}
          </button>

          <div v-if="mostrarAvanzado" class="mt-3 grid grid-cols-1 gap-3 rounded-xl bg-slate-50 p-3 sm:grid-cols-3">
            <div class="space-y-1">
              <label class="block text-[11px] font-medium text-slate-600">Fecha OC</label>
              <input
                v-model="fechaOC"
                type="date"
                class="w-full rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs text-slate-800"
              />
            </div>
            <div class="space-y-1">
              <label class="block text-[11px] font-medium text-slate-600">LAB</label>
              <select
                v-model="labSeleccionado"
                class="w-full rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs text-slate-800"
              >
                <option v-for="l in catalogos?.labs || []" :key="l.ID" :value="l">
                  {{ l.Nombre }}
                </option>
              </select>
            </div>
            <div class="space-y-1">
              <label class="block text-[11px] font-medium text-slate-600">Prioridad</label>
              <select
                v-model="prioridadSeleccionada"
                class="w-full rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs text-slate-800"
              >
                <option v-for="pr in catalogos?.prioridades || []" :key="pr.ID" :value="pr">
                  {{ pr.Nombre }}
                </option>
              </select>
            </div>
            <div class="space-y-1 sm:col-span-3">
              <label class="block text-[11px] font-medium text-slate-600">Comentarios</label>
              <input
                v-model="comentarios"
                type="text"
                placeholder="Notas opcionales para la orden de compra..."
                class="w-full rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs text-slate-800"
              />
            </div>
          </div>
        </div>
      </section>

      <!-- Columna derecha: Requisiciones e Insumos -->
      <section class="flex flex-col rounded-2xl border border-slate-200 bg-white p-4 shadow-sm sm:p-5 lg:col-span-7">
        <div class="flex flex-wrap items-center justify-between gap-3 border-b border-slate-100 pb-3">
          <h2 class="flex items-center gap-2 text-sm font-semibold text-slate-800">
            <ClipboardList class="h-4 w-4 text-indigo-600" />
            Requisiciones Pendientes
          </h2>
          <span v-if="reqs.length" class="rounded-full bg-indigo-50 px-2.5 py-0.5 text-xs font-medium text-indigo-700">
            {{ reqs.length }} partida(s)
          </span>
        </div>

        <!-- Barra de búsqueda de requisiciones -->
        <div class="mt-4 flex flex-col gap-2 sm:flex-row">
          <input
            v-model="folioRequisicion"
            type="text"
            placeholder="Folio de requisición (ej. #84, vacío = todas)..."
            @keydown.enter.prevent="onBuscarRequisiciones"
            class="w-full flex-1 rounded-lg border border-slate-200 px-3 py-2 text-base text-slate-800 focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-100 sm:text-sm"
          />
          <button
            type="button"
            @click="onBuscarRequisiciones"
            :disabled="cargandoReqs || !ccSeleccionado"
            class="inline-flex min-h-[40px] w-full items-center justify-center gap-1.5 rounded-lg bg-indigo-600 px-4 py-2 text-xs font-semibold text-white shadow-sm transition hover:bg-indigo-700 disabled:opacity-50 sm:w-auto"
          >
            <Loader2 v-if="cargandoReqs" class="h-3.5 w-3.5 animate-spin" />
            <Search v-else class="h-3.5 w-3.5" />
            Buscar en Aryve
          </button>
        </div>

        <div v-if="reqs.length" class="mt-3 flex items-center justify-between gap-2">
          <input
            v-model="buscadorInsumo"
            type="text"
            placeholder="Filtrar partidas por insumo, clave o folio..."
            class="w-full rounded-lg border border-slate-200 bg-slate-50 px-3 py-2 text-base text-slate-700 focus:border-indigo-500 focus:bg-white focus:outline-none sm:py-1.5 sm:text-xs"
          />
          <button
            type="button"
            @click="toggleTodosFiltrados"
            class="shrink-0 rounded-lg border border-slate-200 bg-white px-2.5 py-2 text-[11px] font-medium text-slate-600 hover:bg-slate-50 md:hidden"
          >
            {{ reqsFiltradas.length > 0 && reqsFiltradas.every((r) => seleccionadosIds.has(r.id)) ? 'Desmarcar' : 'Marcar todas' }}
          </button>
        </div>

        <!-- Vista móvil (tarjetas limpias sin scroll horizontal) -->
        <div class="mt-3 space-y-2.5 md:hidden">
          <div
            v-if="!reqsFiltradas.length"
            class="rounded-xl border border-dashed border-slate-200 px-4 py-8 text-center text-xs text-slate-400"
          >
            {{
              ccSeleccionado
                ? 'Toca "Buscar en Aryve" para listar las partidas pendientes de este Centro de Costo.'
                : 'Selecciona un Centro de Costo arriba para comenzar.'
            }}
          </div>
          <div
            v-for="item in reqsFiltradas"
            :key="`m-${item.id}`"
            @click="toggleItem(item.id)"
            class="rounded-xl border p-3 transition"
            :class="seleccionadosIds.has(item.id) ? 'border-indigo-300 bg-indigo-50/50' : 'border-slate-200 bg-white'"
          >
            <div class="flex items-start gap-2.5">
              <input
                type="checkbox"
                :checked="seleccionadosIds.has(item.id)"
                @click.stop
                @change="toggleItem(item.id)"
                class="mt-0.5 h-4 w-4 shrink-0 rounded border-slate-300 text-indigo-600"
              />
              <div class="min-w-0 flex-1">
                <div class="flex items-center justify-between gap-2">
                  <span class="rounded bg-slate-100 px-1.5 py-0.5 font-mono text-[11px] font-semibold text-slate-700">
                    {{ item.folio_requisicion || `#${item.id_requisicion}` }}
                  </span>
                  <span class="font-mono text-xs font-medium text-slate-600">
                    {{ formatMoney(item.precio) }}
                  </span>
                </div>
                <p class="mt-1 text-xs font-semibold leading-snug text-slate-800">
                  {{ item.insumo_nombre }}
                </p>
                <p class="text-[11px] text-slate-400">
                  {{ item.insumo_clave }} · {{ item.unidad || 'PZA' }}
                </p>
              </div>
            </div>
            <div class="mt-2.5 grid grid-cols-2 gap-2 border-t border-slate-100 pt-2.5" @click.stop>
              <div>
                <span class="block text-[10px] font-medium uppercase text-slate-400">Pendiente</span>
                <span class="font-mono text-xs font-semibold text-slate-700">{{ item.cantidad_pendiente }}</span>
              </div>
              <div>
                <label class="block text-[10px] font-medium uppercase text-slate-400">A comprar</label>
                <input
                  v-model.number="item.cantidad_a_comprar"
                  type="number"
                  step="0.01"
                  min="0.01"
                  :max="item.cantidad_pendiente"
                  class="mt-0.5 w-full rounded-md border border-slate-200 bg-white px-2 py-1 text-right font-mono text-sm text-slate-800 focus:border-indigo-500 focus:outline-none"
                />
              </div>
            </div>
          </div>
        </div>

        <!-- Tabla desktop -->
        <div class="mt-3 hidden flex-1 overflow-auto rounded-xl border border-slate-200 md:block">
          <table class="w-full border-collapse text-left text-xs">
            <thead class="sticky top-0 bg-slate-50 text-[11px] font-semibold uppercase tracking-wide text-slate-500">
              <tr>
                <th class="w-9 px-3 py-2.5">
                  <input
                    type="checkbox"
                    :checked="reqsFiltradas.length > 0 && reqsFiltradas.every((r) => seleccionadosIds.has(r.id))"
                    @change="toggleTodosFiltrados"
                    class="h-3.5 w-3.5 rounded border-slate-300 text-indigo-600"
                  />
                </th>
                <th class="px-3 py-2.5">Requisición</th>
                <th class="px-3 py-2.5">Insumo</th>
                <th class="px-3 py-2.5 text-right">Pendiente</th>
                <th class="w-28 px-3 py-2.5 text-right">A comprar</th>
                <th class="px-3 py-2.5 text-right">Precio</th>
              </tr>
            </thead>
            <tbody class="divide-y divide-slate-100">
              <tr v-if="!reqsFiltradas.length">
                <td colspan="6" class="px-4 py-10 text-center text-slate-400">
                  {{
                    ccSeleccionado
                      ? 'Haz clic en "Buscar en Aryve" para listar las partidas pendientes de este Centro de Costo.'
                      : 'Selecciona un Centro de Costo en el panel izquierdo para comenzar.'
                  }}
                </td>
              </tr>
              <tr
                v-for="item in reqsFiltradas"
                :key="item.id"
                :class="seleccionadosIds.has(item.id) ? 'bg-indigo-50/50' : 'hover:bg-slate-50'"
              >
                <td class="px-3 py-2">
                  <input
                    type="checkbox"
                    :checked="seleccionadosIds.has(item.id)"
                    @change="toggleItem(item.id)"
                    class="h-3.5 w-3.5 rounded border-slate-300 text-indigo-600"
                  />
                </td>
                <td class="px-3 py-2 font-mono font-medium text-slate-700">
                  {{ item.folio_requisicion || `#${item.id_requisicion}` }}
                </td>
                <td class="px-3 py-2">
                  <div class="font-medium text-slate-800">{{ item.insumo_nombre }}</div>
                  <div class="text-[11px] text-slate-400">
                    {{ item.insumo_clave }} · {{ item.unidad || 'PZA' }}
                  </div>
                </td>
                <td class="px-3 py-2 text-right font-mono text-slate-600">
                  {{ item.cantidad_pendiente }}
                </td>
                <td class="px-3 py-2 text-right">
                  <input
                    v-model.number="item.cantidad_a_comprar"
                    type="number"
                    step="0.01"
                    min="0.01"
                    :max="item.cantidad_pendiente"
                    class="w-24 rounded-md border border-slate-200 px-2 py-1 text-right font-mono text-xs text-slate-800 focus:border-indigo-500 focus:outline-none"
                  />
                </td>
                <td class="px-3 py-2 text-right font-mono text-slate-600">
                  {{ formatMoney(item.precio) }}
                </td>
              </tr>
            </tbody>
          </table>
        </div>

        <!-- Footer de resumen y envío -->
        <div class="mt-4 flex flex-col gap-3 border-t border-slate-100 pt-4 sm:flex-row sm:items-center sm:justify-between">
          <div class="text-xs text-slate-600">
            <span class="font-semibold text-slate-900">{{ itemsSeleccionados.length }}</span>
            partida(s) seleccionada(s) · Subtotal estimado:
            <span class="font-mono font-semibold text-slate-900">{{ formatMoney(totalEstimado) }}</span>
            <p class="mt-0.5 text-[11px] text-slate-400">Solo guarda en la nube de Aryve (sin enviar a autorización).</p>
          </div>
          <button
            type="button"
            @click="onGenerarOC"
            :disabled="!puedeGenerar"
            class="inline-flex min-h-[44px] w-full items-center justify-center gap-2 rounded-xl bg-emerald-600 px-5 py-2.5 text-sm font-semibold text-white shadow-sm transition hover:bg-emerald-700 disabled:cursor-not-allowed disabled:opacity-50 sm:w-auto"
          >
            <Loader2 v-if="creandoOC" class="h-4 w-4 animate-spin" />
            <Sparkles v-else class="h-4 w-4" />
            {{ creandoOC ? 'Generando en Aryve...' : 'Generar Orden de Compra' }}
          </button>
        </div>
      </section>
    </div>
  </div>
</template>
