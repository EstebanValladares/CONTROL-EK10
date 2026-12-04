<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref } from 'vue'
import { FileText, Layers, Map, Maximize2, Minimize2, Sparkles, TrendingUp, X } from 'lucide-vue-next'

type ConsultaId = 'CHAT' | 'MAPEO' | 'ESCALATORIAS' | 'OC_CONTRATOS'

interface ConsultaItem {
  id: ConsultaId
  nombre: string
  subtitulo: string
  badge: string
  descripcion: string
  accentClass: string
  badgeClass: string
}

const menuAbierto = ref(false)
const consultaActiva = ref<ConsultaItem | null>(null)
const maximizada = ref(false)
const wrapperRef = ref<HTMLElement | null>(null)

const catalogo: ConsultaItem[] = [
  {
    id: 'CHAT',
    nombre: 'Chat de Equipo',
    subtitulo: 'Mensajería rápida interna EK10',
    badge: 'Equipo',
    descripcion: 'Canal directo del equipo para coordinar altas, incidencias y seguimiento en tiempo real.',
    accentClass: 'hover:text-indigo-600',
    badgeClass: 'bg-indigo-50 text-indigo-600 border-indigo-200',
  },
  {
    id: 'MAPEO',
    nombre: 'Mapeo de Lotes',
    subtitulo: 'Catálogo Maestro Enkontrol',
    badge: '116k+ lotes',
    descripcion: 'Buscador instantáneo por Centro de Costo, Manzana, Lote, No. Interior e ID Lote EK.',
    accentClass: 'hover:text-sky-600',
    badgeClass: 'bg-sky-50 text-sky-700 border-sky-200',
  },
  {
    id: 'ESCALATORIAS',
    nombre: 'Escalatoria de Precios',
    subtitulo: 'Tabulador de Precios e Insumos por Obra',
    badge: '86 claves',
    descripcion: 'Búsqueda por Obra, Clave de escalatoria e insumos con sincronización de Enkontrol Cloud.',
    accentClass: 'hover:text-amber-600',
    badgeClass: 'bg-amber-50 text-amber-700 border-amber-200',
  },
  {
    id: 'OC_CONTRATOS',
    nombre: 'OC, Contratos & Insumos',
    subtitulo: 'Trazabilidad Integral de Estimaciones y Subcontratos',
    badge: 'En vivo',
    descripcion: 'Consulta de Contratos, Estimaciones, Deducciones de Anticipo e Insumos por Folio de OC.',
    accentClass: 'hover:text-emerald-600',
    badgeClass: 'bg-emerald-50 text-emerald-700 border-emerald-200',
  },
]

function toggleMenu(event: Event) {
  event.stopPropagation()
  menuAbierto.value = !menuAbierto.value
}

function abrirConsulta(item: ConsultaItem) {
  consultaActiva.value = item
  menuAbierto.value = false
}

function cerrarConsulta() {
  consultaActiva.value = null
  maximizada.value = false
}

function handleDocClick(e: MouseEvent) {
  if (!menuAbierto.value) return
  const target = e.target as Node | null
  if (wrapperRef.value && target && wrapperRef.value.contains(target)) return
  menuAbierto.value = false
}

function handleKeydown(e: KeyboardEvent) {
  if (e.key === 'Escape') {
    if (consultaActiva.value) cerrarConsulta()
    else if (menuAbierto.value) menuAbierto.value = false
  }
}

onMounted(() => {
  document.addEventListener('click', handleDocClick)
  document.addEventListener('keydown', handleKeydown)
})

onBeforeUnmount(() => {
  document.removeEventListener('click', handleDocClick)
  document.removeEventListener('keydown', handleKeydown)
})
</script>

<template>
  <div ref="wrapperRef" class="relative flex items-center gap-2 shrink-0 select-none">
    <!-- Botón ícono azul EK10 -->
    <button
      type="button"
      title="Abrir menú rápido de consultas (Vision Glass)"
      aria-label="Abrir menú rápido de consultas"
      class="w-8 h-8 sm:w-9 sm:h-9 rounded-xl bg-gradient-to-br from-blue-600 via-indigo-600 to-cyan-500 flex items-center justify-center text-white shadow-sm hover:shadow-md hover:scale-105 active:scale-95 transition-all cursor-pointer ring-offset-2 focus:outline-none"
      :class="menuAbierto ? 'ring-2 ring-indigo-400 scale-105' : ''"
      @click="toggleMenu"
    >
      <Layers
        :size="18"
        :stroke-width="2.1"
        class="transition-transform duration-200"
        :class="menuAbierto ? 'scale-110' : ''"
      />
    </button>

    <div class="flex items-center gap-2">
      <span class="text-sm font-bold tracking-tight text-slate-900">EK10</span>
      <span class="hidden sm:inline-block text-[11px] font-medium px-2 py-0.5 rounded-full bg-slate-100 text-slate-600">
        Operaciones
      </span>
    </div>

    <!-- Cápsula flotante Vision Glass -->
    <Transition
      enter-active-class="transition duration-200 ease-out"
      enter-from-class="opacity-0 -translate-y-2 scale-95"
      enter-to-class="opacity-100 translate-y-0 scale-100"
      leave-active-class="transition duration-150 ease-in"
      leave-from-class="opacity-100 translate-y-0 scale-100"
      leave-to-class="opacity-0 -translate-y-2 scale-95"
    >
      <div
        v-if="menuAbierto"
        class="absolute left-0 top-full mt-3 z-50"
        @click.stop
      >
        <!-- Marco exterior cristal líquido -->
        <div
          class="p-1.5 rounded-[34px] bg-white/60 backdrop-blur-xl border border-white/80 shadow-[0_18px_45px_rgba(15,23,42,0.14)]"
        >
          <!-- Cápsula interior -->
          <div
            class="rounded-[28px] py-3 px-2 sm:py-3.5 sm:px-2.5 bg-white/85 backdrop-blur-md border border-slate-200/70 flex flex-col items-start md:items-center gap-2.5 sm:gap-3"
          >
            <!-- Botón 1: Chat de Equipo (Sparkle ✦) -->
            <div class="relative group w-full md:w-auto flex items-center">
              <button
                type="button"
                class="w-full md:w-11 h-11 px-3 md:px-0 rounded-full flex items-center md:justify-center gap-3 bg-white hover:bg-indigo-50/80 text-slate-700 hover:text-indigo-600 border border-slate-200/80 shadow-xs transition-all duration-200 md:hover:scale-110 active:scale-95 cursor-pointer"
                title="Chat de Equipo"
                @click="abrirConsulta(catalogo[0])"
              >
                <Sparkles :size="18" class="shrink-0 text-indigo-600 transition-transform duration-300 group-hover:rotate-12" />
                <span class="md:hidden text-xs font-bold text-slate-800 whitespace-nowrap pr-1">
                  Chat de Equipo
                </span>
              </button>

              <!-- Tooltip desktop -->
              <div
                class="hidden md:flex absolute left-full ml-3 px-3 py-1.5 rounded-xl whitespace-nowrap shadow-xl border border-slate-200/80 bg-white/95 text-slate-800 pointer-events-none opacity-0 group-hover:opacity-100 transition-all duration-200 translate-x-1 group-hover:translate-x-0 z-50 text-xs font-bold items-center gap-2"
              >
                <span>{{ catalogo[0].nombre }}</span>
                <span class="text-[10px] font-mono px-1.5 py-0.5 rounded border" :class="catalogo[0].badgeClass">
                  {{ catalogo[0].badge }}
                </span>
              </div>
            </div>

            <div class="w-full md:w-6 h-px bg-slate-200/80" />

            <!-- Botones 2, 3, 4: Consultas -->
            <div
              v-for="item in catalogo.slice(1)"
              :key="item.id"
              class="relative group w-full md:w-auto flex items-center"
            >
              <button
                type="button"
                class="w-full md:w-11 h-11 px-3 md:px-0 rounded-full flex items-center md:justify-center gap-3 bg-white hover:bg-slate-50 text-slate-700 border border-slate-200/80 shadow-xs transition-all duration-200 md:hover:scale-110 active:scale-95 cursor-pointer"
                :class="item.accentClass"
                :title="item.nombre"
                @click="abrirConsulta(item)"
              >
                <Map v-if="item.id === 'MAPEO'" :size="18" class="shrink-0" />
                <TrendingUp v-else-if="item.id === 'ESCALATORIAS'" :size="18" class="shrink-0" />
                <FileText v-else :size="18" class="shrink-0" />
                <span class="md:hidden text-xs font-bold text-slate-800 whitespace-nowrap pr-1">
                  {{ item.nombre }}
                </span>
              </button>

              <!-- Tooltip desktop -->
              <div
                class="hidden md:flex absolute left-full ml-3 px-3 py-1.5 rounded-xl whitespace-nowrap shadow-xl border border-slate-200/80 bg-white/95 text-slate-800 pointer-events-none opacity-0 group-hover:opacity-100 transition-all duration-200 translate-x-1 group-hover:translate-x-0 z-50 text-xs font-bold items-center gap-2"
              >
                <span>{{ item.nombre }}</span>
                <span class="text-[10px] font-mono px-1.5 py-0.5 rounded border" :class="item.badgeClass">
                  {{ item.badge }}
                </span>
              </div>
            </div>
          </div>
        </div>
      </div>
    </Transition>

    <!-- Ventana flotante de consulta (Desktop modal / Móvil sheet) -->
    <Teleport to="body">
      <div
        v-if="consultaActiva"
        class="fixed inset-0 z-50 flex items-end sm:items-center justify-center bg-slate-900/35 backdrop-blur-xs p-0 sm:p-4"
        @click.self="cerrarConsulta"
      >
        <div
          class="w-full bg-white border border-slate-200 shadow-2xl flex flex-col overflow-hidden transition-all duration-200"
          :class="
            maximizada
              ? 'h-[95vh] sm:max-w-[95vw] rounded-t-3xl sm:rounded-2xl'
              : 'max-h-[85vh] sm:max-w-2xl rounded-t-3xl sm:rounded-2xl'
          "
        >
          <!-- Header del modal -->
          <div class="flex items-center justify-between gap-3 px-5 py-4 border-b border-slate-100 bg-slate-50/70">
            <div class="flex items-center gap-3 min-w-0">
              <div class="w-9 h-9 rounded-xl bg-gradient-to-br from-blue-600 to-indigo-600 text-white flex items-center justify-center shrink-0">
                <Sparkles v-if="consultaActiva.id === 'CHAT'" :size="18" />
                <Map v-else-if="consultaActiva.id === 'MAPEO'" :size="18" />
                <TrendingUp v-else-if="consultaActiva.id === 'ESCALATORIAS'" :size="18" />
                <FileText v-else :size="18" />
              </div>
              <div class="min-w-0">
                <div class="flex items-center gap-2">
                  <h3 class="text-sm font-extrabold text-slate-900 truncate">{{ consultaActiva.nombre }}</h3>
                  <span class="text-[10px] font-mono font-bold px-2 py-0.5 rounded-full border shrink-0" :class="consultaActiva.badgeClass">
                    {{ consultaActiva.badge }}
                  </span>
                </div>
                <p class="text-xs text-slate-500 truncate">{{ consultaActiva.subtitulo }}</p>
              </div>
            </div>

            <div class="flex items-center gap-1 shrink-0">
              <button
                type="button"
                class="hidden sm:inline-flex p-1.5 rounded-lg text-slate-400 hover:text-slate-700 hover:bg-slate-200/60 cursor-pointer"
                :title="maximizada ? 'Restaurar' : 'Maximizar'"
                @click="maximizada = !maximizada"
              >
                <Minimize2 v-if="maximizada" :size="15" />
                <Maximize2 v-else :size="15" />
              </button>
              <button
                type="button"
                class="p-1.5 rounded-lg text-slate-400 hover:text-rose-600 hover:bg-rose-50 cursor-pointer"
                title="Cerrar (Esc)"
                @click="cerrarConsulta"
              >
                <X :size="17" />
              </button>
            </div>
          </div>

          <!-- Contenido -->
          <div class="p-5 sm:p-6 space-y-4 overflow-y-auto">
            <p class="text-sm text-slate-600 leading-relaxed">
              {{ consultaActiva.descripcion }}
            </p>
            <div class="rounded-xl border border-dashed border-slate-200 bg-slate-50/70 p-4 text-xs text-slate-500">
              Contenedor listo en <code class="font-mono text-slate-700">ConsultasFlotantesLauncher.vue</code>. Cuando migremos este servicio desde <code class="font-mono text-slate-700">DASHBOARD_EK10</code>, su tabla y buscador en vivo aparecerán aquí mismo sin salir de la pantalla activa.
            </div>
          </div>
        </div>
      </div>
    </Teleport>
  </div>
</template>
