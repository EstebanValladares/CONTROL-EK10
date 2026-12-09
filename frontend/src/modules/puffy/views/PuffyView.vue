<script setup lang="ts">
import { computed, nextTick, onMounted, ref } from 'vue'
import {
  Bot,
  CheckCircle2,
  Eye,
  EyeOff,
  Loader2,
  LogOut,
  Send,
  Sparkles,
  Trash2,
} from 'lucide-vue-next'
import {
  deletePuffyHistorial,
  getPuffyEstado,
  postPuffyChat,
  postPuffyConfirmarAccion,
  postPuffyEntrar,
  postPuffySalir,
  type PuffyAccion,
  type PuffyMensaje,
} from '../api'

const cargandoEstado = ref(true)
const conectado = ref(false)
const puffyUsuario = ref('')
const perfil = ref<Record<string, any> | null>(null)
const mensajes = ref<PuffyMensaje[]>([])

// Login espejo
const loginUsuario = ref('')
const loginClave = ref('')
const mostrarClave = ref(false)
const loginLoading = ref(false)
const loginError = ref('')

// Chat espejo
const textoNuevo = ref('')
const enviando = ref(false)
const chatError = ref('')
const confirmandoAccionId = ref<string | number | null>(null)
const chatScrollRef = ref<HTMLElement | null>(null)

const nombrePerfil = computed(() => {
  const p = perfil.value
  if (!p) return puffyUsuario.value || 'Usuario Puffy'
  return String(p.nombre || p.usuario || puffyUsuario.value || 'Usuario Puffy')
})

async function scrollAlFondo() {
  await nextTick()
  const el = chatScrollRef.value
  if (el) {
    el.scrollTop = el.scrollHeight
  }
}

async function cargarEstado() {
  cargandoEstado.value = true
  try {
    const res = await getPuffyEstado()
    conectado.value = res.conectado
    puffyUsuario.value = res.puffy_usuario || ''
    perfil.value = res.perfil
    mensajes.value = res.mensajes || []
    await scrollAlFondo()
  } catch (err) {
    chatError.value = err instanceof Error ? err.message : 'No se pudo verificar sesión de Puffy.'
  } finally {
    cargandoEstado.value = false
  }
}

async function handleEntrar() {
  loginError.value = ''
  if (!loginUsuario.value.trim() || !loginClave.value) {
    loginError.value = 'Ingresa tu usuario y contraseña de Puffy.'
    return
  }
  loginLoading.value = true
  try {
    const res = await postPuffyEntrar(loginUsuario.value.trim(), loginClave.value)
    conectado.value = res.conectado
    puffyUsuario.value = res.puffy_usuario || loginUsuario.value.trim()
    perfil.value = res.perfil
    mensajes.value = res.mensajes || []
    loginClave.value = ''
    await scrollAlFondo()
  } catch (err) {
    loginError.value = err instanceof Error ? err.message : 'No se pudo iniciar sesión en Puffy.'
  } finally {
    loginLoading.value = false
  }
}

async function handleSalir() {
  await postPuffySalir().catch(() => {})
  conectado.value = false
  puffyUsuario.value = ''
  perfil.value = null
}

async function handleEnviar() {
  const txt = textoNuevo.value.trim()
  if (!txt || enviando.value) return
  chatError.value = ''
  enviando.value = true
  try {
    const res = await postPuffyChat(txt)
    textoNuevo.value = ''
    mensajes.value = [...mensajes.value, res.usuario_msg, res.puffy_msg]
    await scrollAlFondo()
  } catch (err) {
    const msg = err instanceof Error ? err.message : 'Error enviando mensaje a Puffy.'
    chatError.value = msg
    if (msg.toLowerCase().includes('expir') || msg.toLowerCase().includes('no iniciada')) {
      conectado.value = false
    }
  } finally {
    enviando.value = false
  }
}

async function handleConfirmarAccion(accion: PuffyAccion) {
  if (!accion.id || confirmandoAccionId.value !== null) return
  confirmandoAccionId.value = accion.id
  chatError.value = ''
  try {
    const res = await postPuffyConfirmarAccion(accion.id)
    mensajes.value = [...mensajes.value, res.puffy_msg]
    await scrollAlFondo()
  } catch (err) {
    chatError.value = err instanceof Error ? err.message : 'No se pudo confirmar la acción.'
  } finally {
    confirmandoAccionId.value = null
  }
}

async function handleLimpiarHistorial() {
  await deletePuffyHistorial().catch(() => {})
  mensajes.value = []
}

function onKeydown(e: KeyboardEvent) {
  if (e.key === 'Enter' && !e.shiftKey) {
    e.preventDefault()
    void handleEnviar()
  }
}

function formatHora(iso: string): string {
  if (!iso) return ''
  try {
    return new Date(iso).toLocaleTimeString('es-MX', { hour: '2-digit', minute: '2-digit' })
  } catch {
    return ''
  }
}

onMounted(() => {
  void cargarEstado()
})
</script>

<template>
  <div class="max-w-4xl mx-auto">
    <!-- Cargando -->
    <div
      v-if="cargandoEstado"
      class="rounded-2xl border border-slate-200 bg-white shadow-sm p-10 flex flex-col items-center justify-center gap-3 text-slate-500"
    >
      <Loader2 :size="24" class="animate-spin text-violet-600" />
      <p class="text-sm font-medium">Conectando espejo con Puffy Web...</p>
    </div>

    <!-- ==================== LOGIN ESPEJO DE PUFFY ==================== -->
    <section
      v-else-if="!conectado"
      class="max-w-md mx-auto rounded-2xl border border-slate-200 bg-white shadow-sm p-5 sm:p-7 space-y-5"
    >
      <div class="flex items-center gap-3">
        <div class="h-11 w-11 rounded-2xl bg-gradient-to-br from-violet-600 to-indigo-600 text-white flex items-center justify-center shadow-sm">
          <Bot :size="22" />
        </div>
        <div>
          <h1 class="text-base font-bold text-slate-900">Puffy Web · Espejo</h1>
          <p class="text-xs text-slate-500">Inicia sesión con tu usuario real de Puffy</p>
        </div>
      </div>

      <form class="space-y-4" @submit.prevent="handleEntrar">
        <div>
          <label class="block text-xs font-semibold text-slate-600 mb-1">Usuario</label>
          <input
            v-model="loginUsuario"
            type="text"
            name="usuario"
            autocomplete="username"
            placeholder="ej. yeudiel.esteban"
            class="w-full rounded-xl border border-slate-200 bg-slate-50/70 px-3.5 py-2.5 text-sm text-slate-900 placeholder-slate-400 focus:border-violet-500 focus:bg-white focus:outline-none transition-colors"
          />
        </div>

        <div>
          <label class="block text-xs font-semibold text-slate-600 mb-1">Contraseña</label>
          <div class="relative">
            <input
              v-model="loginClave"
              :type="mostrarClave ? 'text' : 'password'"
              name="clave"
              autocomplete="current-password"
              placeholder="Tu contraseña de Puffy"
              class="w-full rounded-xl border border-slate-200 bg-slate-50/70 pl-3.5 pr-10 py-2.5 text-sm text-slate-900 placeholder-slate-400 focus:border-violet-500 focus:bg-white focus:outline-none transition-colors"
            />
            <button
              type="button"
              class="absolute right-2.5 top-1/2 -translate-y-1/2 p-1 text-slate-400 hover:text-slate-600 cursor-pointer"
              @click="mostrarClave = !mostrarClave"
            >
              <EyeOff v-if="mostrarClave" :size="16" />
              <Eye v-else :size="16" />
            </button>
          </div>
        </div>

        <p v-if="loginError" class="rounded-xl bg-rose-50 border border-rose-200 px-3 py-2 text-xs text-rose-700">
          {{ loginError }}
        </p>

        <button
          type="submit"
          :disabled="loginLoading"
          class="w-full inline-flex items-center justify-center gap-2 rounded-xl bg-violet-600 hover:bg-violet-500 disabled:opacity-50 px-4 py-2.5 text-sm font-bold text-white transition-colors cursor-pointer"
        >
          <Loader2 v-if="loginLoading" :size="16" class="animate-spin" />
          <Sparkles v-else :size="16" />
          <span>Entrar a Puffy</span>
        </button>
      </form>
    </section>

    <!-- ==================== CHAT ESPEJO CON PUFFY ==================== -->
    <section
      v-else
      class="rounded-2xl border border-slate-200 bg-white shadow-sm flex flex-col h-[calc(100dvh-165px)] min-h-[460px] overflow-hidden"
    >
      <!-- Header del chat -->
      <header class="flex items-center justify-between gap-2 px-4 py-3 border-b border-slate-100 bg-slate-50/60">
        <div class="flex items-center gap-2.5 min-w-0">
          <div class="h-9 w-9 rounded-xl bg-gradient-to-br from-violet-600 to-indigo-600 text-white flex items-center justify-center shrink-0">
            <Bot :size="18" />
          </div>
          <div class="min-w-0">
            <div class="flex items-center gap-1.5">
              <h2 class="text-sm font-bold text-slate-900">Puffy Asistente</h2>
              <span class="h-2 w-2 rounded-full bg-emerald-500 shrink-0" />
            </div>
            <p class="text-[11px] text-slate-500 truncate">Sesión: {{ nombrePerfil }}</p>
          </div>
        </div>

        <div class="flex items-center gap-1.5 shrink-0">
          <button
            v-if="mensajes.length"
            type="button"
            title="Limpiar historial local"
            class="inline-flex items-center gap-1 rounded-lg border border-slate-200 bg-white hover:bg-slate-50 px-2.5 py-1.5 text-xs font-medium text-slate-600 cursor-pointer"
            @click="handleLimpiarHistorial"
          >
            <Trash2 :size="13" />
            <span class="hidden sm:inline">Limpiar</span>
          </button>

          <button
            type="button"
            title="Cerrar sesión en Puffy"
            class="inline-flex items-center gap-1 rounded-lg border border-rose-200 bg-rose-50 hover:bg-rose-100 px-2.5 py-1.5 text-xs font-semibold text-rose-700 cursor-pointer"
            @click="handleSalir"
          >
            <LogOut :size="13" />
            <span>Salir</span>
          </button>
        </div>
      </header>

      <!-- Mensajes -->
      <div ref="chatScrollRef" class="flex-1 overflow-y-auto p-3.5 sm:p-5 space-y-3 bg-slate-50/30">
        <div
          v-if="!mensajes.length"
          class="h-full flex flex-col items-center justify-center text-center px-4 text-slate-400"
        >
          <Sparkles :size="28" class="text-violet-300 mb-2" />
          <p class="text-sm font-semibold text-slate-600">¡Hola! Ya estás conectado a Puffy</p>
          <p class="text-xs text-slate-400 mt-1 max-w-sm">
            Escríbele cualquier consulta o instrucción igual que en Puffy Web y verás su respuesta aquí.
          </p>
        </div>

        <div
          v-for="m in mensajes"
          :key="m.id"
          class="flex flex-col"
          :class="m.rol === 'user' ? 'items-end' : 'items-start'"
        >
          <div
            class="max-w-[88%] sm:max-w-[78%] rounded-2xl px-3.5 py-2.5 text-sm shadow-xs"
            :class="
              m.rol === 'user'
                ? 'bg-indigo-600 text-white rounded-br-sm'
                : 'bg-white border border-slate-200 text-slate-800 rounded-bl-sm'
            "
          >
            <p class="whitespace-pre-wrap break-words leading-relaxed">{{ m.texto }}</p>

            <!-- Botones de acción si Puffy devolvió acciones pendientes -->
            <div v-if="m.acciones && m.acciones.length" class="mt-2.5 pt-2 border-t border-slate-100 flex flex-wrap gap-1.5">
              <button
                v-for="(acc, idx) in m.acciones"
                :key="acc.id ?? idx"
                type="button"
                :disabled="!acc.id || confirmandoAccionId !== null"
                class="inline-flex items-center gap-1.5 rounded-lg bg-emerald-600 hover:bg-emerald-500 disabled:opacity-50 px-3 py-1.5 text-xs font-semibold text-white cursor-pointer"
                @click="handleConfirmarAccion(acc)"
              >
                <Loader2 v-if="confirmandoAccionId === acc.id" :size="12" class="animate-spin" />
                <CheckCircle2 v-else :size="12" />
                <span>Confirmar acción{{ acc.id ? ` #${acc.id}` : '' }}</span>
              </button>
            </div>
          </div>
          <span class="text-[10px] text-slate-400 mt-1 px-1">{{ formatHora(m.creado_en) }}</span>
        </div>

        <div v-if="enviando" class="flex items-start">
          <div class="rounded-2xl rounded-bl-sm bg-white border border-slate-200 px-3.5 py-2.5 text-xs text-slate-500 inline-flex items-center gap-2">
            <Loader2 :size="13" class="animate-spin text-violet-600" />
            <span>Puffy está pensando...</span>
          </div>
        </div>
      </div>

      <!-- Error de chat -->
      <p v-if="chatError" class="mx-3.5 mb-2 rounded-xl bg-rose-50 border border-rose-200 px-3 py-2 text-xs text-rose-700">
        {{ chatError }}
      </p>

      <!-- Input -->
      <form class="p-3 border-t border-slate-100 bg-white flex items-end gap-2" @submit.prevent="handleEnviar">
        <textarea
          v-model="textoNuevo"
          rows="1"
          placeholder="Platica con Puffy..."
          class="flex-1 resize-none rounded-xl border border-slate-200 bg-slate-50/70 px-3.5 py-2.5 text-sm text-slate-800 placeholder-slate-400 focus:border-violet-500 focus:bg-white focus:outline-none transition-colors max-h-28"
          @keydown="onKeydown"
        />
        <button
          type="submit"
          :disabled="enviando || !textoNuevo.trim()"
          class="inline-flex items-center justify-center gap-1.5 rounded-xl bg-violet-600 hover:bg-violet-500 disabled:bg-slate-200 disabled:text-slate-400 px-4 py-2.5 text-sm font-semibold text-white transition-colors cursor-pointer shrink-0"
        >
          <Loader2 v-if="enviando" :size="16" class="animate-spin" />
          <Send v-else :size="16" />
          <span class="hidden sm:inline">Enviar</span>
        </button>
      </form>
    </section>
  </div>
</template>
