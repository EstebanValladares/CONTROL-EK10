<script setup lang="ts">
import {
  AlertOctagon,
  AlertTriangle,
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  Clock,
  Code2,
  Eye,
  Filter,
  Globe,
  RefreshCw,
  Search,
  ShieldCheck,
  Terminal,
} from 'lucide-vue-next'
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import FilterDropdown from './FilterDropdown.vue'
import {
  fetchAuditoriaSeguimiento,
  type AuditoriaEvento,
  type NivelLogger,
} from '../api'

const busqueda = ref('')
const filtroUsuario = ref('')
const filtroNivel = ref<'' | NivelLogger>('')
const filtroFecha = ref('')

const cargando = ref(false)
const errorConexion = ref<string | null>(null)
const modoDemo = ref(false)
const enVivo = ref(false)
const ultimoId = ref(0)
const expandidoId = ref<number | null>(null)
let timerLive: ReturnType<typeof setInterval> | null = null

const logs = ref<AuditoriaEvento[]>([])
const usuariosDisponibles = ref<string[]>([])

const logsDemo: AuditoriaEvento[] = [
  {
    id: 204,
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
    detalle_cambio: 'Adjunta entre 2 y 4 documentos para la orden #14864',
    nivel: 'ADVERTENCIA',
    http_status: 400,
    duracion_ms: 18,
    ip_origen: '10.10.202.84',
    mensaje_error: 'Faltó 1 archivo obligatorio (solo envió PDF, faltó XML)',
    origen_tecnico: 'OrdenesController@programarLote',
    payload_json: JSON.stringify({ empresa: 'ARYVE', cc: '599', numero_oc: 14864, monto: 15200.5, archivos: ['factura_14864.pdf'] }, null, 2),
    fecha_hora: '2026-12-28 08:52:10',
  },
  {
    id: 203,
    empresa: 'VELAS',
    centro_costos: '412',
    numero_oc: 9215,
    usuario_id: 45,
    usuario_nombre: 'YOARZIN S.',
    usuario_rol: 'Compradora',
    estado_semaforo: 'ENVIADO',
    accion: 'enviar_bi',
    rubro: 'MATERIALES',
    importe_programado: 34800.0,
    concepto: 'Envío semanal a BI',
    archivos_cantidad: 2,
    archivos_nombres: ['fac_9215.pdf', 'fac_9215.xml'],
    archivos_faltantes: 0,
    registros_capturados: 1,
    registros_totales: 1,
    detalle_cambio: 'SQLSTATE[08S01]: Comunicación con SQL Server BI (Aryve2) interrumpida por timeout',
    nivel: 'ERROR',
    http_status: 500,
    duracion_ms: 5012,
    ip_origen: '10.10.202.91',
    mensaje_error: 'SQLSTATE[08S01]: Timeout al insertar en dbo._pagos_programados (BI)',
    origen_tecnico: 'OrdenesController@enviarProgramacionBi',
    payload_json: JSON.stringify({ programacion_id: 884, empresa: 'VELAS', semana: '51-2026', total: 34800.0 }, null, 2),
    fecha_hora: '2026-12-28 08:48:33',
  },
  {
    id: 202,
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
    detalle_cambio: 'Programación #883 enviada y confirmada en BI',
    nivel: 'OK',
    http_status: 200,
    duracion_ms: 142,
    ip_origen: '10.10.202.15',
    mensaje_error: null,
    origen_tecnico: 'OrdenesController@enviarProgramacionBi',
    payload_json: JSON.stringify({ programacion_id: 883, empresa: 'ARYVE', semana: '51-2026', total: 497.23 }, null, 2),
    fecha_hora: '2026-12-28 08:20:11',
  },
]

const listaVisible = computed(() => {
  const base = modoDemo.value ? logsDemo : logs.value
  return base.filter((ev) => {
    const nivel = (ev.nivel || 'OK') as NivelLogger
    if (filtroNivel.value && nivel !== filtroNivel.value) return false
    if (filtroUsuario.value && ev.usuario_nombre !== filtroUsuario.value) return false
    if (filtroFecha.value && !ev.fecha_hora.startsWith(filtroFecha.value)) return false
    if (busqueda.value.trim()) {
      const q = busqueda.value.trim().toLowerCase()
      const texto = [
        ev.usuario_nombre,
        ev.accion,
        ev.centro_costos,
        String(ev.numero_oc),
        ev.mensaje_error || '',
        ev.origen_tecnico || '',
        ev.detalle_cambio || '',
      ]
        .join(' ')
        .toLowerCase()
      if (!texto.includes(q)) return false
    }
    return true
  })
})

const paginaActual = ref(1)
const POR_PAGINA = 20

watch([busqueda, filtroUsuario, filtroNivel, filtroFecha], () => {
  paginaActual.value = 1
})

const totalPaginas = computed(() => Math.max(1, Math.ceil(listaVisible.value.length / POR_PAGINA)))

const listaPaginada = computed(() => {
  const start = (paginaActual.value - 1) * POR_PAGINA
  return listaVisible.value.slice(start, start + POR_PAGINA)
})

const rangoMostrado = computed(() => {
  if (listaVisible.value.length === 0) return '0 de 0'
  const ini = (paginaActual.value - 1) * POR_PAGINA + 1
  const fin = Math.min(listaVisible.value.length, paginaActual.value * POR_PAGINA)
  return `${ini}–${fin} de ${listaVisible.value.length}`
})

const metricas = computed(() => {
  const base = modoDemo.value ? logsDemo : logs.value
  const errores = base.filter((e) => (e.nivel || 'OK') === 'ERROR').length
  const advertencias = base.filter((e) => (e.nivel || 'OK') === 'ADVERTENCIA').length
  const ok = base.filter((e) => (e.nivel || 'OK') === 'OK').length
  const total = base.length
  const tasa = total > 0 ? Math.round((ok / total) * 100) : 100
  return { errores, advertencias, ok, total, tasa }
})

const usuariosSelect = computed(() => {
  if (modoDemo.value) return Array.from(new Set(logsDemo.map((e) => e.usuario_nombre)))
  return usuariosDisponibles.value
})

const opcionesUsuario = computed(() => [
  { value: '', label: 'Todos los usuarios' },
  ...usuariosSelect.value.map((u) => ({ value: u, label: u })),
])

const opcionesNivel = [
  { value: '', label: 'Todos los niveles' },
  { value: 'ERROR', label: 'Solo Errores (500)' },
  { value: 'ADVERTENCIA', label: 'Solo Advertencias (400/403)' },
  { value: 'OK', label: 'Solo Confirmados (OK)' },
]

function nivelStyle(nivel?: string) {
  switch (nivel) {
    case 'ERROR':
      return {
        label: 'Error',
        badge: 'bg-rose-50 text-rose-700 border-rose-300',
        bar: 'border-l-4 border-l-rose-500',
        icon: AlertOctagon,
        iconColor: 'text-rose-500',
      }
    case 'ADVERTENCIA':
      return {
        label: 'Advertencia',
        badge: 'bg-amber-50 text-amber-800 border-amber-300',
        bar: 'border-l-4 border-l-amber-400',
        icon: AlertTriangle,
        iconColor: 'text-amber-500',
      }
    default:
      return {
        label: 'Confirmado',
        badge: 'bg-emerald-50 text-emerald-700 border-emerald-300',
        bar: 'border-l-4 border-l-emerald-500',
        icon: CheckCircle2,
        iconColor: 'text-emerald-500',
      }
  }
}

function formatPayload(raw?: string | null) {
  if (!raw) return 'Sin datos adicionales registrados.'
  try {
    return JSON.stringify(JSON.parse(raw), null, 2)
  } catch {
    return raw
  }
}

function toggleDetalle(id: number) {
  expandidoId.value = expandidoId.value === id ? null : id
}

async function cargarReporte(incremental = false) {
  if (modoDemo.value) return
  if (!incremental) cargando.value = true
  errorConexion.value = null

  try {
    const res = await fetchAuditoriaSeguimiento({
      q: busqueda.value.trim() || undefined,
      usuario: filtroUsuario.value || undefined,
      nivel: filtroNivel.value || undefined,
      fecha: filtroFecha.value || undefined,
      since_id: incremental ? ultimoId.value : undefined,
      limit: 120,
    })

    if (incremental && res.datos.length > 0) {
      const existentes = new Set(logs.value.map((e) => e.id))
      const nuevos = res.datos.filter((d) => !existentes.has(d.id))
      if (nuevos.length > 0) {
        logs.value = [...nuevos, ...logs.value].slice(0, 300)
      }
    } else if (!incremental) {
      logs.value = res.datos
    }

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
    cargarReporte(false)
    timerLive = setInterval(() => cargarReporte(true), 6000)
  } else if (timerLive) {
    clearInterval(timerLive)
    timerLive = null
  }
}

function toggleDemo() {
  modoDemo.value = !modoDemo.value
  expandidoId.value = null
  if (!modoDemo.value) cargarReporte(false)
}

onMounted(() => cargarReporte(false))
onBeforeUnmount(() => {
  if (timerLive) clearInterval(timerLive)
})
</script>

<template>
  <div class="space-y-4 w-full max-w-full overflow-x-clip">
    <!-- Tarjetas de Salud del Logger (compactas) -->
    <section class="grid grid-cols-2 lg:grid-cols-4 gap-2.5">
      <button
        type="button"
        @click="filtroNivel = filtroNivel === 'ERROR' ? '' : 'ERROR'"
        class="rounded-xl border px-3 py-2.5 text-left transition cursor-pointer bg-white"
        :class="filtroNivel === 'ERROR' ? 'border-rose-400 ring-2 ring-rose-200/60' : 'border-slate-200 hover:border-rose-300'"
      >
        <div class="flex items-center justify-between gap-1">
          <span class="text-[10px] font-bold uppercase tracking-wider text-rose-700 truncate">Errores Críticos</span>
          <AlertOctagon :size="13" class="text-rose-500 shrink-0" />
        </div>
        <p class="mt-0.5 text-xl font-extrabold text-slate-900 font-mono leading-tight">{{ metricas.errores }}</p>
        <p class="text-[10px] text-slate-500 truncate">Fallos de servidor, BI o SQLite</p>
      </button>

      <button
        type="button"
        @click="filtroNivel = filtroNivel === 'ADVERTENCIA' ? '' : 'ADVERTENCIA'"
        class="rounded-xl border px-3 py-2.5 text-left transition cursor-pointer bg-white"
        :class="filtroNivel === 'ADVERTENCIA' ? 'border-amber-400 ring-2 ring-amber-200/60' : 'border-slate-200 hover:border-amber-300'"
      >
        <div class="flex items-center justify-between gap-1">
          <span class="text-[10px] font-bold uppercase tracking-wider text-amber-700 truncate">Faltantes / Validación</span>
          <AlertTriangle :size="13" class="text-amber-500 shrink-0" />
        </div>
        <p class="mt-0.5 text-xl font-extrabold text-slate-900 font-mono leading-tight">{{ metricas.advertencias }}</p>
        <p class="text-[10px] text-slate-500 truncate">Archivos faltantes o reglas 400/403</p>
      </button>

      <button
        type="button"
        @click="filtroNivel = filtroNivel === 'OK' ? '' : 'OK'"
        class="rounded-xl border px-3 py-2.5 text-left transition cursor-pointer bg-white"
        :class="filtroNivel === 'OK' ? 'border-emerald-400 ring-2 ring-emerald-200/60' : 'border-slate-200 hover:border-emerald-300'"
      >
        <div class="flex items-center justify-between gap-1">
          <span class="text-[10px] font-bold uppercase tracking-wider text-emerald-700 truncate">Guardados OK</span>
          <CheckCircle2 :size="13" class="text-emerald-500 shrink-0" />
        </div>
        <p class="mt-0.5 text-xl font-extrabold text-slate-900 font-mono leading-tight">{{ metricas.ok }}</p>
        <p class="text-[10px] text-slate-500 truncate">Operaciones sin incidencias</p>
      </button>

      <div class="rounded-xl border border-slate-200 bg-white px-3 py-2.5">
        <div class="flex items-center justify-between gap-1">
          <span class="text-[10px] font-bold uppercase tracking-wider text-slate-600 truncate">Tasa de Éxito</span>
          <ShieldCheck :size="13" class="text-cyan-600 shrink-0" />
        </div>
        <p class="mt-0.5 text-xl font-extrabold text-slate-900 font-mono leading-tight">{{ metricas.tasa }}%</p>
        <p class="text-[10px] text-slate-500 truncate">Sobre {{ metricas.total }} eventos registrados</p>
      </div>
    </section>

    <!-- Filtros del Logger -->
    <section class="rounded-2xl border border-slate-200 bg-white p-4 shadow-xs space-y-3">
      <div class="flex flex-col md:flex-row md:items-center justify-between gap-3 min-w-0">
        <div class="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-2.5 flex-1 min-w-0 w-full">
          <div class="relative">
            <Search :size="15" class="absolute left-3 top-1/2 -translate-y-1/2 text-slate-400" />
            <input
              v-model="busqueda"
              @keyup.enter="cargarReporte(false)"
              type="text"
              placeholder="Buscar error, OC, controlador, usuario..."
              class="w-full pl-9 pr-3 py-2 text-xs rounded-xl border border-slate-200 bg-slate-50/70 text-slate-700 placeholder-slate-400 focus:outline-none focus:border-cyan-500 focus:bg-white transition"
            />
          </div>

          <FilterDropdown
            v-model="filtroUsuario"
            :options="opcionesUsuario"
            @change="cargarReporte(false)"
          >
            <template #icon>
              <Filter :size="14" class="text-slate-400 shrink-0" />
            </template>
          </FilterDropdown>

          <FilterDropdown
            v-model="filtroNivel"
            :options="opcionesNivel"
            @change="cargarReporte(false)"
          />

          <input
            v-model="filtroFecha"
            @change="cargarReporte(false)"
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

          <button
            type="button"
            @click="cargarReporte(false)"
            :disabled="cargando"
            class="px-3 py-2 rounded-xl text-xs font-semibold bg-slate-900 hover:bg-slate-800 text-white transition flex items-center gap-1.5 cursor-pointer disabled:opacity-50"
          >
            <RefreshCw :size="14" :class="cargando ? 'animate-spin' : ''" />
            <span>Actualizar</span>
          </button>
        </div>
      </div>

      <div
        v-if="errorConexion"
        class="rounded-xl border border-amber-200 bg-amber-50/80 px-3.5 py-2.5 text-xs text-amber-800"
      >
        Sin conexión con <code class="font-mono font-semibold">/api/auditoria</code> ({{ errorConexion }}).
      </div>
    </section>

    <!-- Lista Elegante de Eventos del Logger -->
    <!-- Vista Compacta Móvil (< md) -->
    <section class="md:hidden space-y-2">
      <div
        v-if="listaVisible.length === 0"
        class="rounded-2xl border border-slate-200 bg-white p-10 text-center text-xs text-slate-400 shadow-xs"
      >
        {{ cargando ? 'Consultando bitácora del servidor...' : 'No hay eventos de logger con los filtros actuales.' }}
      </div>

      <article
        v-for="ev in listaPaginada"
        :key="`mob-${ev.id}`"
        class="rounded-xl border border-slate-200 bg-white shadow-xs overflow-hidden"
        :class="nivelStyle(ev.nivel).bar"
      >
        <div @click="toggleDetalle(ev.id)" class="p-3 space-y-1.5 cursor-pointer">
          <div class="flex items-center justify-between gap-2">
            <span
              class="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] font-bold border uppercase"
              :class="nivelStyle(ev.nivel).badge"
            >
              {{ nivelStyle(ev.nivel).label }} · {{ ev.http_status || 200 }}
            </span>
            <span class="font-mono text-[10px] text-slate-400">{{ ev.fecha_hora }}</span>
          </div>
          <div class="flex items-center justify-between gap-2">
            <span class="font-mono text-xs font-bold text-slate-900 truncate">{{ ev.accion || 'evento' }}</span>
            <span v-if="ev.numero_oc > 0" class="font-mono text-[10px] px-1.5 py-0.5 rounded bg-slate-100 text-slate-700 font-semibold shrink-0">
              {{ ev.empresa }} · OC #{{ ev.numero_oc }}
            </span>
          </div>
          <p class="text-[11px] text-slate-600 line-clamp-2">
            {{ ev.mensaje_error || ev.detalle_cambio || 'Operación completada correctamente' }}
          </p>
          <div class="flex items-center justify-between text-[10px] text-slate-500">
            <span class="font-semibold text-slate-700 truncate">{{ ev.usuario_nombre }}</span>
            <span class="inline-flex items-center gap-0.5 text-slate-400 shrink-0">
              {{ expandidoId === ev.id ? 'Ocultar' : 'Detalle' }}
              <component :is="expandidoId === ev.id ? ChevronDown : ChevronRight" :size="12" />
            </span>
          </div>
        </div>

        <div
          v-if="expandidoId === ev.id"
          class="border-t border-slate-100 bg-slate-950 text-slate-200 p-3 space-y-2 text-[11px]"
        >
          <pre class="overflow-x-auto rounded-lg bg-slate-900 border border-slate-800 p-2.5 font-mono text-[10px] text-emerald-300">{{ formatPayload(ev.payload_json) }}</pre>
        </div>
      </article>
    </section>

    <!-- Tabla Elegante y Compacta (Escritorio >= md) -->
    <section class="hidden md:block rounded-2xl border border-slate-200 bg-white shadow-xs overflow-hidden">
      <div class="overflow-auto max-h-[62vh]">
        <table class="w-full text-left border-collapse">
          <thead class="sticky top-0 z-10 bg-slate-50 shadow-[0_1px_0_0_#e2e8f0]">
            <tr class="text-[10.5px] font-bold uppercase tracking-wider text-slate-500">
              <th class="px-3.5 py-2.5 whitespace-nowrap">Estado</th>
              <th class="px-3.5 py-2.5 whitespace-nowrap">Acción</th>
              <th class="px-3.5 py-2.5 whitespace-nowrap">Origen / OC</th>
              <th class="px-3.5 py-2.5">Mensaje / Detalle</th>
              <th class="px-3.5 py-2.5 whitespace-nowrap">Usuario</th>
              <th class="px-3.5 py-2.5 whitespace-nowrap">Fecha / IP</th>
              <th class="px-3.5 py-2.5 text-right whitespace-nowrap">Payload</th>
            </tr>
          </thead>
          <tbody class="divide-y divide-slate-100 text-xs">
            <tr v-if="listaVisible.length === 0">
              <td colspan="7" class="px-6 py-10 text-center text-xs text-slate-400">
                {{ cargando ? 'Consultando bitácora del servidor...' : 'No hay eventos de logger con los filtros actuales.' }}
              </td>
            </tr>

            <template v-for="ev in listaPaginada" :key="ev.id">
              <tr
                @click="toggleDetalle(ev.id)"
                class="cursor-pointer transition-colors hover:bg-slate-50/90"
                :class="[
                  nivelStyle(ev.nivel).bar,
                  expandidoId === ev.id ? 'bg-slate-50' : '',
                ]"
              >
                <td class="px-3.5 py-2 whitespace-nowrap">
                  <span
                    class="inline-flex items-center gap-1.5 px-2 py-0.5 rounded-full text-[10px] font-bold border uppercase tracking-wide"
                    :class="nivelStyle(ev.nivel).badge"
                  >
                    <component
                      :is="nivelStyle(ev.nivel).icon"
                      :size="11"
                      :class="nivelStyle(ev.nivel).iconColor"
                    />
                    {{ nivelStyle(ev.nivel).label }} · {{ ev.http_status || 200 }}
                  </span>
                </td>

                <td class="px-3.5 py-2 whitespace-nowrap">
                  <div class="font-mono text-[11.5px] font-bold text-slate-900">
                    {{ ev.accion || 'evento' }}
                  </div>
                  <div v-if="ev.duracion_ms != null" class="font-mono text-[10px] text-slate-400">
                    {{ ev.duracion_ms }} ms
                  </div>
                </td>

                <td class="px-3.5 py-2 whitespace-nowrap">
                  <span
                    v-if="ev.numero_oc > 0"
                    class="inline-flex items-center font-mono text-[11px] px-2 py-0.5 rounded-md bg-slate-100 text-slate-700 font-semibold"
                  >
                    {{ ev.empresa }} · CC {{ ev.centro_costos || '-' }} · #{{ ev.numero_oc }}
                  </span>
                  <span v-else class="text-[11px] text-slate-400">—</span>
                </td>

                <td class="px-3.5 py-2 max-w-[24rem]">
                  <p
                    class="text-xs font-medium text-slate-700 truncate"
                    :title="ev.mensaje_error || ev.detalle_cambio || 'Operación completada correctamente'"
                  >
                    {{ ev.mensaje_error || ev.detalle_cambio || 'Operación completada correctamente' }}
                  </p>
                  <p v-if="ev.origen_tecnico" class="font-mono text-[10px] text-slate-400 truncate">
                    {{ ev.origen_tecnico }}
                  </p>
                </td>

                <td class="px-3.5 py-2 whitespace-nowrap">
                  <div class="text-[11.5px] font-semibold text-slate-800">{{ ev.usuario_nombre }}</div>
                  <div class="text-[10px] text-slate-400">{{ ev.usuario_rol }}</div>
                </td>

                <td class="px-3.5 py-2 whitespace-nowrap font-mono">
                  <div class="text-[11px] text-slate-700">{{ ev.fecha_hora }}</div>
                  <div v-if="ev.ip_origen" class="text-[10px] text-slate-400">{{ ev.ip_origen }}</div>
                </td>

                <td class="px-3.5 py-2 whitespace-nowrap text-right">
                  <span class="inline-flex items-center gap-1 text-[11px] font-semibold text-slate-500 hover:text-slate-800">
                    <span>{{ expandidoId === ev.id ? 'Ocultar' : 'Ver' }}</span>
                    <component :is="expandidoId === ev.id ? ChevronDown : ChevronRight" :size="14" />
                  </span>
                </td>
              </tr>

              <!-- Inspector Expandible (Payload y Contexto Técnico) -->
              <tr v-if="expandidoId === ev.id">
                <td colspan="7" class="p-0 border-t border-slate-200">
                  <div class="bg-slate-950 text-slate-200 p-4 space-y-2.5 text-xs">
                    <div class="flex flex-wrap items-center justify-between gap-2 text-[11px] text-slate-400">
                      <span class="inline-flex items-center gap-1.5 font-semibold text-cyan-300">
                        <Code2 :size="14" />
                        Datos exactos enviados por el usuario (Payload)
                      </span>
                      <span class="font-mono">ID Evento #{{ ev.id }}</span>
                    </div>
                    <pre class="overflow-x-auto rounded-xl bg-slate-900 border border-slate-800 p-3 font-mono text-[11px] leading-relaxed text-emerald-300">{{ formatPayload(ev.payload_json) }}</pre>
                    <div v-if="ev.archivos_nombres.length > 0 || ev.archivos_faltantes > 0" class="flex flex-wrap items-center gap-2 text-[11px]">
                      <span class="text-slate-400">Archivos:</span>
                      <span
                        v-for="(nom, idx) in ev.archivos_nombres"
                        :key="idx"
                        class="px-2 py-0.5 rounded bg-slate-800 text-slate-200 font-mono"
                      >
                        {{ nom }}
                      </span>
                      <span v-if="ev.archivos_faltantes > 0" class="px-2 py-0.5 rounded bg-amber-500/20 text-amber-300 font-semibold">
                        Faltan {{ ev.archivos_faltantes }} archivo(s)
                      </span>
                    </div>
                  </div>
                </td>
              </tr>
            </template>
          </tbody>
        </table>
      </div>
    </section>

    <div
      v-if="listaVisible.length > 0"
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
  </div>
</template>
