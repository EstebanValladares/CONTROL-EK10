<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { FileText, GripHorizontal, Layers, Map, Maximize2, MessageCircle, Minimize2, Minus, Sparkles, TrendingUp, X } from 'lucide-vue-next'
import ChatEquipoPanel, { type ChatBurbujaPayload } from '../../modules/chat/components/ChatEquipoPanel.vue'
import { fetchChatResumen, postChatPresencia } from '../../modules/chat/api'
import { useAuthStore } from '../../modules/login/store'
import EscalatoriasPanel from '../../modules/escalatorias/components/EscalatoriasPanel.vue'
import MapeoLotesPanel from '../../modules/mapeo/components/MapeoLotesPanel.vue'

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

const authStore = useAuthStore()
const chatNoLeidos = ref(0)
const chatEnLinea = ref(0)
let chatResumenTimer: number | null = null

// ── Modo Burbuja Flotante (estilo Messenger) ──
const chatBurbujaActiva = ref(false)
const chatBurbujaAbierta = ref(false)
const chatCanalActual = ref('general')
const chatBurbujaMeta = ref<ChatBurbujaPayload>({
  canal: 'general',
  titulo: 'Chat de Equipo',
  iniciales: '#',
  enLinea: true,
  accent: '#4f46e5',
  accentSoft: '#e0e7ff',
})

const BUBBLE_SIZE = 56
const MINI_W = 368
const MINI_H = 500

const bubblePos = ref({ x: 24, y: 120 })
const miniPos = ref({ x: 24, y: 80 })
const bubbleRef = ref<HTMLElement | null>(null)
const miniChatRef = ref<HTMLElement | null>(null)

let dragTarget: 'bubble' | 'mini' | null = null
let dragStartX = 0
let dragStartY = 0
let dragOriginX = 0
let dragOriginY = 0
let dragMoved = false

function clampPos(x: number, y: number, w: number, h: number) {
  const maxX = Math.max(12, window.innerWidth - w - 12)
  const maxY = Math.max(12, window.innerHeight - h - 12)
  return {
    x: Math.min(Math.max(12, x), maxX),
    y: Math.min(Math.max(12, y), maxY),
  }
}

function initDefaultPositions() {
  const vw = window.innerWidth
  const vh = window.innerHeight
  bubblePos.value = clampPos(vw - BUBBLE_SIZE - 24, vh - BUBBLE_SIZE - 90, BUBBLE_SIZE, BUBBLE_SIZE)
  miniPos.value = clampPos(vw - MINI_W - 24, vh - MINI_H - 24, MINI_W, MINI_H)
}

function posicionarMiniCercaDeBurbuja() {
  const vw = window.innerWidth
  const vh = window.innerHeight
  const w = Math.min(MINI_W, vw - 24)
  const h = Math.min(MINI_H, vh - 24)
  if (vw < 640) {
    miniPos.value = clampPos((vw - w) / 2, (vh - h) / 2, w, h)
    return
  }
  // Abrir a la izquierda o derecha de la burbuja según de qué lado esté
  const prefX =
    bubblePos.value.x > vw / 2
      ? bubblePos.value.x - w - 14
      : bubblePos.value.x + BUBBLE_SIZE + 14
  const prefY = bubblePos.value.y - h / 2 + BUBBLE_SIZE / 2
  miniPos.value = clampPos(prefX, prefY, w, h)
}

function iniciarArrastre(tipo: 'bubble' | 'mini', ev: PointerEvent) {
  if (ev.button !== 0 && ev.pointerType === 'mouse') return
  dragTarget = tipo
  dragMoved = false
  dragStartX = ev.clientX
  dragStartY = ev.clientY
  const cur = tipo === 'bubble' ? bubblePos.value : miniPos.value
  dragOriginX = cur.x
  dragOriginY = cur.y
  window.addEventListener('pointermove', alMoverArrastre)
  window.addEventListener('pointerup', alSoltarArrastre)
}

function alMoverArrastre(ev: PointerEvent) {
  if (!dragTarget) return
  const dx = ev.clientX - dragStartX
  const dy = ev.clientY - dragStartY
  if (Math.abs(dx) > 5 || Math.abs(dy) > 5) {
    dragMoved = true
  }
  if (!dragMoved) return
  if (dragTarget === 'bubble') {
    bubblePos.value = clampPos(dragOriginX + dx, dragOriginY + dy, BUBBLE_SIZE, BUBBLE_SIZE)
  } else {
    const w = Math.min(MINI_W, window.innerWidth - 24)
    const h = Math.min(MINI_H, window.innerHeight - 24)
    miniPos.value = clampPos(dragOriginX + dx, dragOriginY + dy, w, h)
  }
}

function alSoltarArrastre() {
  const fueBurbuja = dragTarget === 'bubble'
  const seMovio = dragMoved
  dragTarget = null
  dragMoved = false
  window.removeEventListener('pointermove', alMoverArrastre)
  window.removeEventListener('pointerup', alSoltarArrastre)
  if (fueBurbuja && !seMovio) {
    if (!chatBurbujaAbierta.value) {
      posicionarMiniCercaDeBurbuja()
    }
    chatBurbujaAbierta.value = !chatBurbujaAbierta.value
  }
}

function pasarAChatBurbuja(payload: ChatBurbujaPayload) {
  chatBurbujaMeta.value = payload
  chatCanalActual.value = payload.canal
  consultaActiva.value = null
  maximizada.value = false
  if (!chatBurbujaActiva.value) {
    initDefaultPositions()
  }
  chatBurbujaActiva.value = true
  chatBurbujaAbierta.value = false
}

function expandirBurbujaAModal() {
  chatBurbujaAbierta.value = false
  chatBurbujaActiva.value = false
  consultaActiva.value = catalogo[0]!
}

function cerrarChatBurbuja() {
  chatBurbujaAbierta.value = false
  chatBurbujaActiva.value = false
}

function alCambiarCanalFlotante(payload: ChatBurbujaPayload) {
  chatBurbujaMeta.value = payload
  chatCanalActual.value = payload.canal
}

function alRedimensionarVentana() {
  if (!chatBurbujaActiva.value) return
  bubblePos.value = clampPos(bubblePos.value.x, bubblePos.value.y, BUBBLE_SIZE, BUBBLE_SIZE)
  const w = Math.min(MINI_W, window.innerWidth - 24)
  const h = Math.min(MINI_H, window.innerHeight - 24)
  miniPos.value = clampPos(miniPos.value.x, miniPos.value.y, w, h)
}

const chatBadgeTexto = computed(() => {
  if (chatNoLeidos.value > 0) {
    return `${chatNoLeidos.value} mensaje${chatNoLeidos.value === 1 ? '' : 's'} nuevo${chatNoLeidos.value === 1 ? '' : 's'}`
  }
  if (chatEnLinea.value > 0) return `${chatEnLinea.value} en línea`
  return 'Equipo'
})

watch(chatNoLeidos, (n) => {
  document.title = n > 0 ? `(${n > 99 ? '99+' : n}) EK10` : 'EK10'
})

async function refreshChatResumen(registrarPresencia = false) {
  if (!authStore.isAuthenticated) {
    chatNoLeidos.value = 0
    chatEnLinea.value = 0
    return
  }
  try {
    if (registrarPresencia) {
      await postChatPresencia().catch(() => {})
    }
    const res = await fetchChatResumen()
    chatNoLeidos.value = res.total_no_leidos || 0
    chatEnLinea.value = res.en_linea || 0
  } catch {
    // ignore transient network errors
  }
}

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
    subtitulo: 'Comparativa homologada EK09 vs EK10',
    badge: '116k+ lotes',
    descripcion: 'Buscador rápido por Obra, Manzana, Lote, No. Interior e ID Lote EK / EK10.',
    accentClass: 'hover:text-sky-600',
    badgeClass: 'bg-sky-50 text-sky-700 border-sky-200',
  },
  {
    id: 'ESCALATORIAS',
    nombre: 'Escalatoria de Precios',
    subtitulo: 'Consulta rápida por Obra y Folio OC',
    badge: 'En vivo',
    descripcion: 'Búsqueda simple por Obra y Folio de Orden de Compra con precios originales y escalatorias autorizadas.',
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
  menuAbierto.value = false
  if (item.id === 'CHAT') {
    // Si ya está en modo burbuja, abrir la mini ventana flotante arrastrable
    if (chatBurbujaActiva.value) {
      if (!chatBurbujaAbierta.value) {
        posicionarMiniCercaDeBurbuja()
      }
      chatBurbujaAbierta.value = true
      return
    }
  }
  consultaActiva.value = item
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

function handleOutsideMiniChat(e: PointerEvent) {
  if (!chatBurbujaActiva.value || !chatBurbujaAbierta.value) return
  const target = e.target as HTMLElement | null
  if (!target) return
  if (miniChatRef.value?.contains(target)) return
  if (bubbleRef.value?.contains(target)) return
  if (target.closest('[data-chat-context-menu]')) return
  chatBurbujaAbierta.value = false
}

function handleKeydown(e: KeyboardEvent) {
  if (e.key === 'Escape') {
    if (chatBurbujaActiva.value && chatBurbujaAbierta.value) {
      chatBurbujaAbierta.value = false
      return
    }
    if (consultaActiva.value) cerrarConsulta()
    else if (menuAbierto.value) menuAbierto.value = false
  }
}

watch(
  () => authStore.isAuthenticated,
  (autenticado) => {
    if (autenticado) {
      void refreshChatResumen(true)
    } else {
      chatNoLeidos.value = 0
      chatEnLinea.value = 0
    }
  },
)

onMounted(() => {
  initDefaultPositions()
  document.addEventListener('click', handleDocClick)
  document.addEventListener('pointerdown', handleOutsideMiniChat)
  document.addEventListener('keydown', handleKeydown)
  window.addEventListener('resize', alRedimensionarVentana)
  if (authStore.isAuthenticated) {
    void refreshChatResumen(true)
  }
  chatResumenTimer = window.setInterval(() => {
    if (authStore.isAuthenticated) {
      void refreshChatResumen(true)
    }
  }, 8000)
})

onBeforeUnmount(() => {
  document.removeEventListener('click', handleDocClick)
  document.removeEventListener('pointerdown', handleOutsideMiniChat)
  document.removeEventListener('keydown', handleKeydown)
  window.removeEventListener('resize', alRedimensionarVentana)
  window.removeEventListener('pointermove', alMoverArrastre)
  window.removeEventListener('pointerup', alSoltarArrastre)
  document.title = 'EK10'
  if (chatResumenTimer !== null) {
    window.clearInterval(chatResumenTimer)
    chatResumenTimer = null
  }
})
</script>

<template>
  <div ref="wrapperRef" class="relative flex items-center gap-2 shrink-0 select-none">
    <!-- Botón ícono azul EK10 -->
    <button
      type="button"
      title="Abrir menú rápido de consultas (Vision Glass)"
      aria-label="Abrir menú rápido de consultas"
      class="relative w-8 h-8 sm:w-9 sm:h-9 rounded-xl bg-gradient-to-br from-blue-600 via-indigo-600 to-cyan-500 flex items-center justify-center text-white shadow-sm hover:shadow-md hover:scale-105 active:scale-95 transition-all cursor-pointer ring-offset-2 focus:outline-none"
      :class="menuAbierto ? 'ring-2 ring-indigo-400 scale-105' : ''"
      @click="toggleMenu"
    >
      <Layers
        :size="18"
        :stroke-width="2.1"
        class="transition-transform duration-200"
        :class="menuAbierto ? 'scale-110' : ''"
      />
      <span
        v-if="chatNoLeidos > 0"
        class="absolute -top-1.5 -right-1.5 min-w-[18px] h-[18px] px-1 rounded-full bg-emerald-500 text-white text-[10px] font-extrabold flex items-center justify-center ring-2 ring-white shadow-sm z-10"
      >
        <span class="absolute inset-0 rounded-full bg-emerald-400 opacity-60 animate-ping" />
        <span class="relative">{{ chatNoLeidos > 99 ? '99+' : chatNoLeidos }}</span>
      </span>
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
                class="relative w-full md:w-11 h-11 px-3 md:px-0 rounded-full flex items-center md:justify-center gap-3 bg-white hover:bg-indigo-50/80 text-slate-700 hover:text-indigo-600 border border-slate-200/80 shadow-xs transition-all duration-200 md:hover:scale-110 active:scale-95 cursor-pointer"
                title="Chat de Equipo"
                @click="abrirConsulta(catalogo[0])"
              >
                <Sparkles :size="18" class="shrink-0 text-indigo-600 transition-transform duration-300 group-hover:rotate-12" />
                <span class="md:hidden text-xs font-bold text-slate-800 whitespace-nowrap pr-1">
                  Chat de Equipo
                </span>
                <span
                  v-if="chatNoLeidos > 0"
                  class="md:hidden ml-auto min-w-[20px] h-[20px] px-1.5 rounded-full bg-emerald-500 text-white text-[10px] font-extrabold flex items-center justify-center"
                >
                  {{ chatNoLeidos > 99 ? '99+' : chatNoLeidos }}
                </span>
                <span
                  v-if="chatNoLeidos > 0"
                  class="hidden md:flex absolute -top-1.5 -right-1.5 min-w-[18px] h-[18px] px-1 rounded-full bg-emerald-500 text-white text-[10px] font-extrabold items-center justify-center ring-2 ring-white shadow-sm"
                >
                  {{ chatNoLeidos > 99 ? '99+' : chatNoLeidos }}
                </span>
              </button>

              <!-- Tooltip desktop -->
              <div
                class="hidden md:flex absolute left-full ml-3 px-3 py-1.5 rounded-xl whitespace-nowrap shadow-xl border border-slate-200/80 bg-white/95 text-slate-800 pointer-events-none opacity-0 group-hover:opacity-100 transition-all duration-200 translate-x-1 group-hover:translate-x-0 z-50 text-xs font-bold items-center gap-2"
              >
                <span>{{ catalogo[0].nombre }}</span>
                <span class="text-[10px] font-mono px-1.5 py-0.5 rounded border" :class="catalogo[0].badgeClass">
                  {{ chatBadgeTexto }}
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

    <!-- Ventana flotante centrada (Desktop y Móvil) -->
    <Teleport to="body">
      <Transition
        enter-active-class="transition duration-200 ease-out"
        enter-from-class="opacity-0"
        enter-to-class="opacity-100"
        leave-active-class="transition duration-150 ease-in"
        leave-from-class="opacity-100"
        leave-to-class="opacity-0"
      >
        <div
          v-if="consultaActiva"
          class="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/35 backdrop-blur-xs p-3 sm:p-4"
          @click.self="cerrarConsulta"
        >
          <div
            class="w-full bg-white border border-slate-200 rounded-2xl shadow-2xl flex flex-col overflow-hidden transition-all duration-200"
            :class="
              maximizada
                ? 'h-[92vh] sm:h-[95vh] sm:max-w-[95vw]'
                : consultaActiva.id === 'MAPEO'
                  ? 'max-h-[86vh] sm:max-h-[92vh] sm:max-w-[96vw]'
                  : consultaActiva.id === 'ESCALATORIAS' || consultaActiva.id === 'CHAT'
                    ? 'max-h-[86vh] sm:max-h-[90vh] sm:max-w-4xl'
                    : 'max-h-[82vh] sm:max-h-[85vh] sm:max-w-2xl'
            "
          >
            <!-- Header del modal -->
            <div class="shrink-0 flex items-center justify-between gap-3 px-4 sm:px-5 py-3.5 sm:py-4 border-b border-slate-100 bg-slate-50/70">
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
                      {{ consultaActiva.id === 'CHAT' ? chatBadgeTexto : consultaActiva.badge }}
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
            <div
              class="flex-1 min-h-0 overflow-y-auto"
              :class="consultaActiva.id === 'CHAT' ? 'p-3 sm:p-4' : 'p-4 sm:p-6 space-y-4'"
            >
              <ChatEquipoPanel
                v-if="consultaActiva.id === 'CHAT'"
                :canal-inicial="chatCanalActual"
                @actualizado="refreshChatResumen(false)"
                @minimizar-burbuja="pasarAChatBurbuja"
                @cambio-canal="alCambiarCanalFlotante"
              />
              <MapeoLotesPanel v-else-if="consultaActiva.id === 'MAPEO'" />
              <EscalatoriasPanel v-else-if="consultaActiva.id === 'ESCALATORIAS'" />
              <template v-else>
                <p class="text-sm text-slate-600 leading-relaxed">
                  {{ consultaActiva.descripcion }}
                </p>
                <div class="rounded-xl border border-dashed border-slate-200 bg-slate-50/70 p-4 text-xs text-slate-500">
                  Contenedor listo en <code class="font-mono text-slate-700">ConsultasFlotantesLauncher.vue</code>. Cuando migremos este servicio desde <code class="font-mono text-slate-700">DASHBOARD_EK10</code>, su tabla y buscador en vivo aparecerán aquí mismo sin salir de la pantalla activa.
                </div>
              </template>
            </div>
          </div>
        </div>
      </Transition>

      <!-- Burbuja flotante estilo Messenger (arrastrable libremente, sin bloquear la pantalla) -->
      <div
        v-if="chatBurbujaActiva"
        ref="bubbleRef"
        class="fixed z-[90] select-none touch-none group"
        :style="{ left: `${bubblePos.x}px`, top: `${bubblePos.y}px` }"
      >
        <button
          type="button"
          @pointerdown="iniciarArrastre('bubble', $event)"
          class="relative w-12 h-12 sm:w-14 sm:h-14 rounded-full shadow-[0_10px_28px_rgba(15,23,42,0.28)] border-2 border-white flex items-center justify-center text-white font-bold text-sm sm:text-base cursor-grab active:cursor-grabbing hover:scale-105 active:scale-95 transition-transform"
          :style="{ backgroundColor: chatBurbujaMeta.accent }"
          :title="`${chatBurbujaMeta.titulo} · Arrastra para mover o haz clic para abrir`"
        >
          <Sparkles v-if="chatBurbujaMeta.iniciales === '#'" :size="20" />
          <span v-else>{{ chatBurbujaMeta.iniciales }}</span>

          <!-- Mini ícono de chat en esquina inferior derecha (estilo Messenger) -->
          <span
            class="absolute -bottom-0.5 -right-0.5 w-4.5 h-4.5 sm:w-5 sm:h-5 rounded-full bg-white flex items-center justify-center shadow-sm ring-1 ring-slate-200"
            :style="{ color: chatBurbujaMeta.accent }"
          >
            <MessageCircle :size="11" :stroke-width="2.5" />
          </span>

          <!-- Badge de mensajes no leídos -->
          <span
            v-if="chatNoLeidos > 0"
            class="absolute -top-1 -right-1 min-w-[18px] h-[18px] sm:min-w-[20px] sm:h-[20px] px-1 rounded-full bg-emerald-500 text-white text-[10px] font-extrabold flex items-center justify-center ring-2 ring-white shadow-sm"
          >
            {{ chatNoLeidos > 99 ? '99+' : chatNoLeidos }}
          </span>
        </button>

        <!-- Botón discreto para cerrar la burbuja -->
        <button
          type="button"
          @click.stop="cerrarChatBurbuja"
          class="opacity-100 sm:opacity-0 sm:group-hover:opacity-100 absolute -top-1.5 -left-1.5 w-5 h-5 rounded-full bg-slate-800/90 hover:bg-rose-600 text-white flex items-center justify-center shadow-sm transition-all cursor-pointer"
          title="Quitar burbuja"
        >
          <X :size="11" />
        </button>
      </div>

      <!-- Mini ventana de chat flotante y arrastrable (sin backdrop, no bloquea el fondo) -->
      <Transition
        enter-active-class="transition duration-150 ease-out"
        enter-from-class="opacity-0 scale-95"
        enter-to-class="opacity-100 scale-100"
        leave-active-class="transition duration-120 ease-in"
        leave-from-class="opacity-100 scale-100"
        leave-to-class="opacity-0 scale-95"
      >
        <div
          v-if="chatBurbujaActiva && chatBurbujaAbierta"
          ref="miniChatRef"
          class="fixed z-[95] flex flex-col bg-white border border-slate-200/90 rounded-2xl shadow-[0_20px_55px_rgba(15,23,42,0.22)] overflow-hidden"
          :style="{
            left: `${miniPos.x}px`,
            top: `${miniPos.y}px`,
            width: `min(${MINI_W}px, calc(100vw - 24px))`,
            height: `min(${MINI_H}px, calc(100dvh - 24px))`,
          }"
        >
          <!-- Barra superior arrastrable -->
          <div
            @pointerdown="iniciarArrastre('mini', $event)"
            class="shrink-0 px-3 py-2 bg-slate-50/90 border-b border-slate-200/80 flex items-center justify-between gap-2 cursor-grab active:cursor-grabbing select-none touch-none"
          >
            <div class="flex items-center gap-2 min-w-0">
              <div
                class="w-6 h-6 rounded-lg text-white flex items-center justify-center shrink-0"
                :style="{ backgroundColor: chatBurbujaMeta.accent }"
              >
                <Sparkles :size="13" />
              </div>
              <span class="text-xs font-bold text-slate-800 truncate">
                Chat flotante
              </span>
              <GripHorizontal :size="14" class="text-slate-400 shrink-0" />
            </div>

            <div class="flex items-center gap-0.5 shrink-0" @pointerdown.stop>
              <button
                type="button"
                @click="chatBurbujaAbierta = false"
                class="p-1.5 rounded-lg text-slate-400 hover:text-slate-700 hover:bg-slate-200/70 transition-colors cursor-pointer"
                title="Minimizar a burbuja"
              >
                <Minus :size="14" />
              </button>
              <button
                type="button"
                @click="expandirBurbujaAModal"
                class="p-1.5 rounded-lg text-slate-400 hover:text-slate-700 hover:bg-slate-200/70 transition-colors cursor-pointer"
                title="Abrir en ventana grande"
              >
                <Maximize2 :size="13" />
              </button>
              <button
                type="button"
                @click="cerrarChatBurbuja"
                class="p-1.5 rounded-lg text-slate-400 hover:text-rose-600 hover:bg-rose-50 transition-colors cursor-pointer"
                title="Cerrar chat flotante"
              >
                <X :size="14" />
              </button>
            </div>
          </div>

          <!-- Contenido del mini chat -->
          <div class="flex-1 min-h-0 overflow-hidden">
            <ChatEquipoPanel
              :modo-flotante="true"
              :canal-inicial="chatCanalActual"
              @actualizado="refreshChatResumen(false)"
              @cambio-canal="alCambiarCanalFlotante"
            />
          </div>
        </div>
      </Transition>
    </Teleport>
  </div>
</template>
