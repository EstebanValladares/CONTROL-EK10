<script setup lang="ts">
import {
  Activity,
  Check,
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  ClipboardList,
  Clock,
  FileWarning,
  Filter,
  Layers,
  Paperclip,
  Pencil,
  RefreshCw,
  Search,
  Trash2,
  TrendingUp,
} from 'lucide-vue-next'
import FilterDropdown from '../components/FilterDropdown.vue'
import RegistroEvolucionPanel from '../components/RegistroEvolucionPanel.vue'
import RegistroReportePanel from '../components/RegistroReportePanel.vue'
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import {
  fetchAuditoriaSeguimiento,
  type AuditoriaEvento,
  type AuditoriaResumen,
  type SemaforoEstado,
} from '../api'

type TabInterna = 'seguimiento' | 'vista_2' | 'vista_3'

const tabActiva = ref<TabInterna>('seguimiento')
const modoVista = ref<'agrupado' | 'movimientos'>('agrupado')
const expandidoOcKey = ref<string | null>(null)
const paginaActual = ref(1)
const POR_PAGINA = 20

// Filtros
const busqueda = ref('')
const filtroUsuario = ref('')
const filtroEstado = ref<'' | SemaforoEstado>('')
const filtroFecha = ref('')

// Estado de datos
const cargando = ref(false)
const errorConexion = ref<string | null>(null)
const modoDemo = ref(false)
const enVivo = ref(false)
const ultimoId = ref(0)
let timerLive: ReturnType<typeof setInterval> | null = null

const eventos = ref<AuditoriaEvento[]>([])
const usuariosDisponibles = ref<string[]>([])
const resumen = ref<AuditoriaResumen>({
  guardados: 0,
  editados: 0,
  eliminados: 0,
  enviados: 0,
  total: 0,
})

const eventosDemo: AuditoriaEvento[] = [
  {
    id: 104,
    empresa: 'ARYVE',
    centro_costos: '599',
    numero_oc: 14864,
    usuario_id: 87,
    usuario_nombre: 'BERENICE R.',
    usuario_rol: 'Compradora',
    estado_semaforo: 'GUARDADO',
    accion: 'programar_lote',
    rubro: 'FIJOS',
    importe_programado: 15200.5,
    concepto: 'Est. 1 / Anticipo cimentación',
    archivos_cantidad: 1,
    archivos_nombres: ['factura_14864.pdf'],
    archivos_faltantes: 1,
    registros_capturados: 2,
    registros_totales: 5,
    detalle_cambio: 'Guardado parcial (faltan 3 registros / 1 XML)',
    fecha_hora: '2026-12-28 08:42:15',
  },
  {
    id: 103,
    empresa: 'ARYVE',
    centro_costos: '599',
    numero_oc: 14863,
    usuario_id: 87,
    usuario_nombre: 'BERENICE R.',
    usuario_rol: 'Compradora',
    estado_semaforo: 'ELIMINADO',
    accion: 'eliminar_abono',
    rubro: 'URBANIZACION',
    importe_programado: 392.0,
    concepto: 'Material hidráulico',
    archivos_cantidad: 2,
    archivos_nombres: ['fac_392.pdf', 'fac_392.xml'],
    archivos_faltantes: 0,
    registros_capturados: 1,
    registros_totales: 5,
    detalle_cambio: 'Eliminó abono guardado #412 ($392.00)',
    fecha_hora: '2026-12-28 08:40:02',
  },
  {
    id: 102,
    empresa: 'VELAS',
    centro_costos: '412',
    numero_oc: 9210,
    usuario_id: 45,
    usuario_nombre: 'YOARZIN S.',
    usuario_rol: 'Compradora',
    estado_semaforo: 'EDITADO',
    accion: 'editar_abono',
    rubro: 'EQUIPO DE ALBERCA',
    importe_programado: 8450.0,
    concepto: 'Finiquito bomba',
    archivos_cantidad: 2,
    archivos_nombres: ['cfdi_9210.pdf', 'cfdi_9210.xml'],
    archivos_faltantes: 0,
    registros_capturados: 3,
    registros_totales: 3,
    detalle_cambio: 'Importe: $8,000.00 → $8,450.00',
    fecha_hora: '2026-12-28 08:35:49',
  },
  {
    id: 101,
    empresa: 'ARYVE',
    centro_costos: '599',
    numero_oc: 14860,
    usuario_id: 12,
    usuario_nombre: 'PEDRO PEREZ',
    usuario_rol: 'Administrador',
    estado_semaforo: 'ENVIADO',
    accion: 'enviar_bi',
    rubro: 'MATERIAL HIDROSAN',
    importe_programado: 497.23,
    concepto: 'Est. 1 / Finiquito',
    archivos_cantidad: 2,
    archivos_nombres: ['hd_14860.pdf', 'hd_14860.xml'],
    archivos_faltantes: 0,
    registros_capturados: 4,
    registros_totales: 4,
    detalle_cambio: 'Enviado a BI (Sem 51-2026)',
    fecha_hora: '2026-12-28 08:20:11',
  },
]

const listaVisible = computed(() => {
  const base = modoDemo.value ? eventosDemo : eventos.value
  return base.filter((ev) => {
    if (filtroEstado.value && ev.estado_semaforo !== filtroEstado.value) return false
    if (filtroUsuario.value && ev.usuario_nombre !== filtroUsuario.value) return false
    if (filtroFecha.value && !ev.fecha_hora.startsWith(filtroFecha.value)) return false
    if (busqueda.value.trim()) {
      const q = busqueda.value.trim().toLowerCase()
      const texto = [
        ev.usuario_nombre,
        ev.empresa,
        ev.centro_costos,
        String(ev.numero_oc),
        ev.rubro,
        ev.concepto,
        ev.detalle_cambio || '',
        ...ev.archivos_nombres,
      ]
        .join(' ')
        .toLowerCase()
      if (!texto.includes(q)) return false
    }
    return true
  })
})

interface OcAgrupada {
  key: string
  empresa: string
  centro_costos: string
  numero_oc: number
  usuario_nombre: string
  usuario_rol: string
  rubro: string
  concepto: string
  importe_programado: number
  ultima_fecha: string
  archivos_nombres: string[]
  archivos_faltantes: number
  guardado: number
  editado: number
  solicitud_eliminar: number
  eliminado: number
  enviado: number
  ultimo_estado: SemaforoEstado
  eventos: AuditoriaEvento[]
}

const ocAgrupadas = computed<OcAgrupada[]>(() => {
  const mapa = new Map<string, OcAgrupada>()
  for (const ev of listaVisible.value) {
    const key =
      ev.numero_oc > 0
        ? `${ev.empresa || 'ARYVE'}-${ev.centro_costos || '-'}-${ev.numero_oc}`
        : `PROG-${ev.id}`
    let grp = mapa.get(key)
    if (!grp) {
      grp = {
        key,
        empresa: ev.empresa || 'ARYVE',
        centro_costos: ev.centro_costos || '-',
        numero_oc: ev.numero_oc,
        usuario_nombre: ev.usuario_nombre,
        usuario_rol: ev.usuario_rol,
        rubro: ev.rubro || '',
        concepto: ev.concepto || '',
        importe_programado: ev.importe_programado || 0,
        ultima_fecha: ev.fecha_hora,
        archivos_nombres: [...(ev.archivos_nombres || [])],
        archivos_faltantes: ev.archivos_faltantes || 0,
        guardado: 0,
        editado: 0,
        solicitud_eliminar: 0,
        eliminado: 0,
        enviado: 0,
        ultimo_estado: ev.estado_semaforo,
        eventos: [],
      }
      mapa.set(key, grp)
    }
    grp.eventos.push(ev)
    if (ev.fecha_hora > grp.ultima_fecha) {
      grp.ultima_fecha = ev.fecha_hora
      grp.ultimo_estado = ev.estado_semaforo
    }
    if (ev.estado_semaforo === 'GUARDADO') grp.guardado += 1
    else if (ev.estado_semaforo === 'EDITADO') grp.editado += 1
    else if (ev.estado_semaforo === 'SOLICITUD_ELIMINAR') grp.solicitud_eliminar += 1
    else if (ev.estado_semaforo === 'ELIMINADO') grp.eliminado += 1
    else if (ev.estado_semaforo === 'ENVIADO') grp.enviado += 1

    if (!grp.rubro && ev.rubro) grp.rubro = ev.rubro
    if (!grp.concepto && ev.concepto) grp.concepto = ev.concepto
    if (!grp.importe_programado && ev.importe_programado) grp.importe_programado = ev.importe_programado
    for (const nom of ev.archivos_nombres || []) {
      if (nom && !grp.archivos_nombres.includes(nom)) grp.archivos_nombres.push(nom)
    }
  }
  return Array.from(mapa.values())
})

function toggleExpandOc(key: string) {
  expandidoOcKey.value = expandidoOcKey.value === key ? null : key
}

watch([busqueda, filtroUsuario, filtroEstado, filtroFecha, modoVista], () => {
  paginaActual.value = 1
})

const totalItemsVista = computed(() =>
  modoVista.value === 'agrupado' ? ocAgrupadas.value.length : listaVisible.value.length
)

const totalPaginas = computed(() => Math.max(1, Math.ceil(totalItemsVista.value / POR_PAGINA)))

const ocAgrupadasPaginadas = computed(() => {
  const start = (paginaActual.value - 1) * POR_PAGINA
  return ocAgrupadas.value.slice(start, start + POR_PAGINA)
})

const listaVisiblePaginada = computed(() => {
  const start = (paginaActual.value - 1) * POR_PAGINA
  return listaVisible.value.slice(start, start + POR_PAGINA)
})

const rangoMostrado = computed(() => {
  if (totalItemsVista.value === 0) return '0 de 0'
  const ini = (paginaActual.value - 1) * POR_PAGINA + 1
  const fin = Math.min(totalItemsVista.value, paginaActual.value * POR_PAGINA)
  return `${ini}–${fin} de ${totalItemsVista.value}`
})

const resumenVisible = computed<AuditoriaResumen>(() => {
  if (!modoDemo.value && eventos.value.length > 0) return resumen.value
  const src = modoDemo.value ? eventosDemo : eventos.value
  return {
    guardados: src.filter((e) => e.estado_semaforo === 'GUARDADO').length,
    editados: src.filter((e) => e.estado_semaforo === 'EDITADO').length,
    solicitudes_eliminar: src.filter((e) => e.estado_semaforo === 'SOLICITUD_ELIMINAR').length,
    eliminados: src.filter((e) => e.estado_semaforo === 'ELIMINADO').length,
    enviados: src.filter((e) => e.estado_semaforo === 'ENVIADO').length,
    total: src.length,
  }
})

const usuariosSelect = computed(() => {
  if (modoDemo.value) {
    return Array.from(new Set(eventosDemo.map((e) => e.usuario_nombre)))
  }
  return usuariosDisponibles.value
})

const opcionesUsuario = computed(() => [
  { value: '', label: 'Todos los usuarios' },
  ...usuariosSelect.value.map((u) => ({ value: u, label: u })),
])

const opcionesEstado = [
  { value: '', label: 'Todos los estados' },
  { value: 'GUARDADO', label: '🟡 Guardado / En captura' },
  { value: 'EDITADO', label: '🟣 Editado' },
  { value: 'SOLICITUD_ELIMINAR', label: '🟠 Solicitud Eliminar' },
  { value: 'ELIMINADO', label: '🔴 Eliminado' },
  { value: 'ENVIADO', label: '🟢 Enviado' },
]

function badgeConfig(estado: SemaforoEstado) {
  switch (estado) {
    case 'GUARDADO':
      return {
        label: 'Guardado',
        dot: 'bg-amber-400',
        pill: 'bg-amber-50 text-amber-800 border-amber-300/80',
        row: 'bg-amber-50/35 hover:bg-amber-50/70',
      }
    case 'SOLICITUD_ELIMINAR':
      return {
        label: 'Solicitud Eliminar',
        dot: 'bg-orange-500',
        pill: 'bg-orange-50 text-orange-800 border-orange-300/80',
        row: 'bg-orange-50/35 hover:bg-orange-50/70',
      }
    case 'ELIMINADO':
      return {
        label: 'Eliminado',
        dot: 'bg-rose-500',
        pill: 'bg-rose-50 text-rose-800 border-rose-300/80',
        row: 'bg-rose-50/40 hover:bg-rose-50/75',
      }
    case 'EDITADO':
      return {
        label: 'Editado',
        dot: 'bg-purple-500',
        pill: 'bg-purple-50 text-purple-800 border-purple-300/80',
        row: 'bg-purple-50/35 hover:bg-purple-50/70',
      }
    case 'ENVIADO':
      return {
        label: 'Enviado',
        dot: 'bg-emerald-500',
        pill: 'bg-emerald-50 text-emerald-800 border-emerald-300/80',
        row: 'bg-emerald-50/30 hover:bg-emerald-50/65',
      }
  }
}

function formatMoney(val: number) {
  return (val || 0).toLocaleString('es-MX', {
    style: 'currency',
    currency: 'MXN',
    minimumFractionDigits: 2,
  })
}

async function cargarAuditoria(incremental = false) {
  if (modoDemo.value) return
  if (!incremental) cargando.value = true
  errorConexion.value = null

  try {
    const res = await fetchAuditoriaSeguimiento({
      q: busqueda.value.trim() || undefined,
      usuario: filtroUsuario.value || undefined,
      estado: filtroEstado.value || undefined,
      fecha: filtroFecha.value || undefined,
      since_id: incremental ? ultimoId.value : undefined,
      limit: 100,
    })

    if (incremental && res.datos.length > 0) {
      const existentes = new Set(eventos.value.map((e) => e.id))
      const nuevos = res.datos.filter((d) => !existentes.has(d.id))
      if (nuevos.length > 0) {
        eventos.value = [...nuevos, ...eventos.value].slice(0, 300)
      }
    } else if (!incremental) {
      eventos.value = res.datos
    }

    resumen.value = res.resumen
    usuariosDisponibles.value = res.usuarios
    if (res.ultimo_id > ultimoId.value) {
      ultimoId.value = res.ultimo_id
    }
  } catch (err) {
    errorConexion.value = err instanceof Error ? err.message : 'No se pudo conectar con /api/auditoria'
  } finally {
    cargando.value = false
  }
}

function toggleEnVivo() {
  enVivo.value = !enVivo.value
  if (enVivo.value) {
    cargarAuditoria(false)
    timerLive = setInterval(() => {
      cargarAuditoria(true)
    }, 6000)
  } else if (timerLive) {
    clearInterval(timerLive)
    timerLive = null
  }
}

function toggleDemo() {
  modoDemo.value = !modoDemo.value
  if (!modoDemo.value) {
    cargarAuditoria(false)
  }
}

onMounted(() => {
  cargarAuditoria(false)
})

onBeforeUnmount(() => {
  if (timerLive) clearInterval(timerLive)
})
</script>

<template>
  <div class="space-y-4 w-full max-w-full overflow-x-clip">
    <!-- Encabezado y Pestañas Internas (3 vistas) -->
    <section class="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs">
      <div class="flex flex-col lg:flex-row lg:items-center lg:justify-between gap-4">
        <div class="flex items-center gap-3">
          <div class="h-11 w-11 rounded-xl bg-cyan-50 text-cyan-600 border border-cyan-200/70 flex items-center justify-center shrink-0">
            <ClipboardList :size="20" :stroke-width="2.1" />
          </div>
          <div>
            <h1 class="text-lg font-bold text-slate-900">Registro OC</h1>
            <p class="text-xs text-slate-500">
              Centro de monitoreo y auditoría de movimientos en Órdenes de Compra
            </p>
          </div>
        </div>

        <!-- 3 Vistas Internas -->
        <div class="grid grid-cols-3 sm:inline-flex items-center gap-1 p-1 rounded-xl bg-slate-100 border border-slate-200/80 w-full lg:w-auto">
          <button
            type="button"
            @click="tabActiva = 'seguimiento'"
            class="px-2.5 sm:px-3.5 py-2 sm:py-1.5 rounded-lg text-xs font-semibold transition flex items-center justify-center gap-1.5 cursor-pointer"
            :class="tabActiva === 'seguimiento' ? 'bg-white text-cyan-700 shadow-xs' : 'text-slate-600 hover:text-slate-900'"
          >
            <Activity :size="14" class="shrink-0" />
            <span class="truncate">Seguimiento</span>
          </button>
          <button
            type="button"
            @click="tabActiva = 'vista_2'"
            class="px-2.5 sm:px-3.5 py-2 sm:py-1.5 rounded-lg text-xs font-semibold transition flex items-center justify-center gap-1.5 cursor-pointer"
            :class="tabActiva === 'vista_2' ? 'bg-white text-cyan-700 shadow-xs' : 'text-slate-600 hover:text-slate-900'"
          >
            <Layers :size="14" class="shrink-0" />
            <span class="truncate">Reporte</span>
          </button>
          <button
            type="button"
            @click="tabActiva = 'vista_3'"
            class="px-2.5 sm:px-3.5 py-2 sm:py-1.5 rounded-lg text-xs font-semibold transition flex items-center justify-center gap-1.5 cursor-pointer"
            :class="tabActiva === 'vista_3' ? 'bg-white text-cyan-700 shadow-xs' : 'text-slate-600 hover:text-slate-900'"
          >
            <TrendingUp :size="14" class="shrink-0" />
            <span class="truncate">Gráficas</span>
          </button>
        </div>
      </div>
    </section>

    <!-- VISTA INTERNA 1: SEGUIMIENTO -->
    <template v-if="tabActiva === 'seguimiento'">
      <!-- Semáforo Resumen Compacto (5 tarjetas) -->
      <section class="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-5 gap-2.5">
        <button
          type="button"
          @click="filtroEstado = filtroEstado === 'GUARDADO' ? '' : 'GUARDADO'"
          class="rounded-xl border px-3 py-2.5 text-left transition cursor-pointer bg-white"
          :class="filtroEstado === 'GUARDADO' ? 'border-amber-400 ring-2 ring-amber-200/60' : 'border-slate-200 hover:border-amber-300'"
        >
          <div class="flex items-center justify-between gap-1">
            <span class="text-[10px] font-bold uppercase tracking-wider text-amber-700 truncate">Guardados</span>
            <span class="h-2.5 w-2.5 rounded-full bg-amber-400 shrink-0"></span>
          </div>
          <p class="mt-0.5 text-xl font-extrabold text-slate-900 font-mono leading-tight">{{ resumenVisible.guardados }}</p>
          <p class="text-[10px] text-slate-500 truncate">Pendientes de envío</p>
        </button>

        <button
          type="button"
          @click="filtroEstado = filtroEstado === 'EDITADO' ? '' : 'EDITADO'"
          class="rounded-xl border px-3 py-2.5 text-left transition cursor-pointer bg-white"
          :class="filtroEstado === 'EDITADO' ? 'border-purple-400 ring-2 ring-purple-200/60' : 'border-slate-200 hover:border-purple-300'"
        >
          <div class="flex items-center justify-between gap-1">
            <span class="text-[10px] font-bold uppercase tracking-wider text-purple-700 truncate">Editados</span>
            <Pencil :size="13" class="text-purple-500 shrink-0" />
          </div>
          <p class="mt-0.5 text-xl font-extrabold text-slate-900 font-mono leading-tight">{{ resumenVisible.editados }}</p>
          <p class="text-[10px] text-slate-500 truncate">Modificaciones</p>
        </button>

        <button
          type="button"
          @click="filtroEstado = filtroEstado === 'SOLICITUD_ELIMINAR' ? '' : 'SOLICITUD_ELIMINAR'"
          class="rounded-xl border px-3 py-2.5 text-left transition cursor-pointer bg-white"
          :class="filtroEstado === 'SOLICITUD_ELIMINAR' ? 'border-orange-400 ring-2 ring-orange-200/60' : 'border-slate-200 hover:border-orange-300'"
        >
          <div class="flex items-center justify-between gap-1">
            <span class="text-[10px] font-bold uppercase tracking-wider text-orange-700 truncate">Solicitud Eliminar</span>
            <span class="h-2.5 w-2.5 rounded-full bg-orange-500 shrink-0"></span>
          </div>
          <p class="mt-0.5 text-xl font-extrabold text-slate-900 font-mono leading-tight">{{ resumenVisible.solicitudes_eliminar ?? 0 }}</p>
          <p class="text-[10px] text-slate-500 truncate">Peticiones de borrado</p>
        </button>

        <button
          type="button"
          @click="filtroEstado = filtroEstado === 'ELIMINADO' ? '' : 'ELIMINADO'"
          class="rounded-xl border px-3 py-2.5 text-left transition cursor-pointer bg-white"
          :class="filtroEstado === 'ELIMINADO' ? 'border-rose-400 ring-2 ring-rose-200/60' : 'border-slate-200 hover:border-rose-300'"
        >
          <div class="flex items-center justify-between gap-1">
            <span class="text-[10px] font-bold uppercase tracking-wider text-rose-700 truncate">Eliminados</span>
            <Trash2 :size="13" class="text-rose-500 shrink-0" />
          </div>
          <p class="mt-0.5 text-xl font-extrabold text-slate-900 font-mono leading-tight">{{ resumenVisible.eliminados }}</p>
          <p class="text-[10px] text-slate-500 truncate">Borrados confirmados</p>
        </button>

        <button
          type="button"
          @click="filtroEstado = filtroEstado === 'ENVIADO' ? '' : 'ENVIADO'"
          class="col-span-2 sm:col-span-1 rounded-xl border px-3 py-2.5 text-left transition cursor-pointer bg-white"
          :class="filtroEstado === 'ENVIADO' ? 'border-emerald-400 ring-2 ring-emerald-200/60' : 'border-slate-200 hover:border-emerald-300'"
        >
          <div class="flex items-center justify-between gap-1">
            <span class="text-[10px] font-bold uppercase tracking-wider text-emerald-700 truncate">Enviados a BI</span>
            <CheckCircle2 :size="13" class="text-emerald-500 shrink-0" />
          </div>
          <p class="mt-0.5 text-xl font-extrabold text-slate-900 font-mono leading-tight">{{ resumenVisible.enviados }}</p>
          <p class="text-[10px] text-slate-500 truncate">Programación confirmada</p>
        </button>
      </section>

      <!-- Barra de Filtros y Controles -->
      <section class="rounded-2xl border border-slate-200 bg-white p-4 shadow-xs space-y-3">
        <div class="flex flex-col md:flex-row md:items-center justify-between gap-3 min-w-0">
          <div class="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-2.5 flex-1 min-w-0 w-full">
            <div class="relative">
              <Search :size="15" class="absolute left-3 top-1/2 -translate-y-1/2 text-slate-400" />
              <input
                v-model="busqueda"
                @keyup.enter="cargarAuditoria(false)"
                type="text"
                placeholder="Buscar OC, CC, usuario, archivo..."
                class="w-full pl-9 pr-3 py-2 text-xs rounded-xl border border-slate-200 bg-slate-50/70 text-slate-700 placeholder-slate-400 focus:outline-none focus:border-cyan-500 focus:bg-white transition"
              />
            </div>

            <FilterDropdown
              v-model="filtroUsuario"
              :options="opcionesUsuario"
              @change="cargarAuditoria(false)"
            >
              <template #icon>
                <Filter :size="14" class="text-slate-400 shrink-0" />
              </template>
            </FilterDropdown>

            <FilterDropdown
              v-model="filtroEstado"
              :options="opcionesEstado"
              @change="cargarAuditoria(false)"
            />

            <input
              v-model="filtroFecha"
              @change="cargarAuditoria(false)"
              type="date"
              class="w-full px-3 py-2 text-xs rounded-xl border border-slate-200 bg-slate-50/70 text-slate-700 focus:outline-none focus:border-cyan-500 focus:bg-white transition"
            />
          </div>

          <div class="flex flex-wrap items-center gap-2 shrink-0">
            <button
              type="button"
              @click="toggleEnVivo"
              class="px-3 py-2 rounded-xl text-xs font-semibold border transition flex items-center gap-1.5 cursor-pointer"
              :class="enVivo ? 'bg-emerald-50 text-emerald-700 border-emerald-300' : 'bg-slate-50 text-slate-600 border-slate-200 hover:bg-slate-100'"
            >
              <span class="h-2 w-2 rounded-full" :class="enVivo ? 'bg-emerald-500 animate-pulse' : 'bg-slate-400'"></span>
              <span>{{ enVivo ? 'En vivo' : 'Pausado' }}</span>
            </button>

            <div class="inline-flex rounded-xl bg-slate-100 p-0.5 border border-slate-200 text-[11px] font-semibold">
              <button
                type="button"
                @click="modoVista = 'agrupado'"
                class="px-2.5 py-1.5 rounded-lg transition cursor-pointer"
                :class="modoVista === 'agrupado' ? 'bg-white text-slate-900 shadow-xs' : 'text-slate-500 hover:text-slate-800'"
              >
                Por OC
              </button>
              <button
                type="button"
                @click="modoVista = 'movimientos'"
                class="px-2.5 py-1.5 rounded-lg transition cursor-pointer"
                :class="modoVista === 'movimientos' ? 'bg-white text-slate-900 shadow-xs' : 'text-slate-500 hover:text-slate-800'"
              >
                Movimientos
              </button>
            </div>

            <button
              type="button"
              @click="cargarAuditoria(false)"
              :disabled="cargando"
              class="px-3 py-2 rounded-xl text-xs font-semibold bg-cyan-600 hover:bg-cyan-700 text-white transition flex items-center gap-1.5 cursor-pointer disabled:opacity-50"
            >
              <RefreshCw :size="14" :class="cargando ? 'animate-spin' : ''" />
              <span>Actualizar</span>
            </button>
          </div>
        </div>

        <div
          v-if="errorConexion"
          class="rounded-xl border border-amber-200 bg-amber-50/80 px-3.5 py-2.5 text-xs text-amber-800 flex items-center justify-between gap-2"
        >
          <span>
            Sin conexión con <code class="font-mono font-semibold">/api/auditoria</code> ({{ errorConexion }}).
          </span>
        </div>
      </section>

      <!-- Vista Agrupada por OC (1 fila = todo el proceso de la OC) -->
      <template v-if="modoVista === 'agrupado'">
        <!-- Móvil (< md) -->
        <section class="md:hidden space-y-2.5">
          <div
            v-if="ocAgrupadas.length === 0"
            class="rounded-2xl border border-slate-200 bg-white p-8 text-center text-xs text-slate-400 shadow-xs"
          >
            {{ cargando ? 'Cargando movimientos...' : 'No hay registros que coincidan con los filtros.' }}
          </div>

          <article
            v-for="g in ocAgrupadasPaginadas"
            :key="`mob-grp-${g.key}`"
            class="rounded-2xl border border-slate-200 bg-white p-3.5 shadow-xs space-y-2.5"
          >
            <div @click="toggleExpandOc(g.key)" class="space-y-2 cursor-pointer">
              <div class="flex items-center justify-between gap-2">
                <div class="flex items-center gap-1.5 min-w-0">
                  <span class="font-mono text-xs font-extrabold px-2 py-0.5 rounded-lg bg-slate-900 text-white shrink-0">
                    {{ g.numero_oc > 0 ? `OC #${g.numero_oc}` : 'Envío BI' }}
                  </span>
                  <span class="text-[11px] font-semibold text-slate-600 truncate">
                    {{ g.empresa }} · CC {{ g.centro_costos }}
                  </span>
                </div>
                <span class="font-mono text-xs font-extrabold text-slate-900 shrink-0">
                  {{ formatMoney(g.importe_programado) }}
                </span>
              </div>

              <div class="flex items-center justify-between text-[11px] text-slate-500">
                <span class="font-semibold text-slate-700 truncate">{{ g.usuario_nombre }}</span>
                <span class="font-mono text-[10px] shrink-0">{{ g.ultima_fecha }}</span>
              </div>

              <!-- 5 etapas (solo resalta el último estado vigente de la OC) -->
              <div class="grid grid-cols-5 gap-1 pt-1 border-t border-slate-100 text-[9.5px] font-bold">
                <div
                  class="flex items-center justify-center gap-0.5 py-1 rounded-lg border"
                  :class="g.ultimo_estado === 'GUARDADO' ? 'bg-amber-50 border-amber-200 text-amber-800' : 'bg-slate-50 border-slate-100 text-slate-300'"
                >
                  <Check v-if="g.ultimo_estado === 'GUARDADO'" :size="10" />
                  <span>Guard.</span>
                </div>
                <div
                  class="flex items-center justify-center gap-0.5 py-1 rounded-lg border"
                  :class="g.ultimo_estado === 'EDITADO' ? 'bg-violet-50 border-violet-200 text-violet-800' : 'bg-slate-50 border-slate-100 text-slate-300'"
                >
                  <Check v-if="g.ultimo_estado === 'EDITADO'" :size="10" />
                  <span>Edit.</span>
                </div>
                <div
                  class="flex items-center justify-center gap-0.5 py-1 rounded-lg border"
                  :class="g.ultimo_estado === 'SOLICITUD_ELIMINAR' ? 'bg-orange-50 border-orange-200 text-orange-800' : 'bg-slate-50 border-slate-100 text-slate-300'"
                >
                  <Check v-if="g.ultimo_estado === 'SOLICITUD_ELIMINAR'" :size="10" />
                  <span>Sol.El.</span>
                </div>
                <div
                  class="flex items-center justify-center gap-0.5 py-1 rounded-lg border"
                  :class="g.ultimo_estado === 'ELIMINADO' ? 'bg-rose-50 border-rose-200 text-rose-800' : 'bg-slate-50 border-slate-100 text-slate-300'"
                >
                  <Check v-if="g.ultimo_estado === 'ELIMINADO'" :size="10" />
                  <span>Elim.</span>
                </div>
                <div
                  class="flex items-center justify-center gap-0.5 py-1 rounded-lg border"
                  :class="g.ultimo_estado === 'ENVIADO' ? 'bg-emerald-50 border-emerald-200 text-emerald-800' : 'bg-slate-50 border-slate-100 text-slate-300'"
                >
                  <Check v-if="g.ultimo_estado === 'ENVIADO'" :size="10" />
                  <span>Env.</span>
                </div>
              </div>
            </div>

            <div v-if="expandidoOcKey === g.key" class="pt-2 border-t border-slate-100 space-y-1.5">
              <div
                v-for="ev in g.eventos"
                :key="ev.id"
                class="flex items-center justify-between gap-2 text-[11px] bg-slate-50 rounded-lg px-2.5 py-1.5"
              >
                <span class="font-bold text-slate-700">{{ badgeConfig(ev.estado_semaforo).label }}</span>
                <span class="text-slate-500 truncate flex-1">{{ ev.detalle_cambio || ev.accion }}</span>
                <span class="font-mono text-[10px] text-slate-400 shrink-0">{{ ev.fecha_hora.slice(11) }}</span>
              </div>
            </div>
          </article>
        </section>

        <!-- Escritorio (>= md): Tabla Matriz por OC -->
        <section class="hidden md:block rounded-2xl border border-slate-200 bg-white shadow-xs overflow-hidden">
          <div class="overflow-auto max-h-[62vh]">
            <table class="w-full text-left border-collapse">
              <thead class="sticky top-0 z-10 bg-slate-50 shadow-[0_1px_0_0_#e2e8f0]">
                <tr class="text-[10.5px] font-bold uppercase tracking-wider text-slate-500">
                  <th class="px-4 py-3 whitespace-nowrap">CC / OC</th>
                  <th class="px-4 py-3 whitespace-nowrap">Usuario</th>
                  <th class="px-4 py-3">Concepto / Rubro</th>
                  <th class="px-3 py-3 text-center whitespace-nowrap">Guardado</th>
                  <th class="px-3 py-3 text-center whitespace-nowrap">Editado</th>
                  <th class="px-3 py-3 text-center whitespace-nowrap">Solicitud Eliminar</th>
                  <th class="px-3 py-3 text-center whitespace-nowrap">Eliminado</th>
                  <th class="px-3 py-3 text-center whitespace-nowrap">Enviado</th>
                  <th class="px-4 py-3 text-right whitespace-nowrap">Importe</th>
                  <th class="px-4 py-3 whitespace-nowrap">Archivos</th>
                  <th class="px-4 py-3 whitespace-nowrap">Último Mov.</th>
                </tr>
              </thead>
              <tbody class="divide-y divide-slate-100 text-xs">
                <tr v-if="ocAgrupadas.length === 0">
                  <td colspan="11" class="px-6 py-12 text-center text-slate-400">
                    {{ cargando ? 'Cargando movimientos...' : 'No hay registros que coincidan con los filtros.' }}
                  </td>
                </tr>

                <template v-for="g in ocAgrupadasPaginadas" :key="g.key">
                  <tr
                    @click="toggleExpandOc(g.key)"
                    class="cursor-pointer transition-colors hover:bg-slate-50/90"
                    :class="expandidoOcKey === g.key ? 'bg-slate-50' : ''"
                  >
                    <td class="px-4 py-2.5 whitespace-nowrap">
                      <div class="flex items-center gap-2">
                        <component
                          :is="expandidoOcKey === g.key ? ChevronDown : ChevronRight"
                          :size="14"
                          class="text-slate-400 shrink-0"
                        />
                        <div>
                          <div class="font-mono text-xs font-extrabold text-slate-900">
                            {{ g.numero_oc > 0 ? `#${g.numero_oc}` : 'Envío BI' }}
                          </div>
                          <div class="text-[10.5px] font-semibold text-slate-500">
                            {{ g.empresa }} · CC {{ g.centro_costos }}
                          </div>
                        </div>
                      </div>
                    </td>

                    <td class="px-4 py-2.5 whitespace-nowrap">
                      <div class="font-semibold text-slate-800">{{ g.usuario_nombre }}</div>
                      <div class="text-[10.5px] text-slate-400">{{ g.usuario_rol }}</div>
                    </td>

                    <td class="px-4 py-2.5 max-w-[220px]">
                      <p class="text-xs font-medium text-slate-800 truncate" :title="g.concepto">{{ g.concepto || '-' }}</p>
                      <span v-if="g.rubro" class="inline-block mt-0.5 px-1.5 py-0.5 rounded bg-slate-100 text-slate-600 text-[10px] font-semibold">
                        {{ g.rubro }}
                      </span>
                    </td>

                    <!-- 5 Columnas de Proceso (solo marca el último estado actual) -->
                    <td class="px-3 py-2.5 text-center">
                      <span
                        v-if="g.ultimo_estado === 'GUARDADO'"
                        class="inline-flex items-center justify-center w-6 h-6 rounded-full bg-amber-100 text-amber-700 border border-amber-300 font-bold"
                        title="Estado actual: Guardado"
                      >
                        <Check :size="13" />
                      </span>
                      <span v-else class="inline-block w-2.5 h-2.5 rounded-full bg-slate-200"></span>
                    </td>

                    <td class="px-3 py-2.5 text-center">
                      <span
                        v-if="g.ultimo_estado === 'EDITADO'"
                        class="inline-flex items-center justify-center w-6 h-6 rounded-full bg-violet-100 text-violet-700 border border-violet-300 font-bold"
                        title="Estado actual: Editado"
                      >
                        <Check :size="13" />
                      </span>
                      <span v-else class="inline-block w-2.5 h-2.5 rounded-full bg-slate-200"></span>
                    </td>

                    <td class="px-3 py-2.5 text-center">
                      <span
                        v-if="g.ultimo_estado === 'SOLICITUD_ELIMINAR'"
                        class="inline-flex items-center justify-center w-6 h-6 rounded-full bg-orange-100 text-orange-700 border border-orange-300 font-bold"
                        title="Estado actual: Solicitud Eliminar"
                      >
                        <Check :size="13" />
                      </span>
                      <span v-else class="inline-block w-2.5 h-2.5 rounded-full bg-slate-200"></span>
                    </td>

                    <td class="px-3 py-2.5 text-center">
                      <span
                        v-if="g.ultimo_estado === 'ELIMINADO'"
                        class="inline-flex items-center justify-center w-6 h-6 rounded-full bg-rose-100 text-rose-700 border border-rose-300 font-bold"
                        title="Estado actual: Eliminado"
                      >
                        <Check :size="13" />
                      </span>
                      <span v-else class="inline-block w-2.5 h-2.5 rounded-full bg-slate-200"></span>
                    </td>

                    <td class="px-3 py-2.5 text-center">
                      <span
                        v-if="g.ultimo_estado === 'ENVIADO'"
                        class="inline-flex items-center justify-center w-6 h-6 rounded-full bg-emerald-100 text-emerald-700 border border-emerald-300 font-bold"
                        title="Estado actual: Enviado a BI"
                      >
                        <Check :size="13" />
                      </span>
                      <span v-else class="inline-block w-2.5 h-2.5 rounded-full bg-slate-200"></span>
                    </td>

                    <td class="px-4 py-2.5 whitespace-nowrap text-right font-mono font-bold text-slate-900">
                      {{ formatMoney(g.importe_programado) }}
                    </td>

                    <td class="px-4 py-2.5 whitespace-nowrap">
                      <span class="inline-flex items-center gap-1 px-2 py-0.5 rounded-md bg-slate-100 text-slate-700 font-semibold text-[11px]">
                        <Paperclip :size="11" />
                        {{ g.archivos_nombres.length }}
                      </span>
                    </td>

                    <td class="px-4 py-2.5 whitespace-nowrap font-mono text-[11px] text-slate-500">
                      <div>{{ g.ultima_fecha }}</div>
                      <div class="text-[10px] text-slate-400">{{ g.eventos.length }} mov.</div>
                    </td>
                  </tr>

                  <!-- Línea de tiempo expandible de esa OC -->
                  <tr v-if="expandidoOcKey === g.key">
                    <td colspan="11" class="bg-slate-50/80 px-6 py-3 border-t border-slate-200">
                      <div class="space-y-1.5">
                        <p class="text-[10.5px] font-bold uppercase tracking-wider text-slate-500 mb-2">
                          Historial de movimientos ({{ g.eventos.length }})
                        </p>
                        <div
                          v-for="ev in g.eventos"
                          :key="ev.id"
                          class="flex flex-wrap items-center justify-between gap-3 rounded-xl bg-white border border-slate-200/80 px-3 py-2 text-xs"
                        >
                          <div class="flex items-center gap-2.5 min-w-0">
                            <span
                              class="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] font-bold border"
                              :class="badgeConfig(ev.estado_semaforo).pill"
                            >
                              <span class="h-1.5 w-1.5 rounded-full" :class="badgeConfig(ev.estado_semaforo).dot"></span>
                              {{ badgeConfig(ev.estado_semaforo).label }}
                            </span>
                            <span class="font-semibold text-slate-700">{{ ev.usuario_nombre }}</span>
                            <span class="text-slate-500 truncate">{{ ev.detalle_cambio || ev.accion }}</span>
                          </div>
                          <div class="flex items-center gap-3 shrink-0 font-mono text-[11px] text-slate-500">
                            <span v-if="ev.archivos_nombres.length">{{ ev.archivos_nombres.join(', ') }}</span>
                            <span>{{ ev.fecha_hora }}</span>
                          </div>
                        </div>
                      </div>
                    </td>
                  </tr>
                </template>
              </tbody>
            </table>
          </div>
        </section>
      </template>

      <!-- Vista Plana Movimientos (opcional) -->
      <template v-else>
      <!-- Vista Móvil (Tarjetas compactas para teléfono) -->
      <section class="md:hidden space-y-2.5">
        <div
          v-if="listaVisible.length === 0"
          class="rounded-2xl border border-slate-200 bg-white p-8 text-center text-xs text-slate-400 shadow-xs"
        >
          {{ cargando ? 'Cargando movimientos...' : 'No hay registros que coincidan con los filtros.' }}
        </div>

        <article
          v-for="ev in listaVisiblePaginada"
          :key="`mob-${ev.id}`"
          class="rounded-2xl border border-slate-200 bg-white p-4 shadow-xs space-y-2.5"
          :class="badgeConfig(ev.estado_semaforo).row"
        >
          <div class="flex items-center justify-between gap-2">
            <span
              class="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-[11px] font-bold border"
              :class="badgeConfig(ev.estado_semaforo).pill"
            >
              <span class="h-2 w-2 rounded-full" :class="badgeConfig(ev.estado_semaforo).dot"></span>
              {{ badgeConfig(ev.estado_semaforo).label }}
            </span>

            <span class="font-mono text-sm font-extrabold text-slate-900">
              {{ formatMoney(ev.importe_programado) }}
            </span>
          </div>

          <div class="flex items-center justify-between gap-2">
            <div>
              <p class="text-xs font-bold text-slate-900">{{ ev.usuario_nombre }}</p>
              <p class="text-[11px] text-slate-500">{{ ev.usuario_rol }} · {{ ev.empresa }} CC {{ ev.centro_costos || '-' }}</p>
            </div>
            <span class="font-mono text-xs font-bold px-2 py-0.5 rounded-lg bg-white/90 border border-slate-200 text-slate-800">
              OC #{{ ev.numero_oc }}
            </span>
          </div>

          <div class="flex flex-wrap items-center gap-1.5 text-[11px]">
            <span class="px-2 py-0.5 rounded bg-slate-100 text-slate-700 font-semibold">{{ ev.rubro || '-' }}</span>
            <span class="text-slate-600 truncate max-w-full">{{ ev.concepto || '-' }}</span>
          </div>

          <div class="flex flex-wrap items-center gap-1.5 pt-1 border-t border-slate-200/60">
            <span class="inline-flex items-center gap-1 px-2 py-0.5 rounded-md bg-white border border-slate-200 text-slate-700 font-semibold text-[11px]">
              <Paperclip :size="11" />
              {{ ev.archivos_cantidad }} archivo(s)
            </span>
            <span
              v-if="ev.archivos_faltantes > 0"
              class="inline-flex items-center gap-1 px-2 py-0.5 rounded-md bg-amber-100 text-amber-800 font-semibold text-[11px]"
            >
              <FileWarning :size="11" />
              Falta {{ ev.archivos_faltantes }}
            </span>
            <span v-if="ev.registros_totales > 0" class="text-[11px] font-semibold text-slate-700 ml-auto">
              {{ ev.registros_capturados }}/{{ ev.registros_totales }} reg.
            </span>
          </div>

          <div v-if="ev.archivos_nombres.length > 0" class="flex flex-wrap gap-1">
            <span
              v-for="(nombre, idx) in ev.archivos_nombres"
              :key="idx"
              class="text-[10px] font-mono text-slate-500 bg-white/90 border border-slate-200 rounded px-1.5 py-0.5 truncate max-w-[160px]"
            >
              {{ nombre }}
            </span>
          </div>

          <div class="flex items-center justify-between text-[10px] text-slate-500 pt-0.5">
            <span class="truncate pr-2">{{ ev.detalle_cambio || '' }}</span>
            <span class="font-mono shrink-0">{{ ev.fecha_hora }}</span>
          </div>
        </article>
      </section>

      <!-- Tabla de Detalle (Escritorio) -->
      <section class="hidden md:block rounded-2xl border border-slate-200 bg-white shadow-xs overflow-hidden">
        <div class="overflow-auto max-h-[62vh]">
          <table class="w-full text-left border-collapse">
            <thead class="sticky top-0 z-10 bg-slate-50 shadow-[0_1px_0_0_#e2e8f0]">
              <tr class="text-[11px] font-bold uppercase tracking-wider text-slate-500">
                <th class="px-4 py-3">Estado</th>
                <th class="px-4 py-3">Usuario</th>
                <th class="px-4 py-3">CC</th>
                <th class="px-4 py-3">OC</th>
                <th class="px-4 py-3">Fecha y Hora</th>
                <th class="px-4 py-3">Rubro</th>
                <th class="px-4 py-3 text-right">Importe Prog.</th>
                <th class="px-4 py-3">Concepto</th>
                <th class="px-4 py-3">Archivos</th>
                <th class="px-4 py-3">Registros / Detalle</th>
              </tr>
            </thead>
            <tbody class="divide-y divide-slate-100 text-xs">
              <tr v-if="listaVisible.length === 0">
                <td colspan="10" class="px-6 py-12 text-center text-slate-400">
                  {{ cargando ? 'Cargando movimientos...' : 'No hay registros que coincidan con los filtros.' }}
                </td>
              </tr>

              <tr
                v-for="ev in listaVisiblePaginada"
                :key="ev.id"
                class="transition-colors"
                :class="badgeConfig(ev.estado_semaforo).row"
              >
                <td class="px-4 py-3 whitespace-nowrap">
                  <span
                    class="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-[11px] font-bold border"
                    :class="badgeConfig(ev.estado_semaforo).pill"
                  >
                    <span class="h-2 w-2 rounded-full" :class="badgeConfig(ev.estado_semaforo).dot"></span>
                    {{ badgeConfig(ev.estado_semaforo).label }}
                  </span>
                </td>

                <td class="px-4 py-3 whitespace-nowrap">
                  <div class="font-semibold text-slate-800">{{ ev.usuario_nombre }}</div>
                  <div class="text-[11px] text-slate-500">{{ ev.usuario_rol }}</div>
                </td>

                <td class="px-4 py-3 whitespace-nowrap font-mono text-slate-700">
                  <span class="font-semibold">{{ ev.centro_costos || '-' }}</span>
                  <span class="block text-[10px] text-slate-400">{{ ev.empresa }}</span>
                </td>

                <td class="px-4 py-3 whitespace-nowrap font-mono font-bold text-slate-900">
                  #{{ ev.numero_oc }}
                </td>

                <td class="px-4 py-3 whitespace-nowrap text-slate-600 font-mono text-[11px]">
                  <span class="inline-flex items-center gap-1">
                    <Clock :size="12" class="text-slate-400" />
                    {{ ev.fecha_hora }}
                  </span>
                </td>

                <td class="px-4 py-3 whitespace-nowrap">
                  <span class="px-2 py-0.5 rounded-md bg-slate-100 text-slate-700 font-medium text-[11px]">
                    {{ ev.rubro || '-' }}
                  </span>
                </td>

                <td class="px-4 py-3 whitespace-nowrap text-right font-mono font-bold text-slate-900">
                  {{ formatMoney(ev.importe_programado) }}
                </td>

                <td class="px-4 py-3 max-w-[220px]">
                  <p class="text-slate-700 truncate" :title="ev.concepto">{{ ev.concepto || '-' }}</p>
                </td>

                <td class="px-4 py-3 min-w-[180px]">
                  <div class="flex items-center gap-1.5">
                    <span class="inline-flex items-center gap-1 px-2 py-0.5 rounded-md bg-slate-100 text-slate-700 font-semibold text-[11px]">
                      <Paperclip :size="11" />
                      {{ ev.archivos_cantidad }}
                    </span>
                    <span
                      v-if="ev.archivos_faltantes > 0"
                      class="inline-flex items-center gap-1 px-2 py-0.5 rounded-md bg-amber-100 text-amber-800 font-semibold text-[11px]"
                    >
                      <FileWarning :size="11" />
                      Falta {{ ev.archivos_faltantes }}
                    </span>
                  </div>
                  <div v-if="ev.archivos_nombres.length > 0" class="mt-1 flex flex-wrap gap-1">
                    <span
                      v-for="(nombre, idx) in ev.archivos_nombres"
                      :key="idx"
                      class="text-[10px] font-mono text-slate-500 bg-white/80 border border-slate-200 rounded px-1.5 py-0.5 truncate max-w-[140px]"
                      :title="nombre"
                    >
                      {{ nombre }}
                    </span>
                  </div>
                </td>

                <td class="px-4 py-3 min-w-[180px]">
                  <div v-if="ev.registros_totales > 0" class="text-[11px] font-semibold text-slate-700">
                    {{ ev.registros_capturados }} de {{ ev.registros_totales }} registros
                  </div>
                  <div v-if="ev.detalle_cambio" class="text-[11px] text-slate-500 mt-0.5">
                    {{ ev.detalle_cambio }}
                  </div>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </section>
      </template>

      <!-- Barra de Paginación (Móvil y Escritorio) -->
      <div
        v-if="totalItemsVista > 0"
        class="flex flex-col sm:flex-row items-center justify-between gap-2 rounded-2xl border border-slate-200 bg-white px-4 py-2.5 text-xs shadow-xs"
      >
        <span class="text-slate-500">
          Mostrando <strong class="text-slate-800">{{ rangoMostrado }}</strong> · Página {{ paginaActual }} de {{ totalPaginas }}
        </span>
        <div class="flex items-center gap-2 w-full sm:w-auto justify-center">
          <button
            type="button"
            :disabled="paginaActual <= 1"
            @click="paginaActual -= 1"
            class="flex-1 sm:flex-initial px-3 py-1.5 rounded-xl border border-slate-200 bg-slate-50 hover:bg-slate-100 disabled:opacity-40 disabled:cursor-not-allowed text-slate-700 font-semibold cursor-pointer"
          >
            ← Anterior
          </button>
          <button
            type="button"
            :disabled="paginaActual >= totalPaginas"
            @click="paginaActual += 1"
            class="flex-1 sm:flex-initial px-3 py-1.5 rounded-xl border border-slate-200 bg-slate-50 hover:bg-slate-100 disabled:opacity-40 disabled:cursor-not-allowed text-slate-700 font-semibold cursor-pointer"
          >
            Siguiente →
          </button>
        </div>
      </div>
    </template>

    <!-- VISTA INTERNA 2: REPORTE (LOGGER) -->
    <RegistroReportePanel v-else-if="tabActiva === 'vista_2'" />

    <!-- VISTA INTERNA 3: EVOLUCIÓN SEMANAL -->
    <RegistroEvolucionPanel v-else />
  </div>
</template>
