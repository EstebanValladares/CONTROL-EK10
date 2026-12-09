<script setup lang="ts">
import { computed, nextTick, onMounted, ref } from 'vue'
import {
  Bell,
  BookOpen,
  Bot,
  CalendarCheck,
  CheckCircle2,
  Eye,
  EyeOff,
  KeyRound,
  Loader2,
  LogOut,
  MessageSquarePlus,
  RefreshCw,
  Send,
  Sparkles,
  StickyNote,
  Zap,
} from 'lucide-vue-next'
import {
  getPuffyApartados,
  getPuffyEstado,
  postPuffyAvisosLeidas,
  postPuffyCambiarClave,
  postPuffyChat,
  postPuffyConfirmarAccion,
  postPuffyEntrar,
  postPuffyNueva,
  postPuffySalir,
  type PuffyAccion,
  type PuffyApartadosResp,
  type PuffyMensaje,
} from '../api'

type SeccionId = 'platicar' | 'notas' | 'bitacora' | 'actividades' | 'acciones'

const cargandoEstado = ref(true)
const conectado = ref(false)
const puffyUsuario = ref('')
const perfil = ref<Record<string, any> | null>(null)
const mensajes = ref<PuffyMensaje[]>([])
const seccionActiva = ref<SeccionId>('platicar')

// Apartados extraídos del servidor de Puffy
const apartados = ref<PuffyApartadosResp>({
  ok: true,
  avisos: { no_leidas: 0, avisos: [] },
  acciones: [],
  notas: [],
  bitacora: [],
  actividades: [],
})
const cargandoApartados = ref(false)
const showCampana = ref(false)
const showPersonaMenu = ref(false)

// Cambiar contraseña
const showCambiarClave = ref(false)
const claveActual = ref('')
const claveNueva = ref('')
const claveLoading = ref(false)
const claveMsg = ref<{ type: 'ok' | 'err'; text: string } | null>(null)

// Login espejo
const loginUsuario = ref('')
const loginClave = ref('')
const mostrarClave = ref(false)
const loginLoading = ref(false)
const loginError = ref('')

// Chat espejo
const textoNuevo = ref('')
const enviando = ref(false)
const nuevaLoading = ref(false)
const chatError = ref('')
const confirmandoAccionId = ref<string | number | null>(null)
const chatScrollRef = ref<HTMLElement | null>(null)

const nombrePerfil = computed(() => {
  const p = perfil.value
  if (!p) return puffyUsuario.value || 'Usuario Puffy'
  return String(p.nombre || p.usuario || puffyUsuario.value || 'Usuario Puffy')
})

const inicialPerfil = computed(() => nombrePerfil.value.trim().charAt(0).toUpperCase() || 'P')
const noLeidas = computed(() => Number(apartados.value.avisos?.no_leidas || 0))
const listaAvisos = computed(() => apartados.value.avisos?.avisos || [])

async function scrollAlFondo() {
  await nextTick()
  const el = chatScrollRef.value
  if (el) el.scrollTop = el.scrollHeight
}

async function cargarApartados() {
  if (!conectado.value) return
  cargandoApartados.value = true
  try {
    apartados.value = await getPuffyApartados()
  } catch {
    // ignore transient errors
  } finally {
    cargandoApartados.value = false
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
    if (res.conectado) {
      void cargarApartados()
    }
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
    void cargarApartados()
    await scrollAlFondo()
  } catch (err) {
    loginError.value = err instanceof Error ? err.message : 'No se pudo iniciar sesión en Puffy.'
  } finally {
    loginLoading.value = false
  }
}

async function handleSalir() {
  showPersonaMenu.value = false
  showCampana.value = false
  await postPuffySalir().catch(() => {})
  conectado.value = false
  puffyUsuario.value = ''
  perfil.value = null
}

async function handleNuevaConversacion() {
  if (nuevaLoading.value) return
  nuevaLoading.value = true
  chatError.value = ''
  try {
    await postPuffyNueva()
    mensajes.value = []
    seccionActiva.value = 'platicar'
  } catch (err) {
    chatError.value = err instanceof Error ? err.message : 'No se pudo iniciar nueva conversación.'
  } finally {
    nuevaLoading.value = false
  }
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
    void cargarApartados()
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
    void cargarApartados()
    await scrollAlFondo()
  } catch (err) {
    chatError.value = err instanceof Error ? err.message : 'No se pudo confirmar la acción.'
  } finally {
    confirmandoAccionId.value = null
  }
}

async function marcarAvisoLeido(aviso: Record<string, any>) {
  if (!aviso.id || aviso.leida) return
  aviso.leida = true
  try {
    const r = await postPuffyAvisosLeidas([aviso.id])
    if (typeof r.no_leidas === 'number') {
      apartados.value.avisos.no_leidas = r.no_leidas
    } else {
      apartados.value.avisos.no_leidas = Math.max(0, noLeidas.value - 1)
    }
  } catch {
    // ignore
  }
}

async function handleCambiarClave() {
  claveMsg.value = null
  if (!claveActual.value || !claveNueva.value) {
    claveMsg.value = { type: 'err', text: 'Completa ambas contraseñas.' }
    return
  }
  claveLoading.value = true
  try {
    const res = await postPuffyCambiarClave(claveActual.value, claveNueva.value)
    claveMsg.value = { type: 'ok', text: res.mensaje }
    claveActual.value = ''
    claveNueva.value = ''
  } catch (err) {
    claveMsg.value = {
      type: 'err',
      text: err instanceof Error ? err.message : 'Error al cambiar contraseña.',
    }
  } finally {
    claveLoading.value = false
  }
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

function formatMarkdownBasico(texto: string): string {
  const escaped = (texto || '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
  return escaped.replace(/\*\*(.+?)\*\*/g, '<strong class="font-semibold text-slate-900">$1</strong>')
}

onMounted(() => {
  void cargarEstado()
})
</script>

<template>
  <div class="w-full">
    <!-- Cargando -->
    <div
      v-if="cargandoEstado"
      class="rounded-2xl border border-slate-200 bg-white shadow-sm p-10 flex flex-col items-center justify-center gap-3 text-slate-500"
    >
      <Loader2 :size="24" class="animate-spin text-violet-600" />
      <p class="text-sm font-medium">Conectando con el asistente...</p>
    </div>

    <!-- ==================== LOGIN DE ASISTENTE ==================== -->
    <section
      v-else-if="!conectado"
      class="max-w-md mx-auto mt-4 rounded-2xl border border-slate-200 bg-white shadow-sm p-5 sm:p-7 space-y-5"
    >
      <div class="flex items-center gap-3">
        <div class="h-11 w-11 rounded-2xl bg-gradient-to-br from-violet-600 to-indigo-600 text-white flex items-center justify-center shadow-sm">
          <Bot :size="22" />
        </div>
        <div>
          <h1 class="text-base font-bold text-slate-900">Asistente Puffy</h1>
          <p class="text-xs text-slate-500">Inicia sesión para continuar</p>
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

    <!-- ==================== PANEL ASISTENTE PUFFY ==================== -->
    <section
      v-else
      class="rounded-2xl border border-slate-200 bg-white shadow-sm flex flex-col h-[calc(100dvh-145px)] min-h-[500px] overflow-hidden"
    >
      <!-- Header limpio sin usuario ni "Puffy Web" -->
      <header class="relative flex flex-wrap items-center justify-between gap-2 px-4 py-3 border-b border-slate-100 bg-white">
        <div class="flex items-center gap-2.5 min-w-0">
          <div class="h-9 w-9 rounded-xl bg-gradient-to-br from-violet-600 to-indigo-600 text-white flex items-center justify-center shrink-0 shadow-xs">
            <Bot :size="18" />
          </div>
          <div class="flex items-center gap-2">
            <h2 class="text-sm font-bold text-slate-900">Asistente Puffy</h2>
            <span class="inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-emerald-50 text-emerald-700 text-[10px] font-semibold">
              <span class="h-1.5 w-1.5 rounded-full bg-emerald-500" />
              En línea
            </span>
          </div>
        </div>

        <div class="flex items-center gap-1.5 shrink-0">
          <!-- Nueva conversación -->
          <button
            type="button"
            :disabled="nuevaLoading"
            title="Nueva conversación"
            class="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white hover:bg-slate-50 px-2.5 py-1.5 text-xs font-semibold text-slate-700 cursor-pointer"
            @click="handleNuevaConversacion"
          >
            <Loader2 v-if="nuevaLoading" :size="13" class="animate-spin" />
            <MessageSquarePlus v-else :size="13" class="text-violet-600" />
            <span class="hidden sm:inline">Nueva conversación</span>
          </button>

          <!-- Refrescar apartados -->
          <button
            type="button"
            title="Actualizar datos de Puffy"
            class="p-1.5 rounded-lg border border-slate-200 bg-white hover:bg-slate-50 text-slate-600 cursor-pointer"
            @click="cargarApartados"
          >
            <RefreshCw :size="14" :class="cargandoApartados ? 'animate-spin text-violet-600' : ''" />
          </button>

          <!-- Campana (btn-campana) -->
          <div class="relative">
            <button
              type="button"
              title="Notificaciones"
              class="relative p-1.5 rounded-lg border border-slate-200 bg-white hover:bg-slate-50 text-slate-700 cursor-pointer"
              @click="showCampana = !showCampana; showPersonaMenu = false"
            >
              <Bell :size="15" />
              <span
                v-if="noLeidas > 0"
                class="absolute -top-1 -right-1 min-w-[16px] h-[16px] px-1 rounded-full bg-rose-500 text-white text-[10px] font-bold flex items-center justify-center"
              >
                {{ noLeidas }}
              </span>
            </button>

            <div
              v-if="showCampana"
              class="absolute right-0 mt-2 w-72 sm:w-80 rounded-xl border border-slate-200 bg-white shadow-xl z-30 p-3 space-y-2"
            >
              <div class="flex items-center justify-between border-b border-slate-100 pb-2">
                <span class="text-xs font-bold text-slate-800">Notificaciones ({{ noLeidas }})</span>
                <button type="button" class="text-[11px] text-slate-400 hover:text-slate-600 cursor-pointer" @click="showCampana = false">
                  Cerrar
                </button>
              </div>
              <div v-if="listaAvisos.length" class="max-h-60 overflow-y-auto space-y-1.5">
                <div
                  v-for="(av, i) in listaAvisos"
                  :key="av.id ?? i"
                  class="rounded-lg p-2 text-xs border cursor-pointer transition-colors"
                  :class="av.leida ? 'bg-slate-50 border-slate-100 text-slate-500' : 'bg-violet-50 border-violet-200 text-slate-800'"
                  @click="marcarAvisoLeido(av)"
                >
                  <p class="font-semibold">{{ av.titulo || av.tipo || 'Aviso' }}</p>
                  <p class="text-[11px] mt-0.5">{{ av.mensaje || av.texto || JSON.stringify(av) }}</p>
                </div>
              </div>
              <p v-else class="text-xs text-slate-400 text-center py-4">Sin notificaciones.</p>
            </div>
          </div>

          <!-- Cuenta (solo avatar compacto) -->
          <div class="relative">
            <button
              type="button"
              title="Opciones de cuenta"
              class="inline-flex items-center justify-center rounded-lg border border-slate-200 bg-white hover:bg-slate-50 p-1 cursor-pointer"
              @click="showPersonaMenu = !showPersonaMenu; showCampana = false"
            >
              <span class="h-6 w-6 rounded-md bg-violet-100 text-violet-700 font-bold flex items-center justify-center text-[11px]">
                {{ inicialPerfil }}
              </span>
            </button>

            <div
              v-if="showPersonaMenu"
              class="absolute right-0 mt-2 w-64 rounded-xl border border-slate-200 bg-white shadow-xl z-30 p-3 space-y-2.5 text-xs"
            >
              <div class="border-b border-slate-100 pb-2">
                <p class="font-bold text-slate-900">{{ nombrePerfil }}</p>
                <p class="text-slate-500 font-mono text-[11px]">{{ perfil?.usuario || puffyUsuario }}</p>
                <p v-if="perfil?.rol" class="text-[11px] text-violet-700 font-semibold mt-0.5 uppercase">
                  Rol: {{ perfil.rol }}
                </p>
              </div>
              <button
                type="button"
                class="w-full flex items-center gap-2 rounded-lg px-2.5 py-1.5 hover:bg-slate-50 text-slate-700 font-medium cursor-pointer"
                @click="showCambiarClave = !showCambiarClave; showPersonaMenu = false"
              >
                <KeyRound :size="14" />
                <span>Cambiar contraseña</span>
              </button>
              <button
                type="button"
                class="w-full flex items-center gap-2 rounded-lg px-2.5 py-1.5 hover:bg-rose-50 text-rose-700 font-semibold cursor-pointer"
                @click="handleSalir"
              >
                <LogOut :size="14" />
                <span>Salir de Puffy</span>
              </button>
            </div>
          </div>
        </div>
      </header>

      <!-- Barra de apartados (Platicar, Notas, Bitácora, Actividades, Acciones) -->
      <div class="flex items-center gap-1.5 px-3.5 py-2 border-b border-slate-100 bg-white overflow-x-auto">
        <button
          v-for="tab in [
            { id: 'platicar', label: 'Platicar', icon: Sparkles, count: 0 },
            { id: 'acciones', label: 'Acciones', icon: Zap, count: apartados.acciones.length },
            { id: 'notas', label: 'Notas', icon: StickyNote, count: apartados.notas.length },
            { id: 'bitacora', label: 'Bitácora', icon: BookOpen, count: apartados.bitacora.length },
            { id: 'actividades', label: 'Actividades', icon: CalendarCheck, count: apartados.actividades.length },
          ] as const"
          :key="tab.id"
          type="button"
          class="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold whitespace-nowrap transition-colors cursor-pointer"
          :class="
            seccionActiva === tab.id
              ? 'bg-violet-600 text-white'
              : 'bg-slate-100 text-slate-600 hover:bg-slate-200/70'
          "
          @click="seccionActiva = tab.id"
        >
          <component :is="tab.icon" :size="13" />
          <span>{{ tab.label }}</span>
          <span
            v-if="tab.count > 0"
            class="px-1.5 py-0.2 rounded-full text-[10px] font-bold"
            :class="seccionActiva === tab.id ? 'bg-white/20 text-white' : 'bg-slate-200 text-slate-700'"
          >
            {{ tab.count }}
          </span>
        </button>
      </div>

      <!-- Modal inline Cambiar Contraseña -->
      <form
        v-if="showCambiarClave"
        class="mx-3.5 mt-3 rounded-xl border border-violet-200 bg-violet-50/50 p-3 space-y-2 text-xs"
        @submit.prevent="handleCambiarClave"
      >
        <div class="flex items-center justify-between">
          <span class="font-bold text-violet-900">Cambiar contraseña en Puffy</span>
          <button type="button" class="text-slate-400 hover:text-slate-600 cursor-pointer" @click="showCambiarClave = false">
            Cerrar
          </button>
        </div>
        <div class="grid grid-cols-1 sm:grid-cols-3 gap-2">
          <input
            v-model="claveActual"
            type="password"
            placeholder="Contraseña actual"
            class="rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs"
          />
          <input
            v-model="claveNueva"
            type="password"
            placeholder="Nueva contraseña"
            class="rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs"
          />
          <button
            type="submit"
            :disabled="claveLoading"
            class="rounded-lg bg-violet-600 hover:bg-violet-500 text-white font-semibold px-3 py-1.5 cursor-pointer"
          >
            {{ claveLoading ? 'Guardando...' : 'Actualizar clave' }}
          </button>
        </div>
        <p v-if="claveMsg" :class="claveMsg.type === 'ok' ? 'text-emerald-700 font-semibold' : 'text-rose-700'">
          {{ claveMsg.text }}
        </p>
      </form>

      <!-- ==================== SECCIÓN PLATICAR ==================== -->
      <template v-if="seccionActiva === 'platicar'">
        <div ref="chatScrollRef" class="flex-1 overflow-y-auto p-3.5 sm:p-5 space-y-3 bg-slate-50/30">
          <div
            v-if="!mensajes.length"
            class="h-full flex flex-col items-center justify-center text-center px-4 text-slate-400"
          >
            <Sparkles :size="28" class="text-violet-300 mb-2" />
            <p class="text-sm font-semibold text-slate-600">¡Hola, {{ nombrePerfil }}!</p>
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
              class="max-w-[90%] sm:max-w-[75%] rounded-2xl px-4 py-3 text-sm shadow-xs"
              :class="
                m.rol === 'user'
                  ? 'bg-gradient-to-br from-violet-600 to-indigo-600 text-white rounded-br-sm'
                  : 'bg-white border border-slate-200/90 text-slate-800 rounded-bl-sm'
              "
            >
              <p
                v-if="m.rol === 'puffy'"
                class="whitespace-pre-wrap break-words leading-relaxed"
                v-html="formatMarkdownBasico(m.texto)"
              />
              <p v-else class="whitespace-pre-wrap break-words leading-relaxed">{{ m.texto }}</p>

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

        <p v-if="chatError" class="mx-3.5 mb-2 rounded-xl bg-rose-50 border border-rose-200 px-3 py-2 text-xs text-rose-700">
          {{ chatError }}
        </p>

        <form class="p-3 border-t border-slate-100 bg-white flex items-end gap-2" @submit.prevent="handleEnviar">
          <textarea
            v-model="textoNuevo"
            rows="1"
            placeholder="Escribe un mensaje para Puffy..."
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
      </template>

      <!-- ==================== APARTADOS EXTRAÍDOS DEL USUARIO ==================== -->
      <div v-else class="flex-1 overflow-y-auto p-3.5 sm:p-5 bg-slate-50/30 space-y-2.5">
        <template v-if="seccionActiva === 'acciones'">
          <div v-if="apartados.acciones.length" class="space-y-2">
            <div
              v-for="(acc, idx) in apartados.acciones"
              :key="acc.id ?? idx"
              class="rounded-xl border border-slate-200 bg-white p-3.5 flex flex-wrap items-center justify-between gap-2 text-xs"
            >
              <div class="min-w-0">
                <p class="font-bold text-slate-900">{{ acc.titulo || acc.tipo || `Acción #${acc.id}` }}</p>
                <p class="text-slate-500 mt-0.5">{{ acc.descripcion || acc.estado || JSON.stringify(acc) }}</p>
              </div>
              <button
                v-if="acc.id"
                type="button"
                class="inline-flex items-center gap-1.5 rounded-lg bg-emerald-600 hover:bg-emerald-500 text-white px-3 py-1.5 font-semibold cursor-pointer"
                @click="handleConfirmarAccion(acc); seccionActiva = 'platicar'"
              >
                <CheckCircle2 :size="13" />
                <span>Confirmar</span>
              </button>
            </div>
          </div>
          <p v-else class="text-center text-xs text-slate-400 py-12">No tienes acciones pendientes en Puffy.</p>
        </template>

        <template v-else>
          <div
            v-if="(apartados[seccionActiva] || []).length"
            class="space-y-2"
          >
            <div
              v-for="(item, idx) in apartados[seccionActiva]"
              :key="item.id ?? idx"
              class="rounded-xl border border-slate-200 bg-white p-3.5 text-xs space-y-1"
            >
              <p class="font-bold text-slate-900">
                {{ item.titulo || item.nombre || item.asunto || `Registro #${item.id ?? idx + 1}` }}
              </p>
              <p class="text-slate-600 whitespace-pre-wrap">
                {{ item.contenido || item.texto || item.descripcion || item.detalle || JSON.stringify(item) }}
              </p>
              <p v-if="item.creado || item.fecha" class="text-[10px] text-slate-400">
                {{ item.creado || item.fecha }}
              </p>
            </div>
          </div>
          <p v-else class="text-center text-xs text-slate-400 py-12">
            Sin registros en {{ seccionActiva }} para {{ nombrePerfil }}.
          </p>
        </template>
      </div>
    </section>
  </div>
</template>
