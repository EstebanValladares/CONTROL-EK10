<script setup lang="ts">
import { computed, ref } from 'vue'
import { Pencil, Trash2, UserPlus } from 'lucide-vue-next'
import { useUsuariosStore } from '../store'

const store = useUsuariosStore()

const showDropdown = ref(false)
const feedback = ref<{ type: 'ok' | 'err'; text: string } | null>(null)

const filteredPosiciones = computed(() => {
  const q = store.draftUsuario.posicionQuery.trim().toUpperCase()
  if (!q) return store.posiciones.slice(0, 40)
  return store.posiciones
    .filter((p) => p.nombre.includes(q) || p.clave.includes(q))
    .slice(0, 40)
})

const nombreCompleto = computed(() => {
  const full = `${store.draftUsuario.nombres.trim()} ${store.draftUsuario.apellidos.trim()}`.trim()
  return full || 'Sin Nombre'
})

const inicialAvatar = computed(() => {
  const first = store.draftUsuario.nombres.trim().charAt(0).toUpperCase()
  return first || 'U'
})

function selectPosicion(nombre: string) {
  store.draftUsuario.posicionQuery = nombre
  showDropdown.value = false
}

function handleBlurDropdown() {
  setTimeout(() => {
    showDropdown.value = false
  }, 150)
}

function limpiarCampos() {
  store.draftUsuario.nombres = ''
  store.draftUsuario.apellidos = ''
  store.draftUsuario.correoClave = ''
  store.draftUsuario.posicionQuery = ''
  store.botStatus = 'idle'
  store.botError = ''
  feedback.value = null
}

async function handleGuardar(modoEdicion = false) {
  feedback.value = null
  if (
    !store.draftUsuario.nombres.trim() ||
    !store.draftUsuario.apellidos.trim() ||
    !store.draftUsuario.correoClave.trim()
  ) {
    feedback.value = { type: 'err', text: 'Completa Nombre(s), Apellidos y Correo o Clave.' }
    return
  }

  try {
    if (modoEdicion) {
      await store.editUsuario(store.draftUsuario.correoClave.trim().toLowerCase(), {
        nombres: store.draftUsuario.nombres,
        apellidos: store.draftUsuario.apellidos,
        correo_clave: store.draftUsuario.correoClave,
        posicion: store.draftUsuario.posicionQuery,
        guardar_produccion: true,
      })
      feedback.value = { type: 'ok', text: 'Usuario actualizado correctamente.' }
      return
    }

    await store.ejecutarFlujoInteligente('usuario')
  } catch (err) {
    feedback.value = {
      type: 'err',
      text: err instanceof Error ? err.message : 'No se pudo guardar el usuario',
    }
  }
}
</script>

<template>
  <section class="h-full flex flex-col rounded-2xl border border-slate-200 bg-white shadow-sm p-4 gap-3.5">
    <!-- Header de tarjeta con botones arriba -->
    <div class="flex flex-wrap items-center justify-between gap-2.5 border-b border-slate-100 pb-3">
      <div class="flex items-center gap-3" data-mc-hide>
        <div
          class="w-9 h-9 rounded-xl bg-gradient-to-br from-blue-600 to-indigo-600 text-white flex items-center justify-center shadow-xs shrink-0"
        >
          <UserPlus :size="18" />
        </div>
        <div>
          <h2 class="text-base font-extrabold tracking-tight text-slate-900">
            CREACIÓN DE USUARIOS
          </h2>
          <p class="text-xs text-slate-500">
            Captura de información y registro en Firestore
          </p>
        </div>
      </div>

      <div class="flex flex-wrap items-center gap-2">
        <button
          type="button"
          :disabled="store.isAnyBotRunning"
          class="inline-flex items-center gap-1.5 rounded-xl border border-slate-200 bg-white hover:bg-slate-50 px-3 py-1.5 text-xs font-bold text-slate-700 cursor-pointer"
          @click="handleGuardar(true)"
        >
          <Pencil :size="13" />
          EDITAR
        </button>

        <button
          type="button"
          class="inline-flex items-center gap-1.5 rounded-xl border border-slate-200 bg-white hover:bg-slate-50 px-3 py-1.5 text-xs font-bold text-slate-700 cursor-pointer"
          @click="limpiarCampos"
        >
          <Trash2 :size="13" />
          LIMPIAR
        </button>

        <button
          type="button"
          :disabled="store.isAnyBotRunning"
          class="inline-flex items-center gap-1.5 rounded-xl bg-gradient-to-r from-indigo-600 to-blue-600 hover:from-indigo-500 hover:to-blue-500 disabled:opacity-60 px-4 py-1.5 text-xs font-bold text-white shadow-sm cursor-pointer"
          @click="handleGuardar(false)"
        >
          {{ store.isAnyBotRunning ? 'PROCESANDO...' : 'GUARDAR' }}
        </button>
      </div>
    </div>

    <!-- Cuerpo dividido: Formulario + Credencial Vista Previa -->
    <div class="grid grid-cols-1 lg:grid-cols-12 gap-4 items-start flex-1">
      <!-- Campos -->
      <div class="lg:col-span-7 space-y-2.5">
        <div class="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
          <div>
            <label class="block text-[10px] font-bold tracking-wider text-slate-500 uppercase mb-1">
              NOMBRE(S)
            </label>
            <input
              v-model="store.draftUsuario.nombres"
              type="text"
              placeholder="Ej. JUAN CARLOS"
              class="w-full rounded-xl border border-slate-200 bg-white px-3 py-2 text-xs sm:text-sm text-slate-800 placeholder-slate-400 focus:border-indigo-500 focus:outline-none"
            />
          </div>

          <div>
            <label class="block text-[10px] font-bold tracking-wider text-slate-500 uppercase mb-1">
              APELLIDOS
            </label>
            <input
              v-model="store.draftUsuario.apellidos"
              type="text"
              placeholder="Ej. PEREZ LOPEZ"
              class="w-full rounded-xl border border-slate-200 bg-white px-3 py-2 text-xs sm:text-sm text-slate-800 placeholder-slate-400 focus:border-indigo-500 focus:outline-none"
            />
          </div>
        </div>

        <div>
          <label class="block text-[10px] font-bold tracking-wider text-slate-500 uppercase mb-1">
            CORREO O CLAVE
          </label>
          <input
            v-model="store.draftUsuario.correoClave"
            type="text"
            placeholder="Ej. jperez@velas.com"
            class="w-full rounded-xl border border-slate-200 bg-white px-3 py-2 text-xs sm:text-sm text-slate-800 placeholder-slate-400 focus:border-indigo-500 focus:outline-none"
          />
        </div>

        <div class="relative">
          <div class="flex items-center justify-between mb-1">
            <label class="text-[10px] font-bold tracking-wider text-slate-500 uppercase">
              POSICIÓN ASIGNADA
            </label>
            <span class="text-[10px] text-slate-400">
              {{ store.posiciones.length }} disponibles
            </span>
          </div>
          <input
            v-model="store.draftUsuario.posicionQuery"
            type="text"
            placeholder="Buscar posición (ej. ASESOR, BROKER, RESIDENTE...)"
            class="w-full rounded-xl border border-slate-200 bg-white px-3 py-2 text-xs sm:text-sm text-slate-800 placeholder-slate-400 focus:border-indigo-500 focus:outline-none"
            @focus="showDropdown = true"
            @blur="handleBlurDropdown"
          />

          <div
            v-if="showDropdown && filteredPosiciones.length > 0"
            class="absolute z-30 mt-1 w-full max-h-48 overflow-y-auto rounded-xl border border-slate-200 bg-white shadow-lg py-1"
          >
            <button
              v-for="pos in filteredPosiciones"
              :key="pos.clave"
              type="button"
              class="w-full text-left px-3.5 py-2 text-xs hover:bg-indigo-50 flex items-center justify-between gap-2 cursor-pointer"
              @mousedown.prevent="selectPosicion(pos.nombre)"
            >
              <span class="font-medium text-slate-800 truncate">{{ pos.nombre }}</span>
              <span class="text-[10px] font-mono text-indigo-600 shrink-0">{{ pos.clave }}</span>
            </button>
          </div>
        </div>
      </div>

      <!-- Credencial / Vista Previa -->
      <div class="lg:col-span-5 space-y-1.5">
        <span class="block text-[10px] font-bold tracking-wider text-slate-500 uppercase">
          CREDENCIAL / VISTA PREVIA
        </span>
        <div
          class="rounded-2xl border border-indigo-100 bg-gradient-to-br from-indigo-50/70 via-white to-sky-50/80 p-3 space-y-2 shadow-xs"
        >
          <div class="flex items-center justify-between gap-2">
            <div class="flex items-center gap-2 min-w-0">
              <div
                class="w-8 h-8 rounded-lg bg-indigo-100 text-indigo-700 text-xs font-bold flex items-center justify-center shrink-0 border border-indigo-200"
              >
                {{ inicialAvatar }}
              </div>
              <div class="min-w-0">
                <p class="text-xs font-bold text-slate-900 truncate">{{ nombreCompleto }}</p>
                <p class="text-[10px] text-indigo-600 truncate">
                  {{ store.draftUsuario.correoClave.trim() || 'usuario@velas.com' }}
                </p>
              </div>
            </div>
            <span
              class="text-[9px] font-bold px-1.5 py-0.5 rounded-full border shrink-0 bg-emerald-50 text-emerald-700 border-emerald-200"
            >
              PROD
            </span>
          </div>

          <div class="rounded-lg border border-slate-200/80 bg-white/90 px-2.5 py-1.5">
            <p class="text-[9px] font-bold text-slate-400 uppercase">POSICIÓN ASIGNADA</p>
            <p class="text-[11px] font-semibold text-slate-800 truncate">
              {{ store.draftUsuario.posicionQuery.trim() || 'Pendiente de asignar' }}
            </p>
          </div>

          <div class="rounded-lg border border-slate-200/80 bg-white/90 px-2.5 py-1.5">
            <p class="text-[9px] font-bold text-slate-400 uppercase">CLAVE DE ACCESO</p>
            <p class="text-[11px] font-semibold text-slate-800 truncate">
              {{ store.draftUsuario.correoClave.trim() || 'Pendiente de definir' }}
            </p>
          </div>
        </div>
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
  </section>
</template>
