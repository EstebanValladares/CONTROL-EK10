<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import {
  Check,
  CheckCircle2,
  ClipboardList,
  Loader2,
  RefreshCw,
  Search,
  ShoppingCart,
  SlidersHorizontal,
  Sparkles,
  X,
} from 'lucide-vue-next'
import { useAuthStore } from '../../login/store'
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
  type RequisicionDetalleItem,
} from '../../orden_compra/api'
import type { Ek9DetalleItem, Ek9Orden } from '../api'

const props = defineProps<{
  abierto: boolean
  orden: Ek9Orden
  detalles: Ek9DetalleItem[]
}>()

const emit = defineEmits<{
  cerrar: []
  generada: [payload: { folio: string; mensaje: string }]
}>()

const authStore = useAuthStore()

const catalogos = ref<CatalogosIniciales | null>(null)
const inicializando = ref(false)
const errorMsg = ref('')

// Datos de la OC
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

// Requisiciones (principal + complemento opcional para juntar en 1 sola OC)
const folioRequisicion = ref('')
const folioComplemento = ref('')
const cargandoReqs = ref(false)
const reqs = ref<RequisicionDetalleItem[]>([])
const seleccionadosIds = ref<Set<number>>(new Set())
const refTarjetaPorInsumo = ref<Record<string, number>>({})

const creandoOC = ref(false)

function limpiarCodigo(val: string | number | null | undefined): string {
  return String(val ?? '').replace(/\.0+$/, '').trim().toUpperCase()
}

function limpiarNombreProveedor(nombre: string): string {
  return (nombre || '')
    .replace(/,?\s*(S\.?\s*A\.?|S\.?\s*DE\s*R\.?\s*L\.?|DE\s*C\.?\s*V\.?)/gi, '')
    .replace(/\s+/g, ' ')
    .trim()
}

function formatMoney(val: number): string {
  return new Intl.NumberFormat('es-MX', { style: 'currency', currency: 'MXN' }).format(val || 0)
}

function formatContratacion(ct: CatalogItem): string {
  return [ct.Clave, ct.ContratistaClave, ct.ContratistaNombre || ct.Nombre || ct.Descripcion]
    .filter(Boolean)
    .join(' · ')
}

const contratacionesFiltradas = computed(() => {
  const q = contratacionQuery.value.trim().toLowerCase()
  if (!q) return contrataciones.value
  return contrataciones.value.filter((ct) => formatContratacion(ct).toLowerCase().includes(q))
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
  if (creandoOC.value || inicializando.value) return false
  if (!ccSeleccionado.value || !companiaSeleccionada.value || !proveedorSeleccionado.value) return false
  if (!tipoProcesoSeleccionado.value || !solicitanteSeleccionado.value) return false
  if (comercializadora.value && !contratacionSeleccionada.value) return false
  return itemsSeleccionados.value.length > 0
})

function calcularMapaReferenciaTarjeta(): Record<string, number> {
  const mapa: Record<string, number> = {}
  const marcados = props.detalles.filter((d) => d.marcado_listo)
  const fuente = marcados.length > 0 ? marcados : props.detalles
  for (const d of fuente) {
    const cod = limpiarCodigo(d.INSUMO)
    if (!cod) continue
    const cant = Number(d.FALTA_EN_ARYVE) > 0 ? Number(d.FALTA_EN_ARYVE) : Number(d.CANTIDAD || 0)
    if (cant > 0) {
      mapa[cod] = Number(((mapa[cod] || 0) + cant).toFixed(4))
    }
  }
  return mapa
}

async function seleccionarCC(cc: CatalogItem, autoBuscarReqs = false) {
  ccSeleccionado.value = cc
  ccQuery.value = [cc.Clave, cc.Nombre].filter(Boolean).join(' ')
  centrosCosto.value = []
  companiaSeleccionada.value = null
  contratacionSeleccionada.value = null
  contratacionQuery.value = ''
  mostrarListaContrataciones.value = false
  companias.value = []
  contrataciones.value = []

  cargandoDeps.value = true
  try {
    const deps = await getDependenciasCC(cc.ID)
    companias.value = deps.companias || []
    contrataciones.value = deps.contrataciones || []

    if (companias.value.length >= 1) {
      companiaSeleccionada.value = companias.value[0]
    }

    if (contrataciones.value.length > 0) {
      const preferida =
        contrataciones.value.find((ct) =>
          formatContratacion(ct).toUpperCase().includes('MARY EK9'),
        ) ||
        contrataciones.value.find((ct) =>
          formatContratacion(ct).toUpperCase().includes('EK9'),
        ) ||
        (contrataciones.value.length === 1 ? contrataciones.value[0] : null)
      if (preferida) {
        seleccionarContratacion(preferida)
      }
    }
  } catch (err: any) {
    errorMsg.value = err?.message || 'Error cargando compañías y contrataciones.'
  } finally {
    cargandoDeps.value = false
  }

  if (autoBuscarReqs) {
    await onBuscarRequisiciones()
  }
}

function seleccionarContratacion(ct: CatalogItem) {
  contratacionSeleccionada.value = ct
  contratacionQuery.value = formatContratacion(ct)
  mostrarListaContrataciones.value = false
}

async function onBuscarCC() {
  cargandoCC.value = true
  try {
    const { items } = await buscarCentrosCosto(ccQuery.value)
    centrosCosto.value = items || []
  } catch (err: any) {
    errorMsg.value = err?.message || 'Error buscando Centros de Costo.'
  } finally {
    cargandoCC.value = false
  }
}

async function onBuscarProveedores() {
  cargandoProv.value = true
  try {
    const { items } = await buscarProveedores(provQuery.value)
    proveedores.value = items || []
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
    solicitantes.value = items || []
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
  if (!ccSeleccionado.value) return
  errorMsg.value = ''
  cargandoReqs.value = true
  try {
    const folios: string[] = []
    for (const raw of [folioRequisicion.value, folioComplemento.value]) {
      for (const parte of String(raw || '').split(/[,;\s]+/)) {
        const clean = parte.trim()
        if (clean && !folios.includes(clean)) folios.push(clean)
      }
    }

    let items: RequisicionDetalleItem[] = []
    if (folios.length <= 1) {
      const res = await buscarRequisiciones({
        id_centro_costo: ccSeleccionado.value.ID,
        comercializadora: comercializadora.value,
        id_contratacion: contratacionSeleccionada.value?.ID ?? null,
        folio_requisicion: folios[0] || '',
      })
      items = res.items || []
    } else {
      const respuestas = await Promise.all(
        folios.map((folio) =>
          buscarRequisiciones({
            id_centro_costo: ccSeleccionado.value!.ID,
            comercializadora: comercializadora.value,
            id_contratacion: contratacionSeleccionada.value?.ID ?? null,
            folio_requisicion: folio,
          }).catch(() => ({ items: [] as RequisicionDetalleItem[] })),
        ),
      )
      const vistos = new Set<number>()
      for (const r of respuestas) {
        for (const it of r.items || []) {
          if (!vistos.has(it.id)) {
            vistos.add(it.id)
            items.push(it)
          }
        }
      }
    }

    const mapaRef = calcularMapaReferenciaTarjeta()
    refTarjetaPorInsumo.value = mapaRef
    const restantePorInsumo: Record<string, number> = { ...mapaRef }
    const nextSel = new Set<number>()

    for (const item of items) {
      const cod = limpiarCodigo(item.insumo_clave)
      if (cod && restantePorInsumo[cod] !== undefined && restantePorInsumo[cod] > 0) {
        const cantUsar = Math.min(restantePorInsumo[cod], Number(item.cantidad_pendiente || 0))
        if (cantUsar > 0) {
          item.cantidad_a_comprar = Number(cantUsar.toFixed(4))
          restantePorInsumo[cod] = Number((restantePorInsumo[cod] - cantUsar).toFixed(4))
          nextSel.add(item.id)
        }
      }
    }

    // Si ninguno coincidió por código pero filtró por folio exacto, preseleccionamos todos
    if (nextSel.size === 0 && folios.length > 0 && items.length > 0) {
      for (const item of items) nextSel.add(item.id)
    }

    reqs.value = items
    seleccionadosIds.value = nextSel
  } catch (err: any) {
    errorMsg.value = err?.message || 'No se pudieron consultar las requisiciones pendientes.'
    reqs.value = []
    seleccionadosIds.value = new Set()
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

async function inicializarDesdeTarjeta() {
  inicializando.value = true
  errorMsg.value = ''
  reqs.value = []
  seleccionadosIds.value = new Set()
  proveedorSeleccionado.value = null
  proveedores.value = []
  solicitantes.value = []
  centrosCosto.value = []

  folioRequisicion.value = (props.orden.REQUISICION_EK10 || '').trim()
  folioComplemento.value = (props.orden.COMPLEMENTO || '').trim()
  comentarios.value = `EK9 #${props.orden.NUMERO} · ${props.orden.NOMBRE || ''}`.trim()

  try {
    // 1. Catálogos base
    if (!catalogos.value) {
      const data = await getCatalogos()
      catalogos.value = data
      tipoProcesoSeleccionado.value =
        data.tipos_documento.find((t) => t.Clave === 'OC' || t.Nombre?.includes('Orden de Compra')) ||
        data.tipos_documento[0] ||
        null
      labSeleccionado.value = data.labs.find((l) => l.Clave === 'LAB-0001') || data.labs[0] || null
      prioridadSeleccionada.value =
        data.prioridades.find((p) => p.Clave === 'M') || data.prioridades[0] || null
      if (data.fecha_servidor) {
        fechaOC.value = data.fecha_servidor.slice(0, 10)
      }
    }

    // 2. Búsquedas en paralelo: CC, Proveedor y Solicitante
    const obraClave = (props.orden.CC || 'EY0').trim()
    const provBusqueda =
      (props.orden.CLAVE_PROVEEDOR || '').trim() ||
      limpiarNombreProveedor(props.orden.NOMBRE || '').split(' ').slice(0, 3).join(' ')
    const solBusqueda = (authStore.user?.nombre || '').trim().split(' ').slice(0, 2).join(' ')

    ccQuery.value = obraClave
    provQuery.value = provBusqueda
    solQuery.value = solBusqueda

    const [ccRes, provRes, solRes] = await Promise.all([
      obraClave ? buscarCentrosCosto(obraClave).catch(() => ({ items: [] })) : Promise.resolve({ items: [] }),
      provBusqueda ? buscarProveedores(provBusqueda).catch(() => ({ items: [] })) : Promise.resolve({ items: [] }),
      solBusqueda ? buscarSolicitantes(solBusqueda).catch(() => ({ items: [] })) : Promise.resolve({ items: [] }),
    ])

    // Auto-seleccionar Proveedor (con fallback a primeras 2 palabras si 3 no arrojaron resultados)
    let provItems = provRes.items || []
    if (provItems.length === 0 && !props.orden.CLAVE_PROVEEDOR) {
      const dosPalabras = limpiarNombreProveedor(props.orden.NOMBRE || '').split(' ').slice(0, 2).join(' ')
      if (dosPalabras && dosPalabras !== provBusqueda) {
        provQuery.value = dosPalabras
        const retry = await buscarProveedores(dosPalabras).catch(() => ({ items: [] }))
        provItems = retry.items || []
      }
    }
    if (provItems.length > 0) {
      const exacto =
        provItems.find(
          (p) =>
            props.orden.CLAVE_PROVEEDOR &&
            limpiarCodigo(p.Clave) === limpiarCodigo(props.orden.CLAVE_PROVEEDOR),
        ) || provItems[0]
      seleccionarProveedor(exacto)
    }

    // Auto-seleccionar Solicitante
    if (solRes.items.length > 0 && !solicitanteSeleccionado.value) {
      seleccionarSolicitante(solRes.items[0])
    }

    // Auto-seleccionar Centro de Costo + Dependencias + Requisiciones
    if (ccRes.items.length > 0) {
      const ccMatch =
        ccRes.items.find((c) => limpiarCodigo(c.Clave) === limpiarCodigo(obraClave)) || ccRes.items[0]
      await seleccionarCC(ccMatch, Boolean(folioRequisicion.value || folioComplemento.value))
    }
  } catch (err: any) {
    errorMsg.value = err?.message || 'Error precargando datos para la Orden de Compra.'
  } finally {
    inicializando.value = false
  }
}

async function onGenerarOC() {
  if (!puedeGenerar.value) return
  errorMsg.value = ''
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
    emit('generada', {
      folio: (resp.folio || '').trim(),
      mensaje: resp.mensaje || 'Orden de Compra generada correctamente.',
    })
  } catch (err: any) {
    errorMsg.value = err?.message || 'Error al generar la Orden de Compra.'
  } finally {
    creandoOC.value = false
  }
}

watch(
  () => props.abierto,
  (val) => {
    if (val) {
      void inicializarDesdeTarjeta()
    }
  },
  { immediate: true },
)
</script>

<template>
  <Teleport to="body">
    <div
      v-if="abierto"
      class="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 backdrop-blur-[2px] p-3 sm:p-5"
      @click.self="emit('cerrar')"
    >
      <div class="w-full max-w-5xl max-h-[92vh] flex flex-col rounded-2xl border border-slate-200 bg-white shadow-2xl overflow-hidden">
        <!-- Header -->
        <div class="flex items-center justify-between gap-3 px-4 sm:px-5 py-3.5 border-b border-slate-100 bg-slate-50/70">
          <div class="flex items-center gap-2.5 min-w-0">
            <div class="w-9 h-9 rounded-xl bg-indigo-600 text-white flex items-center justify-center shrink-0">
              <ShoppingCart class="w-4 h-4" />
            </div>
            <div class="min-w-0">
              <h2 class="text-sm font-extrabold text-slate-900 truncate">
                Generar OC en Aryve · {{ orden.CC || 'EY0' }} #{{ orden.NUMERO }}
              </h2>
              <p class="text-[11px] text-slate-500 truncate">
                {{ orden.NOMBRE }} · Total EK9: {{ formatMoney(orden.TOTAL) }}
              </p>
            </div>
          </div>
          <button
            type="button"
            @click="emit('cerrar')"
            class="p-1.5 rounded-lg text-slate-400 hover:text-slate-700 hover:bg-slate-200/60 cursor-pointer"
          >
            <X class="w-4 h-4" />
          </button>
        </div>

        <!-- Body -->
        <div class="flex-1 overflow-y-auto p-4 sm:p-5 space-y-4">
          <div
            v-if="inicializando"
            class="rounded-xl border border-indigo-100 bg-indigo-50/60 px-4 py-3 flex items-center gap-2.5 text-xs font-medium text-indigo-700"
          >
            <Loader2 class="w-4 h-4 animate-spin shrink-0" />
            <span>Precargando Centro de Costo, Proveedor, Contratación y partidas de la requisición...</span>
          </div>

          <div
            v-if="errorMsg"
            class="rounded-xl border border-rose-200 bg-rose-50 px-3.5 py-2.5 text-xs font-medium text-rose-700"
          >
            {{ errorMsg }}
          </div>

          <div class="grid grid-cols-1 lg:grid-cols-12 gap-4">
            <!-- Columna izquierda: Datos precargados -->
            <div class="lg:col-span-5 space-y-3 rounded-xl border border-slate-200 bg-slate-50/40 p-3.5">
              <div class="flex items-center justify-between">
                <span class="text-xs font-bold text-slate-800">Datos de la OC</span>
                <label class="inline-flex items-center gap-1.5 text-[11px] font-semibold text-slate-700 cursor-pointer">
                  <input v-model="comercializadora" type="checkbox" class="rounded accent-indigo-600" />
                  Comercializadora
                </label>
              </div>

              <!-- Centro de Costo -->
              <div class="relative space-y-1">
                <label class="block text-[11px] font-semibold text-slate-500">Centro de Costo *</label>
                <div class="flex gap-1.5">
                  <input
                    v-model="ccQuery"
                    type="text"
                    @keydown.enter.prevent="onBuscarCC"
                    class="w-full rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs text-slate-800 focus:border-indigo-500 focus:outline-none"
                  />
                  <button
                    type="button"
                    @click="onBuscarCC"
                    :disabled="cargandoCC"
                    class="px-2.5 py-1.5 rounded-lg bg-slate-900 text-white text-xs cursor-pointer disabled:opacity-50"
                  >
                    <Loader2 v-if="cargandoCC" class="w-3.5 h-3.5 animate-spin" />
                    <Search v-else class="w-3.5 h-3.5" />
                  </button>
                </div>
                <ul
                  v-if="centrosCosto.length"
                  class="absolute z-20 mt-1 max-h-44 w-full overflow-auto rounded-lg border border-slate-200 bg-white py-1 shadow-lg"
                >
                  <li
                    v-for="cc in centrosCosto"
                    :key="cc.ID"
                    @click="seleccionarCC(cc, true)"
                    class="cursor-pointer px-2.5 py-1.5 text-xs hover:bg-indigo-50"
                  >
                    <span class="font-mono font-bold text-indigo-700">{{ cc.Clave }}</span>
                    <span class="ml-1.5 text-slate-700">{{ cc.Nombre }}</span>
                  </li>
                </ul>
              </div>

              <!-- Compañía -->
              <div class="space-y-1">
                <label class="block text-[11px] font-semibold text-slate-500">
                  Compañía *
                  <span v-if="cargandoDeps" class="text-indigo-600 font-normal">(cargando...)</span>
                </label>
                <select
                  v-model="companiaSeleccionada"
                  :disabled="!companias.length"
                  class="w-full rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs text-slate-800 focus:border-indigo-500 focus:outline-none disabled:bg-slate-100"
                >
                  <option :value="null" disabled>Selecciona compañía...</option>
                  <option v-for="c in companias" :key="c.ID" :value="c">
                    {{ [c.Clave, c.Nombre].filter(Boolean).join(' ') }}
                  </option>
                </select>
              </div>

              <!-- Contratación -->
              <div v-if="comercializadora" class="relative space-y-1">
                <label class="flex items-center justify-between text-[11px] font-semibold text-slate-500">
                  <span>Contratación *</span>
                  <span v-if="contratacionSeleccionada" class="text-emerald-700 font-mono text-[10px]">✓</span>
                  <span v-else-if="!inicializando && !cargandoDeps" class="text-amber-600 text-[10px]">Falta elegir</span>
                </label>
                <input
                  v-model="contratacionQuery"
                  type="text"
                  :disabled="!contrataciones.length"
                  placeholder="Buscar contratación..."
                  @focus="mostrarListaContrataciones = true"
                  @input="mostrarListaContrataciones = true"
                  class="w-full rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs text-slate-800 focus:border-indigo-500 focus:outline-none disabled:bg-slate-100"
                />
                <ul
                  v-if="mostrarListaContrataciones && contratacionesFiltradas.length"
                  class="absolute z-20 mt-1 max-h-44 w-full overflow-auto rounded-lg border border-slate-200 bg-white py-1 shadow-lg"
                >
                  <li
                    v-for="ct in contratacionesFiltradas"
                    :key="ct.ID"
                    @click="seleccionarContratacion(ct)"
                    class="cursor-pointer px-2.5 py-1.5 text-xs hover:bg-indigo-50"
                    :class="contratacionSeleccionada?.ID === ct.ID ? 'bg-indigo-50 font-semibold text-indigo-700' : 'text-slate-700'"
                  >
                    {{ formatContratacion(ct) }}
                  </li>
                </ul>
              </div>

              <!-- Proveedor -->
              <div class="relative space-y-1">
                <label class="flex items-center justify-between text-[11px] font-semibold text-slate-500">
                  <span>Proveedor *</span>
                  <span v-if="proveedorSeleccionado" class="text-emerald-700 font-mono text-[10px]">
                    {{ proveedorSeleccionado.Clave }} ✓
                  </span>
                  <span v-else-if="!inicializando" class="text-amber-600 text-[10px]">Falta elegir</span>
                </label>
                <div class="flex gap-1.5">
                  <input
                    v-model="provQuery"
                    type="text"
                    placeholder="Buscar proveedor..."
                    @keydown.enter.prevent="onBuscarProveedores"
                    class="w-full rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs text-slate-800 focus:border-indigo-500 focus:outline-none"
                  />
                  <button
                    type="button"
                    @click="onBuscarProveedores"
                    :disabled="cargandoProv"
                    class="px-2.5 py-1.5 rounded-lg bg-slate-900 text-white text-xs cursor-pointer disabled:opacity-50"
                  >
                    <Loader2 v-if="cargandoProv" class="w-3.5 h-3.5 animate-spin" />
                    <Search v-else class="w-3.5 h-3.5" />
                  </button>
                </div>
                <ul
                  v-if="proveedores.length"
                  class="absolute z-20 mt-1 max-h-44 w-full overflow-auto rounded-lg border border-slate-200 bg-white py-1 shadow-lg"
                >
                  <li
                    v-for="p in proveedores"
                    :key="p.ID"
                    @click="seleccionarProveedor(p)"
                    class="cursor-pointer px-2.5 py-1.5 text-xs hover:bg-indigo-50"
                  >
                    <div class="font-semibold text-slate-800">{{ p.Nombre }}</div>
                    <div class="text-[10px] text-slate-500">{{ p.Clave }} · {{ p.RFC || 'Sin RFC' }}</div>
                  </li>
                </ul>
              </div>

              <!-- Solicitante -->
              <div class="relative space-y-1">
                <label class="flex items-center justify-between text-[11px] font-semibold text-slate-500">
                  <span>Solicitante *</span>
                  <span v-if="solicitanteSeleccionado" class="text-emerald-700 text-[10px]">✓</span>
                  <span v-else-if="!inicializando" class="text-amber-600 text-[10px]">Falta elegir</span>
                </label>
                <div class="flex gap-1.5">
                  <input
                    v-model="solQuery"
                    type="text"
                    placeholder="Buscar solicitante..."
                    @keydown.enter.prevent="onBuscarSolicitantes"
                    class="w-full rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs text-slate-800 focus:border-indigo-500 focus:outline-none"
                  />
                  <button
                    type="button"
                    @click="onBuscarSolicitantes"
                    :disabled="cargandoSol"
                    class="px-2.5 py-1.5 rounded-lg bg-slate-900 text-white text-xs cursor-pointer disabled:opacity-50"
                  >
                    <Loader2 v-if="cargandoSol" class="w-3.5 h-3.5 animate-spin" />
                    <Search v-else class="w-3.5 h-3.5" />
                  </button>
                </div>
                <ul
                  v-if="solicitantes.length"
                  class="absolute z-20 mt-1 max-h-40 w-full overflow-auto rounded-lg border border-slate-200 bg-white py-1 shadow-lg"
                >
                  <li
                    v-for="u in solicitantes"
                    :key="u.ID"
                    @click="seleccionarSolicitante(u)"
                    class="cursor-pointer px-2.5 py-1.5 text-xs hover:bg-indigo-50"
                  >
                    <div class="font-medium text-slate-800">{{ u.Nombre }}</div>
                    <div class="text-[10px] text-slate-500">{{ u.Clave }}</div>
                  </li>
                </ul>
              </div>

              <!-- Opciones adicionales -->
              <div class="pt-1">
                <button
                  type="button"
                  @click="mostrarAvanzado = !mostrarAvanzado"
                  class="inline-flex items-center gap-1 text-[11px] font-semibold text-slate-500 hover:text-indigo-600 cursor-pointer"
                >
                  <SlidersHorizontal class="w-3 h-3" />
                  <span>{{ mostrarAvanzado ? 'Ocultar fecha / tipo / comentarios' : 'Fecha, tipo, LAB y comentarios' }}</span>
                </button>
                <div v-if="mostrarAvanzado" class="mt-2 grid grid-cols-2 gap-2 rounded-lg bg-white border border-slate-200 p-2.5">
                  <div>
                    <label class="block text-[10px] font-semibold text-slate-500">Tipo Doc</label>
                    <select v-model="tipoProcesoSeleccionado" class="w-full rounded border border-slate-200 px-2 py-1 text-[11px]">
                      <option v-for="t in catalogos?.tipos_documento || []" :key="t.ID" :value="t">{{ t.Nombre }}</option>
                    </select>
                  </div>
                  <div>
                    <label class="block text-[10px] font-semibold text-slate-500">Fecha OC</label>
                    <input v-model="fechaOC" type="date" class="w-full rounded border border-slate-200 px-2 py-1 text-[11px]" />
                  </div>
                  <div class="col-span-2">
                    <label class="block text-[10px] font-semibold text-slate-500">Comentarios</label>
                    <input v-model="comentarios" type="text" class="w-full rounded border border-slate-200 px-2 py-1 text-[11px]" />
                  </div>
                </div>
              </div>
            </div>

            <!-- Columna derecha: Partidas de la requisición -->
            <div class="lg:col-span-7 flex flex-col rounded-xl border border-slate-200 bg-white p-3.5 space-y-3">
              <div class="flex flex-wrap items-center justify-between gap-2">
                <div class="flex items-center gap-1.5 text-xs font-bold text-slate-800">
                  <ClipboardList class="w-4 h-4 text-indigo-600" />
                  <span>Partidas de Requisición en Aryve</span>
                </div>
                <span v-if="reqs.length" class="px-2 py-0.5 rounded-full bg-indigo-50 text-indigo-700 text-[11px] font-semibold">
                  {{ itemsSeleccionados.length }} / {{ reqs.length }} seleccionadas
                </span>
              </div>

              <!-- Buscador folio requisición + complemento -->
              <div class="grid grid-cols-1 sm:grid-cols-12 gap-2">
                <input
                  v-model="folioRequisicion"
                  type="text"
                  placeholder="Requisición (ej. ADS-00000123)..."
                  @keydown.enter.prevent="onBuscarRequisiciones"
                  class="sm:col-span-5 rounded-lg border border-slate-200 bg-slate-50 px-3 py-1.5 text-xs font-mono text-slate-800 focus:border-indigo-500 focus:bg-white focus:outline-none"
                />
                <input
                  v-model="folioComplemento"
                  type="text"
                  placeholder="Complemento / 2da req (opcional)..."
                  @keydown.enter.prevent="onBuscarRequisiciones"
                  class="sm:col-span-5 rounded-lg border border-slate-200 bg-slate-50 px-3 py-1.5 text-xs font-mono text-slate-800 focus:border-indigo-500 focus:bg-white focus:outline-none"
                />
                <button
                  type="button"
                  @click="onBuscarRequisiciones"
                  :disabled="cargandoReqs || !ccSeleccionado"
                  class="sm:col-span-2 px-3 py-1.5 rounded-lg bg-indigo-600 hover:bg-indigo-700 text-white text-xs font-semibold inline-flex items-center justify-center gap-1.5 cursor-pointer disabled:opacity-50"
                >
                  <Loader2 v-if="cargandoReqs" class="w-3.5 h-3.5 animate-spin" />
                  <RefreshCw v-else class="w-3.5 h-3.5" />
                  <span>Buscar</span>
                </button>
              </div>

              <!-- Lista de partidas -->
              <div class="flex-1 max-h-[42vh] overflow-y-auto space-y-2 pr-0.5">
                <div
                  v-if="!reqs.length && !cargandoReqs"
                  class="rounded-xl border border-dashed border-slate-200 py-10 px-4 text-center text-xs text-slate-400"
                >
                  {{
                    folioRequisicion
                      ? 'No se encontraron partidas pendientes para ese folio. Verifica Comercializadora/Contratación o pulsa Buscar.'
                      : 'Ingresa un folio de requisición o pulsa Buscar para traer las partidas pendientes del CC.'
                  }}
                </div>

                <div
                  v-for="item in reqs"
                  :key="item.id"
                  @click="toggleItem(item.id)"
                  class="rounded-xl border p-2.5 transition-colors cursor-pointer"
                  :class="
                    seleccionadosIds.has(item.id)
                      ? 'border-indigo-300 bg-indigo-50/50'
                      : 'border-slate-200 bg-slate-50/40 hover:bg-slate-50'
                  "
                >
                  <div class="flex items-start justify-between gap-2">
                    <div class="flex items-start gap-2 min-w-0">
                      <button
                        type="button"
                        @click.stop="toggleItem(item.id)"
                        class="mt-0.5 w-4 h-4 rounded border flex items-center justify-center shrink-0 cursor-pointer"
                        :class="
                          seleccionadosIds.has(item.id)
                            ? 'bg-indigo-600 border-indigo-600 text-white'
                            : 'bg-white border-slate-300 text-transparent'
                        "
                      >
                        <Check class="w-3 h-3" />
                      </button>
                      <div class="min-w-0">
                        <div class="flex items-center gap-1.5 flex-wrap">
                          <span class="px-1.5 py-0.5 rounded bg-white border border-slate-200 font-mono text-[10px] font-bold text-indigo-700">
                            {{ item.insumo_clave }}
                          </span>
                          <span class="text-xs font-semibold text-slate-800 truncate">
                            {{ item.insumo_nombre }}
                          </span>
                        </div>
                        <div class="flex items-center gap-2.5 flex-wrap text-[10px] text-slate-500 mt-1">
                          <span class="font-mono">{{ item.folio_requisicion }}</span>
                          <span>Pendiente: <strong class="font-mono text-slate-700">{{ item.cantidad_pendiente }}</strong></span>
                          <span>Precio: <strong class="font-mono text-slate-700">{{ formatMoney(item.precio) }}</strong></span>
                          <span
                            v-if="refTarjetaPorInsumo[limpiarCodigo(item.insumo_clave)] !== undefined"
                            class="px-1.5 py-0.2 rounded bg-emerald-50 border border-emerald-200 text-emerald-700 font-semibold"
                          >
                            Ref. tarjeta: {{ refTarjetaPorInsumo[limpiarCodigo(item.insumo_clave)] }}
                          </span>
                        </div>
                      </div>
                    </div>

                    <div class="w-24 shrink-0" @click.stop>
                      <label class="block text-[9px] font-semibold uppercase text-slate-400 text-right">A comprar</label>
                      <input
                        v-model.number="item.cantidad_a_comprar"
                        type="number"
                        step="0.01"
                        min="0.01"
                        :max="item.cantidad_pendiente"
                        class="mt-0.5 w-full rounded-lg border border-slate-200 bg-white px-2 py-1 text-right font-mono text-xs font-bold text-slate-800 focus:border-indigo-500 focus:outline-none"
                      />
                    </div>
                  </div>
                </div>
              </div>
            </div>
          </div>
        </div>

        <!-- Footer -->
        <div class="flex flex-wrap items-center justify-between gap-3 px-4 sm:px-5 py-3 border-t border-slate-100 bg-slate-50/70">
          <div class="text-xs text-slate-600">
            Total estimado OC:
            <strong class="font-mono text-sm text-slate-900 ml-1">{{ formatMoney(totalEstimado) }}</strong>
            <span v-if="itemsSeleccionados.length" class="text-[11px] text-slate-400 ml-1.5">
              ({{ itemsSeleccionados.length }} partida{{ itemsSeleccionados.length === 1 ? '' : 's' }})
            </span>
          </div>

          <div class="flex items-center gap-2">
            <button
              type="button"
              @click="emit('cerrar')"
              class="px-3.5 py-2 rounded-xl border border-slate-200 bg-white hover:bg-slate-50 text-xs font-semibold text-slate-600 cursor-pointer"
            >
              Cancelar
            </button>
            <button
              type="button"
              @click="onGenerarOC"
              :disabled="!puedeGenerar"
              class="px-4 py-2 rounded-xl bg-indigo-600 hover:bg-indigo-700 text-white text-xs font-semibold inline-flex items-center gap-1.5 cursor-pointer disabled:opacity-45 disabled:pointer-events-none"
            >
              <Loader2 v-if="creandoOC" class="w-3.5 h-3.5 animate-spin" />
              <CheckCircle2 v-else-if="false" class="w-3.5 h-3.5" />
              <Sparkles v-else class="w-3.5 h-3.5" />
              <span>{{ creandoOC ? 'Generando OC...' : 'Generar Orden de Compra' }}</span>
            </button>
          </div>
        </div>
      </div>
    </div>
  </Teleport>
</template>
