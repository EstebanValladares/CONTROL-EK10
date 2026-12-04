<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { Bot, Eraser, FolderPlus, RefreshCw, User } from 'lucide-vue-next'
import { useUsuariosStore } from '../store'

const store = useUsuariosStore()

const padreHighlight = ref(false)
const showNombreDropdown = ref(false)
const feedback = ref<{ type: 'ok' | 'err'; text: string } | null>(null)

watch(
  () => store.padreTrigger,
  () => {
    if (store.padreSeleccionado) {
      store.draftPosicion.padre = store.padreSeleccionado
      padreHighlight.value = true
      setTimeout(() => {
        padreHighlight.value = false
      }, 900)
    }
  },
)

const filteredPosiciones = computed(() => {
  const q = store.draftPosicion.nombre.trim().toUpperCase()
  if (!q) return store.posiciones.slice(0, 35)
  return store.posiciones
    .filter((p) => p.nombre.includes(q) || p.clave.includes(q))
    .slice(0, 35)
})

async function usarSiguiente() {
  try {
    await store.syncSiguientePosicion()
  } catch {
    store.draftPosicion.clave = store.siguienteClave
  }
}

function selectNombre(nom: string) {
  store.draftPosicion.nombre = nom
  if (!store.draftPosicion.categoria.trim()) {
    store.draftPosicion.categoria = nom
  }
  showNombreDropdown.value = false
}

function handleBlurNombre() {
  setTimeout(() => {
    showNombreDropdown.value = false
  }, 150)
}

function limpiar() {
  store.draftPosicion.nombre = ''
  store.draftPosicion.categoria = ''
  store.draftPosicion.padre = ''
  store.draftPosicion.estatus = 'ACTIVO'
  store.draftPosicion.clave = store.siguienteClave
  store.posBotStatus = 'idle'
  store.posBotError = ''
  feedback.value = null
}

async function handleCrearPosicion() {
  feedback.value = null
  if (!store.draftPosicion.clave.trim() || !store.draftPosicion.nombre.trim()) {
    feedback.value = { type: 'err', text: 'La Clave y el Nombre son obligatorios.' }
    return
  }

  try {
    await store.ejecutarFlujoInteligente('posicion')
  } catch (err) {
    feedback.value = {
      type: 'err',
      text: err instanceof Error ? err.message : 'Error creando posición',
    }
  }
}

let pollTimer: number | null = null

function handleFocusSync() {
  if (document.visibilityState === 'visible') {
    store.refreshSiguienteSilencioso()
  }
}

onMounted(() => {
  store.refreshSiguienteSilencioso()
  window.addEventListener('focus', handleFocusSync)
  pollTimer = window.setInterval(() => {
    if (document.visibilityState === 'visible') {
      store.refreshSiguienteSilencioso()
    }
  }, 45_000)
})

onBeforeUnmount(() => {
  window.removeEventListener('focus', handleFocusSync)
  if (pollTimer !== null) {
    window.clearInterval(pollTimer)
    pollTimer = null
  }
})
</script>

<template>
  <section class="h-full flex flex-col rounded-2xl border border-slate-200 bg-white shadow-sm p-4 gap-3.5">
    <!-- Header de tarjeta con botones arriba -->
    <div class="flex flex-wrap items-center justify-between gap-2.5 border-b border-slate-100 pb-3">
      <div class="flex items-center gap-3" data-mc-hide>
        <div
          class="w-9 h-9 rounded-xl bg-gradient-to-br from-blue-600 to-indigo-600 text-white flex items-center justify-center shadow-xs shrink-0"
        >
          <FolderPlus :size="18" />
        </div>
        <div>
          <h2 class="text-base font-extrabold tracking-tight text-slate-900">
            POSICIÓN DE USUARIOS
          </h2>
          <p class="text-xs text-slate-500">
            Catálogo de posiciones en Firestore ({{ store.posiciones.length }} registradas)
          </p>
        </div>
      </div>

      <div class="flex flex-wrap items-center gap-2">
        <button
          type="button"
          class="inline-flex items-center gap-1.5 rounded-xl border border-slate-200 bg-white hover:bg-slate-50 px-3 py-1.5 text-xs font-semibold text-slate-700 cursor-pointer"
          @click="limpiar"
        >
          <Eraser :size="13" />
          Limpiar
        </button>

        <button
          type="button"
          :disabled="store.isAnyBotRunning"
          class="inline-flex items-center gap-1.5 rounded-xl bg-gradient-to-r from-indigo-600 to-blue-600 hover:from-indigo-500 hover:to-blue-500 disabled:opacity-60 px-4 py-1.5 text-xs font-bold text-white shadow-sm cursor-pointer"
          @click="handleCrearPosicion"
        >
          <Bot :size="14" />
          {{ store.isAnyBotRunning ? 'Procesando...' : 'Crear Posición' }}
        </button>
      </div>
    </div>

    <!-- Campos -->
    <div class="grid grid-cols-1 md:grid-cols-12 gap-3 flex-1 content-start">
      <!-- Clave -->
      <div class="md:col-span-5 space-y-1">
        <div class="flex items-center justify-between">
          <label class="text-[10px] font-bold tracking-wider text-slate-700 uppercase">
            CLAVE <span class="text-rose-500">*</span>
          </label>
          <span class="text-[10px] text-slate-400">{{ store.draftPosicion.clave.length }}/50</span>
        </div>
        <div class="flex items-center rounded-xl border border-slate-200 bg-white p-1">
          <input
            v-model="store.draftPosicion.clave"
            type="text"
            maxlength="50"
            class="w-full px-2.5 py-1 text-sm font-mono font-semibold text-blue-700 focus:outline-none"
          />
          <button
            type="button"
            :disabled="store.loadingPosiciones"
            title="Sincronizar en vivo con Aryve y Firestore para calcular el siguiente POS"
            class="inline-flex items-center gap-1.5 rounded-lg bg-gradient-to-r from-blue-600 to-cyan-600 hover:from-blue-500 hover:to-cyan-500 disabled:opacity-60 px-3 py-1.5 text-xs font-bold text-white shrink-0 cursor-pointer"
            @click="usarSiguiente"
          >
            <RefreshCw :size="12" :class="{ 'animate-spin': store.loadingPosiciones }" />
            Siguiente
          </button>
        </div>
      </div>

      <!-- Nombre con buscador -->
      <div class="md:col-span-7 space-y-1 relative">
        <div class="flex items-center justify-between">
          <label class="text-[10px] font-bold tracking-wider text-slate-700 uppercase">
            NOMBRE <span class="text-rose-500">*</span>
          </label>
          <span class="text-[10px] text-slate-400">{{ store.draftPosicion.nombre.length }}/150</span>
        </div>
        <input
          v-model="store.draftPosicion.nombre"
          type="text"
          maxlength="150"
          placeholder="SELECCIONA O ESCRIBE UNA POSICIÓN..."
          class="w-full rounded-xl border border-slate-200 bg-white px-3 py-2 text-sm text-slate-800 uppercase placeholder-slate-400 focus:border-blue-500 focus:outline-none"
          @focus="showNombreDropdown = true"
          @blur="handleBlurNombre"
        />

        <div
          v-if="showNombreDropdown && filteredPosiciones.length > 0"
          class="absolute z-30 mt-1 w-full max-h-48 overflow-y-auto rounded-xl border border-slate-200 bg-white shadow-lg py-1"
        >
          <button
            v-for="pos in filteredPosiciones"
            :key="pos.clave"
            type="button"
            class="w-full text-left px-3.5 py-2 text-xs hover:bg-blue-50 flex items-center justify-between gap-2 cursor-pointer"
            @mousedown.prevent="selectNombre(pos.nombre)"
          >
            <span class="font-medium text-slate-800 truncate">{{ pos.nombre }}</span>
            <span class="text-[10px] font-mono text-blue-600 shrink-0">{{ pos.clave }}</span>
          </button>
        </div>
      </div>

      <!-- Padre -->
      <div class="md:col-span-4 space-y-1">
        <label class="block text-[10px] font-bold tracking-wider text-slate-700 uppercase">
          PADRE
        </label>
        <input
          v-model="store.draftPosicion.padre"
          type="text"
          placeholder="POS-XXXX..."
          class="w-full rounded-xl border bg-white px-3 py-2 text-sm text-slate-800 placeholder-slate-400 focus:border-blue-500 focus:outline-none transition-all"
          :class="
            padreHighlight
              ? 'border-indigo-500 ring-2 ring-indigo-200 bg-indigo-50/40'
              : 'border-slate-200'
          "
        />
      </div>

      <!-- Categoría -->
      <div class="md:col-span-5 space-y-1">
        <label class="block text-[10px] font-bold tracking-wider text-slate-700 uppercase">
          CATEGORÍA <span class="text-rose-500">*</span>
        </label>
        <input
          v-model="store.draftPosicion.categoria"
          type="text"
          placeholder="Ej. VENTAS, SISTEMAS, OBRA..."
          class="w-full rounded-xl border border-slate-200 bg-white px-3 py-2 text-sm text-slate-800 uppercase placeholder-slate-400 focus:border-blue-500 focus:outline-none"
        />
      </div>

      <!-- Estatus -->
      <div class="md:col-span-3 space-y-1">
        <label class="block text-[10px] font-bold tracking-wider text-slate-700 uppercase">
          ESTATUS
        </label>
        <button
          type="button"
          class="w-full rounded-xl border px-3 py-2 text-xs font-extrabold tracking-wide flex items-center justify-center gap-2 transition-colors cursor-pointer"
          :class="
            store.draftPosicion.estatus === 'ACTIVO'
              ? 'border-emerald-300 bg-emerald-50 text-emerald-700'
              : 'border-slate-200 bg-slate-50 text-slate-500'
          "
          @click="
            store.draftPosicion.estatus =
              store.draftPosicion.estatus === 'ACTIVO' ? 'INACTIVO' : 'ACTIVO'
          "
        >
          <span
            class="w-2 h-2 rounded-full"
            :class="store.draftPosicion.estatus === 'ACTIVO' ? 'bg-emerald-500' : 'bg-slate-400'"
          />
          {{ store.draftPosicion.estatus }}
        </button>
      </div>
    </div>

    <p
      v-if="feedback"
      class="rounded-xl px-3.5 py-2 text-xs font-medium border"
      :class="
        feedback.type === 'ok'
          ? 'bg-emerald-50 border-emerald-200 text-emerald-700'
          : 'bg-rose-50 border-rose-200 text-rose-700'
      "
    >
      {{ feedback.text }}
    </p>

    <!-- Indicadores silenciosos: PRIMERO Carpeta (Posición), DESPUÉS Usuario -->
    <div class="mt-auto pt-1 flex items-center justify-start gap-4">
      <!-- 1. Bot Posición (Carpeta) -->
      <div
        class="inline-flex flex-col items-center gap-1 px-1.5 py-0.5 select-none"
        :title="
          store.posBotStatus === 'done'
            ? 'Posición guardada en Aryve y Firestore'
            : store.posBotStatus === 'running'
              ? 'Creando posición en segundo plano...'
              : store.posBotStatus === 'error'
                ? store.posBotError || 'Error creando posición'
                : 'Bot Posición en espera'
        "
      >
        <FolderPlus
          :size="17"
          :stroke-width="2"
          :class="
            store.posBotStatus === 'done'
              ? 'text-emerald-600'
              : store.posBotStatus === 'running'
                ? 'text-sky-600'
                : store.posBotStatus === 'error'
                  ? 'text-rose-500'
                  : 'text-slate-400'
          "
        />
        <span
          class="w-2.5 h-2.5 rounded-full border-2 transition-all duration-300"
          :class="
            store.posBotStatus === 'done'
              ? 'bg-emerald-500 border-emerald-500'
              : store.posBotStatus === 'running'
                ? 'bg-transparent border-sky-400 animate-pulse'
                : store.posBotStatus === 'error'
                  ? 'bg-rose-500 border-rose-500'
                  : 'bg-transparent border-slate-300'
          "
        />
      </div>

      <!-- 2. Bot Usuario -->
      <div
        class="inline-flex flex-col items-center gap-1 px-1.5 py-0.5 select-none"
        :title="
          store.botStatus === 'done'
            ? 'Usuario creado en Aryve y Firestore'
            : store.botStatus === 'running'
              ? 'Creando usuario en segundo plano...'
              : store.botStatus === 'error'
                ? store.botError || 'Error creando usuario'
                : 'Bot Usuario en espera'
        "
      >
        <User
          :size="17"
          :stroke-width="2"
          :class="
            store.botStatus === 'done'
              ? 'text-emerald-600'
              : store.botStatus === 'running'
                ? 'text-sky-600'
                : store.botStatus === 'error'
                  ? 'text-rose-500'
                  : 'text-slate-400'
          "
        />
        <span
          class="w-2.5 h-2.5 rounded-full border-2 transition-all duration-300"
          :class="
            store.botStatus === 'done'
              ? 'bg-emerald-500 border-emerald-500'
              : store.botStatus === 'running'
                ? 'bg-transparent border-sky-400 animate-pulse'
                : store.botStatus === 'error'
                  ? 'bg-rose-500 border-rose-500'
                  : 'bg-transparent border-slate-300'
          "
        />
      </div>
    </div>
  </section>
</template>
