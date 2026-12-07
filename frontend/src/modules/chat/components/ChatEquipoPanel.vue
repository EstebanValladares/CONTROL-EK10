<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import {
  ArrowLeft,
  Check,
  CheckCheck,
  Hash,
  Loader2,
  MessageSquare,
  Search,
  Send,
  Trash2,
  Users,
} from 'lucide-vue-next'
import { useAuthStore } from '../../login/store'
import {
  deleteChatMensaje,
  fetchChatMensajes,
  fetchChatUsuarios,
  postChatEscribiendo,
  postChatPresencia,
  postEnviarMensaje,
  postVaciarChat,
  type ChatEscribiendoUser,
  type ChatGeneralInfo,
  type ChatMensaje,
  type ChatUsuarioItem,
} from '../api'

const emit = defineEmits<{
  (e: 'actualizado'): void
}>()

const authStore = useAuthStore()
const currentUid = computed(() => authStore.user?.uid || '')
const isMaster = computed(() => authStore.isMaster)

const cargandoInicial = ref(true)
const cargandoMensajes = ref(false)
const enviando = ref(false)
const errorMsg = ref('')

const busquedaUsuario = ref('')
const soloEnLinea = ref(false)
const vistaMovil = ref<'lista' | 'chat'>('lista')

const canalActual = ref('general')
const generalInfo = ref<ChatGeneralInfo>({
  canal: 'general',
  total_mensajes: 0,
  no_leidos: 0,
  escribiendo: [],
  ultimo_texto: '',
  ultimo_remitente: '',
  hora_corta: '',
})
const totalEnLinea = ref(0)
const usuarios = ref<ChatUsuarioItem[]>([])
const mensajes = ref<ChatMensaje[]>([])
const escribiendoActual = ref<ChatEscribiendoUser[]>([])
const textoNuevo = ref('')

const confirmandoVaciar = ref(false)
const vaciando = ref(false)
const eliminandoMsgId = ref<number | null>(null)

const mensajesContainerRef = ref<HTMLElement | null>(null)
const inputMensajeRef = ref<HTMLTextAreaElement | null>(null)

let pollTimer: number | null = null
let presenciaTick = 0
let lastTypingSentAt = 0
let typingActiveLocal = false
let typingIdleTimer: number | null = null

const escribiendoTexto = computed(() => {
  const lista = escribiendoActual.value
  if (lista.length === 0) return ''
  if (canalActual.value !== 'general') return 'escribiendo...'
  if (lista.length === 1) {
    const primero = lista[0].nombre.split(/\s+/)[0] || lista[0].nombre
    return `${primero} está escribiendo...`
  }
  return `${lista.length} personas están escribiendo...`
})

const generalEscribiendoTexto = computed(() => {
  const lista = generalInfo.value.escribiendo || []
  if (lista.length === 0) return ''
  if (lista.length === 1) {
    const primero = lista[0].nombre.split(/\s+/)[0] || lista[0].nombre
    return `${primero} escribiendo...`
  }
  return `${lista.length} escribiendo...`
})

const contactoActivo = computed<ChatUsuarioItem | null>(() => {
  if (canalActual.value === 'general') return null
  return usuarios.value.find((u) => u.canal === canalActual.value) || null
})

const usuariosFiltrados = computed(() => {
  const q = busquedaUsuario.value.trim().toLowerCase()
  return usuarios.value.filter((u) => {
    if (soloEnLinea.value && !u.en_linea) return false
    if (!q) return true
    return (
      u.nombre.toLowerCase().includes(q) ||
      u.usuario_id.toLowerCase().includes(q) ||
      (u.rol || '').toLowerCase().includes(q)
    )
  })
})

function iniciales(nombre: string): string {
  const partes = (nombre || '?').trim().split(/\s+/).filter(Boolean)
  if (partes.length === 0) return '?'
  if (partes.length === 1) return partes[0].slice(0, 2).toUpperCase()
  return (partes[0][0] + partes[1][0]).toUpperCase()
}

function etiquetaFecha(fechaHora: string): string {
  return (fechaHora || '').slice(0, 10)
}

function mostrarSeparadorFecha(idx: number): boolean {
  if (idx === 0) return true
  const actual = etiquetaFecha(mensajes.value[idx]?.fecha_hora || '')
  const anterior = etiquetaFecha(mensajes.value[idx - 1]?.fecha_hora || '')
  return Boolean(actual && actual !== anterior)
}

function formatearDia(fechaIso: string): string {
  if (!fechaIso) return ''
  const hoy = new Date()
  const isoHoy = `${hoy.getFullYear()}-${String(hoy.getMonth() + 1).padStart(2, '0')}-${String(hoy.getDate()).padStart(2, '0')}`
  const ayer = new Date(hoy.getTime() - 86_400_000)
  const isoAyer = `${ayer.getFullYear()}-${String(ayer.getMonth() + 1).padStart(2, '0')}-${String(ayer.getDate()).padStart(2, '0')}`
  if (fechaIso === isoHoy) return 'Hoy'
  if (fechaIso === isoAyer) return 'Ayer'
  return fechaIso
}

function puedeEliminarMensaje(msg: ChatMensaje): boolean {
  return isMaster.value || msg.remitente_id === currentUid.value
}

function estaCercaDelFondo(): boolean {
  const el = mensajesContainerRef.value
  if (!el) return true
  return el.scrollHeight - el.scrollTop - el.clientHeight < 90
}

async function scrollAlFondo(forzar = false) {
  await nextTick()
  const el = mensajesContainerRef.value
  if (!el) return
  if (forzar || estaCercaDelFondo()) {
    el.scrollTop = el.scrollHeight
    window.requestAnimationFrame(() => {
      const target = mensajesContainerRef.value
      if (target) {
        target.scrollTop = target.scrollHeight
      }
    })
  }
}

async function cargarDirectorio(silencioso = false) {
  try {
    const res = await fetchChatUsuarios()
    generalInfo.value = res.general
    totalEnLinea.value = res.total_en_linea
    usuarios.value = res.usuarios
  } catch (err) {
    if (!silencioso) {
      errorMsg.value = err instanceof Error ? err.message : 'No se pudo cargar el directorio'
    }
  }
}

async function cargarMensajes(forzarScroll = false, silencioso = false) {
  const canalObjetivo = canalActual.value
  const habiaMensajes = mensajes.value.length
  const estabaAbajo = estaCercaDelFondo()
  if (!silencioso && habiaMensajes === 0) {
    cargandoMensajes.value = true
  }
  try {
    const res = await fetchChatMensajes(canalObjetivo, 0, 120)
    if (canalActual.value !== canalObjetivo) return
    const cambio =
      res.mensajes.length !== mensajes.value.length ||
      res.mensajes[res.mensajes.length - 1]?.id !== mensajes.value[mensajes.value.length - 1]?.id
    const typingCambio =
      (res.escribiendo?.length || 0) > 0 && (res.escribiendo?.length || 0) !== escribiendoActual.value.length
    mensajes.value = res.mensajes
    escribiendoActual.value = res.escribiendo || []
    errorMsg.value = ''
    cargandoMensajes.value = false
    if (forzarScroll || ((cambio || typingCambio) && estabaAbajo)) {
      await scrollAlFondo(true)
    }
  } catch (err) {
    if (!silencioso) {
      errorMsg.value = err instanceof Error ? err.message : 'No se pudieron cargar los mensajes'
    }
  } finally {
    cargandoMensajes.value = false
  }
}

function detenerEstadoEscribiendo(canalOverride?: string, destIdOverride?: string) {
  if (typingIdleTimer !== null) {
    window.clearTimeout(typingIdleTimer)
    typingIdleTimer = null
  }
  if (!typingActiveLocal) return
  typingActiveLocal = false
  lastTypingSentAt = 0
  void postChatEscribiendo({
    canal: canalOverride ?? canalActual.value,
    activo: false,
    destinatario_id: destIdOverride ?? (contactoActivo.value?.usuario_id || ''),
  }).catch(() => {})
}

function alEscribirTexto() {
  const tieneTexto = textoNuevo.value.trim().length > 0
  if (!tieneTexto) {
    detenerEstadoEscribiendo()
    return
  }
  const ahora = Date.now()
  if (!typingActiveLocal || ahora - lastTypingSentAt >= 2000) {
    typingActiveLocal = true
    lastTypingSentAt = ahora
    void postChatEscribiendo({
      canal: canalActual.value,
      activo: true,
      destinatario_id: contactoActivo.value?.usuario_id || '',
    }).catch(() => {})
  }
  if (typingIdleTimer !== null) {
    window.clearTimeout(typingIdleTimer)
  }
  typingIdleTimer = window.setTimeout(() => {
    detenerEstadoEscribiendo()
  }, 3500)
}

async function seleccionarCanal(canal: string) {
  confirmandoVaciar.value = false
  vistaMovil.value = 'chat'
  if (canalActual.value === canal && mensajes.value.length > 0) {
    await scrollAlFondo(true)
    return
  }
  detenerEstadoEscribiendo()
  canalActual.value = canal
  mensajes.value = []
  escribiendoActual.value = []
  await cargarMensajes(true, false)
  await cargarDirectorio(true)
  emit('actualizado')
  await nextTick()
  inputMensajeRef.value?.focus()
}

async function enviar() {
  const texto = textoNuevo.value.trim()
  if (!texto || enviando.value) return
  enviando.value = true
  errorMsg.value = ''
  const canalEnvio = canalActual.value
  const destIdEnvio = contactoActivo.value?.usuario_id || ''
  detenerEstadoEscribiendo(canalEnvio, destIdEnvio)
  try {
    const contacto = contactoActivo.value
    const res = await postEnviarMensaje({
      canal: canalEnvio,
      texto,
      destinatario_id: contacto ? contacto.usuario_id : '',
      destinatario_nombre: contacto ? contacto.nombre : '',
    })
    textoNuevo.value = ''
    mensajes.value = [...mensajes.value, res.mensaje]
    await scrollAlFondo(true)
    await cargarDirectorio(true)
    emit('actualizado')
  } catch (err) {
    errorMsg.value = err instanceof Error ? err.message : 'No se pudo enviar el mensaje'
  } finally {
    enviando.value = false
  }
}

function manejarTecla(ev: KeyboardEvent) {
  if (ev.key === 'Enter' && !ev.shiftKey) {
    ev.preventDefault()
    void enviar()
  }
}

async function borrarMensaje(msg: ChatMensaje) {
  if (eliminandoMsgId.value !== null) return
  eliminandoMsgId.value = msg.id
  errorMsg.value = ''
  try {
    await deleteChatMensaje(msg.id)
    mensajes.value = mensajes.value.filter((m) => m.id !== msg.id)
    await cargarDirectorio(true)
    emit('actualizado')
  } catch (err) {
    errorMsg.value = err instanceof Error ? err.message : 'No se pudo eliminar el mensaje'
  } finally {
    eliminandoMsgId.value = null
  }
}

async function vaciarConversacion() {
  if (vaciando.value) return
  vaciando.value = true
  errorMsg.value = ''
  try {
    await postVaciarChat(canalActual.value)
    mensajes.value = []
    confirmandoVaciar.value = false
    await cargarDirectorio(true)
    emit('actualizado')
  } catch (err) {
    errorMsg.value = err instanceof Error ? err.message : 'No se pudo vaciar la conversación'
  } finally {
    vaciando.value = false
  }
}

watch(canalActual, () => {
  confirmandoVaciar.value = false
})

onMounted(async () => {
  try {
    await postChatPresencia().catch(() => {})
    await Promise.all([cargarDirectorio(false), cargarMensajes(true, false)])
    emit('actualizado')
  } finally {
    cargandoInicial.value = false
  }
  await scrollAlFondo(true)

  pollTimer = window.setInterval(() => {
    presenciaTick += 1
    if (presenciaTick % 15 === 0) {
      void postChatPresencia().catch(() => {})
    }
    void cargarMensajes(false, true)
    void cargarDirectorio(true)
  }, 2000)
})

onBeforeUnmount(() => {
  detenerEstadoEscribiendo()
  if (pollTimer !== null) {
    window.clearInterval(pollTimer)
    pollTimer = null
  }
})
</script>

<template>
  <div class="flex flex-col h-[calc(100dvh-9.5rem)] min-h-[380px] sm:h-[72vh] sm:max-h-[680px] bg-slate-50 border border-slate-200 rounded-2xl overflow-hidden">
    <div v-if="cargandoInicial" class="flex-1 flex flex-col items-center justify-center gap-2 text-slate-500">
      <Loader2 class="w-6 h-6 animate-spin text-indigo-600" />
      <p class="text-xs font-medium">Conectando al chat del equipo...</p>
    </div>

    <div v-else class="flex-1 flex min-h-0 overflow-hidden">
      <!-- Sidebar de canales y usuarios -->
      <aside
        class="w-full sm:w-64 lg:w-72 shrink-0 bg-white border-r border-slate-200 flex-col min-h-0"
        :class="vistaMovil === 'lista' ? 'flex' : 'hidden sm:flex'"
      >
        <div class="p-3 border-b border-slate-100 space-y-2.5">
          <div class="flex items-center justify-between gap-2">
            <div class="flex items-center gap-1.5 text-xs font-semibold text-slate-700">
              <Users class="w-3.5 h-3.5 text-indigo-600" />
              <span>Equipo EK10</span>
            </div>
            <button
              type="button"
              @click="soloEnLinea = !soloEnLinea"
              class="inline-flex items-center gap-1.5 px-2 py-0.5 rounded-full text-[11px] font-medium border transition-colors"
              :class="
                soloEnLinea
                  ? 'bg-emerald-50 text-emerald-700 border-emerald-200'
                  : 'bg-slate-50 text-slate-600 border-slate-200 hover:bg-slate-100'
              "
              title="Filtrar usuarios conectados"
            >
              <span class="w-1.5 h-1.5 rounded-full bg-emerald-500" />
              <span>{{ totalEnLinea }} en línea</span>
            </button>
          </div>

          <div class="relative">
            <Search class="w-3.5 h-3.5 text-slate-400 absolute left-2.5 top-1/2 -translate-y-1/2 pointer-events-none" />
            <input
              v-model="busquedaUsuario"
              type="text"
              placeholder="Buscar usuario o rol..."
              class="w-full pl-8 pr-3 py-2 sm:py-1.5 text-base sm:text-xs bg-slate-50 border border-slate-200 rounded-lg text-slate-700 placeholder:text-slate-400 focus:outline-none focus:ring-2 focus:ring-indigo-500/20 focus:border-indigo-400"
            />
          </div>
        </div>

        <div class="flex-1 overflow-y-auto p-2 space-y-1">
          <!-- Canal General -->
          <button
            type="button"
            @click="seleccionarCanal('general')"
            class="w-full text-left px-2.5 py-2.5 rounded-xl flex items-center gap-2.5 transition-colors border"
            :class="
              canalActual === 'general'
                ? 'bg-indigo-50/90 border-indigo-200 text-indigo-950'
                : 'bg-transparent border-transparent hover:bg-slate-50 text-slate-700'
            "
          >
            <div
              class="w-9 h-9 rounded-xl flex items-center justify-center shrink-0"
              :class="canalActual === 'general' ? 'bg-indigo-600 text-white' : 'bg-indigo-100 text-indigo-600'"
            >
              <Hash class="w-4 h-4" />
            </div>
            <div class="flex-1 min-w-0">
              <div class="flex items-center justify-between gap-1">
                <span class="text-xs font-semibold truncate">General</span>
                <span
                  v-if="generalInfo.hora_corta"
                  class="text-[10px] shrink-0"
                  :class="(generalInfo.no_leidos || 0) > 0 ? 'text-emerald-600 font-semibold' : 'text-slate-400'"
                >
                  {{ generalInfo.hora_corta }}
                </span>
              </div>
              <div class="flex items-center justify-between gap-1.5 mt-0.5">
                <p v-if="generalEscribiendoTexto" class="text-[11px] text-emerald-600 font-semibold truncate animate-pulse">
                  {{ generalEscribiendoTexto }}
                </p>
                <p v-else class="text-[11px] text-slate-500 truncate">
                  <template v-if="generalInfo.ultimo_texto">
                    <span class="font-medium text-slate-600">{{ generalInfo.ultimo_remitente }}:</span>
                    {{ generalInfo.ultimo_texto }}
                  </template>
                  <template v-else>Canal grupal del equipo</template>
                </p>
                <span
                  v-if="(generalInfo.no_leidos || 0) > 0 && canalActual !== 'general'"
                  class="min-w-[19px] h-[19px] px-1.5 rounded-full bg-emerald-500 text-white text-[10px] font-bold flex items-center justify-center shrink-0"
                >
                  {{ (generalInfo.no_leidos || 0) > 99 ? '99+' : generalInfo.no_leidos }}
                </span>
              </div>
            </div>
          </button>

          <div class="px-2 pt-2 pb-1 flex items-center justify-between">
            <span class="text-[10px] font-semibold uppercase tracking-wider text-slate-400">
              Mensajes directos ({{ usuariosFiltrados.length }})
            </span>
          </div>

          <div v-if="usuariosFiltrados.length === 0" class="px-3 py-6 text-center text-xs text-slate-400">
            Sin usuarios que coincidan
          </div>

          <!-- Lista de Usuarios -->
          <button
            v-for="u in usuariosFiltrados"
            :key="u.usuario_id"
            type="button"
            @click="seleccionarCanal(u.canal)"
            class="w-full text-left px-2.5 py-2 rounded-xl flex items-center gap-2.5 transition-colors border"
            :class="
              canalActual === u.canal
                ? 'bg-indigo-50/90 border-indigo-200'
                : 'bg-transparent border-transparent hover:bg-slate-50'
            "
          >
            <div class="relative shrink-0">
              <div
                class="w-9 h-9 rounded-full flex items-center justify-center text-xs font-bold"
                :class="
                  u.en_linea
                    ? 'bg-indigo-100 text-indigo-700'
                    : 'bg-slate-100 text-slate-500'
                "
              >
                {{ iniciales(u.nombre) }}
              </div>
              <span
                class="absolute -bottom-0.5 -right-0.5 w-3 h-3 rounded-full border-2 border-white"
                :class="u.en_linea ? 'bg-emerald-500' : 'bg-slate-300'"
                :title="u.en_linea ? 'En línea' : 'Desconectado'"
              />
            </div>

            <div class="flex-1 min-w-0">
              <div class="flex items-center justify-between gap-1">
                <span class="text-xs font-semibold text-slate-800 truncate">
                  {{ u.nombre }}
                </span>
                <span
                  v-if="u.hora_corta"
                  class="text-[10px] shrink-0"
                  :class="u.no_leidos > 0 ? 'text-emerald-600 font-semibold' : 'text-slate-400'"
                >
                  {{ u.hora_corta }}
                </span>
              </div>

              <div class="flex items-center justify-between gap-1.5 mt-0.5">
                <p v-if="u.escribiendo" class="text-[11px] text-emerald-600 font-semibold truncate animate-pulse">
                  escribiendo...
                </p>
                <p v-else class="text-[11px] text-slate-500 truncate">
                  <template v-if="u.ultimo_texto">
                    <span v-if="u.ultimo_es_mio" class="text-slate-400">Tú: </span>
                    {{ u.ultimo_texto }}
                  </template>
                  <template v-else>
                    <span :class="u.en_linea ? 'text-emerald-600 font-medium' : 'text-slate-400'">
                      {{ u.en_linea ? 'En línea' : 'Desconectado' }}
                    </span>
                    <span v-if="u.rol" class="text-slate-400"> · {{ u.rol }}</span>
                  </template>
                </p>

                <span
                  v-if="u.no_leidos > 0"
                  class="min-w-[19px] h-[19px] px-1.5 rounded-full bg-emerald-500 text-white text-[10px] font-bold flex items-center justify-center shrink-0"
                >
                  {{ u.no_leidos > 99 ? '99+' : u.no_leidos }}
                </span>
              </div>
            </div>
          </button>
        </div>
      </aside>

      <!-- Área principal de conversación -->
      <section
        class="flex-1 flex-col min-w-0 min-h-0 bg-slate-50"
        :class="vistaMovil === 'chat' ? 'flex' : 'hidden sm:flex'"
      >
        <!-- Header conversación -->
        <div class="px-3 sm:px-4 py-2.5 bg-white border-b border-slate-200 flex items-center justify-between gap-2 shrink-0">
          <div class="flex items-center gap-2.5 min-w-0">
            <button
              type="button"
              @click="vistaMovil = 'lista'"
              class="sm:hidden p-1.5 -ml-1 rounded-lg text-slate-500 hover:text-slate-700 hover:bg-slate-100"
              aria-label="Volver a contactos"
            >
              <ArrowLeft class="w-4 h-4" />
            </button>

            <template v-if="canalActual === 'general'">
              <div class="w-8 h-8 rounded-xl bg-indigo-600 text-white flex items-center justify-center shrink-0">
                <Hash class="w-4 h-4" />
              </div>
              <div class="min-w-0">
                <h4 class="text-sm font-semibold text-slate-900 truncate">Canal General</h4>
                <p v-if="escribiendoTexto" class="text-[11px] text-emerald-600 font-semibold truncate animate-pulse">
                  {{ escribiendoTexto }}
                </p>
                <p v-else class="text-[11px] text-slate-500 truncate">
                  {{ totalEnLinea }} usuario{{ totalEnLinea === 1 ? '' : 's' }} en línea · Todo el equipo
                </p>
              </div>
            </template>

            <template v-else-if="contactoActivo">
              <div class="relative shrink-0">
                <div class="w-8 h-8 rounded-full bg-indigo-100 text-indigo-700 flex items-center justify-center text-xs font-bold">
                  {{ iniciales(contactoActivo.nombre) }}
                </div>
                <span
                  class="absolute -bottom-0.5 -right-0.5 w-2.5 h-2.5 rounded-full border-2 border-white"
                  :class="contactoActivo.en_linea ? 'bg-emerald-500' : 'bg-slate-300'"
                />
              </div>
              <div class="min-w-0">
                <div class="flex items-center gap-1.5">
                  <h4 class="text-sm font-semibold text-slate-900 truncate">{{ contactoActivo.nombre }}</h4>
                  <span
                    v-if="contactoActivo.rol"
                    class="hidden sm:inline-flex px-1.5 py-0.5 rounded bg-slate-100 text-slate-600 text-[10px] font-medium"
                  >
                    {{ contactoActivo.rol }}
                  </span>
                </div>
                <p
                  v-if="escribiendoTexto"
                  class="text-[11px] text-emerald-600 font-semibold truncate animate-pulse"
                >
                  {{ escribiendoTexto }}
                </p>
                <p
                  v-else
                  class="text-[11px] truncate"
                  :class="contactoActivo.en_linea ? 'text-emerald-600 font-medium' : 'text-slate-400'"
                >
                  {{
                    contactoActivo.en_linea
                      ? 'En línea ahora'
                      : contactoActivo.fecha_conexion
                        ? `Últ. actividad ${contactoActivo.fecha_conexion}`
                        : 'Desconectado'
                  }}
                </p>
              </div>
            </template>
          </div>

          <!-- Acción vaciar chat con confirmación inline -->
          <div
            v-if="mensajes.length > 0 && (canalActual !== 'general' || isMaster)"
            class="flex items-center gap-1.5 shrink-0"
          >
            <template v-if="confirmandoVaciar">
              <span class="text-[11px] text-rose-600 font-medium hidden sm:inline">¿Vaciar chat?</span>
              <button
                type="button"
                @click="vaciarConversacion"
                :disabled="vaciando"
                class="px-2.5 py-1 rounded-lg bg-rose-600 hover:bg-rose-700 text-white text-[11px] font-semibold transition-colors disabled:opacity-60"
              >
                {{ vaciando ? 'Vaciando...' : 'Confirmar' }}
              </button>
              <button
                type="button"
                @click="confirmandoVaciar = false"
                :disabled="vaciando"
                class="px-2 py-1 rounded-lg bg-slate-100 hover:bg-slate-200 text-slate-600 text-[11px] font-medium transition-colors"
              >
                Cancelar
              </button>
            </template>
            <button
              v-else
              type="button"
              @click="confirmandoVaciar = true"
              class="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg text-[11px] font-medium text-slate-500 hover:text-rose-600 hover:bg-rose-50 border border-transparent hover:border-rose-200 transition-colors"
              title="Eliminar mensajes de esta conversación"
            >
              <Trash2 class="w-3.5 h-3.5" />
              <span class="hidden sm:inline">Vaciar</span>
            </button>
          </div>
        </div>

        <!-- Banner de error -->
        <div
          v-if="errorMsg"
          class="mx-3 mt-2 px-3 py-2 rounded-lg bg-rose-50 border border-rose-200 text-rose-700 text-xs flex items-center justify-between gap-2"
        >
          <span>{{ errorMsg }}</span>
          <button type="button" @click="errorMsg = ''" class="text-rose-500 hover:text-rose-700 font-semibold">
            Cerrar
          </button>
        </div>

        <!-- Hilo de mensajes -->
        <div
          ref="mensajesContainerRef"
          class="flex-1 overflow-y-auto px-3 sm:px-4 py-3 space-y-2.5 min-h-0"
        >
          <div v-if="cargandoMensajes" class="h-full flex items-center justify-center text-slate-400">
            <Loader2 class="w-5 h-5 animate-spin text-indigo-500" />
          </div>

          <div
            v-else-if="mensajes.length === 0"
            class="h-full flex flex-col items-center justify-center text-center px-6 py-8 text-slate-400"
          >
            <div class="w-11 h-11 rounded-2xl bg-white border border-slate-200 flex items-center justify-center mb-2.5 text-indigo-500 shadow-sm">
              <MessageSquare class="w-5 h-5" />
            </div>
            <p class="text-xs font-semibold text-slate-600">
              {{
                canalActual === 'general'
                  ? 'Aún no hay mensajes en General'
                  : `Inicia la conversación con ${contactoActivo?.nombre || 'este usuario'}`
              }}
            </p>
            <p class="text-[11px] text-slate-400 mt-1">
              Los mensajes enviados aparecen en tiempo real para el equipo conectado.
            </p>
          </div>

          <template v-else>
            <template v-for="(msg, idx) in mensajes" :key="msg.id">
              <!-- Separador de día -->
              <div v-if="mostrarSeparadorFecha(idx)" class="flex justify-center my-2">
                <span class="px-2.5 py-0.5 rounded-full bg-white border border-slate-200 text-[10px] font-medium text-slate-500 shadow-xs">
                  {{ formatearDia(etiquetaFecha(msg.fecha_hora)) }}
                </span>
              </div>

              <!-- Burbuja -->
              <div
                class="group flex items-end gap-1.5"
                :class="msg.remitente_id === currentUid ? 'justify-end' : 'justify-start'"
              >
                <!-- Botón eliminar (mensaje propio) -->
                <button
                  v-if="msg.remitente_id === currentUid && puedeEliminarMensaje(msg)"
                  type="button"
                  @click="borrarMensaje(msg)"
                  :disabled="eliminandoMsgId === msg.id"
                  class="opacity-70 sm:opacity-0 sm:group-hover:opacity-100 p-1 rounded-md text-slate-400 hover:text-rose-600 hover:bg-rose-50 transition-all shrink-0"
                  title="Eliminar mensaje"
                >
                  <Loader2 v-if="eliminandoMsgId === msg.id" class="w-3.5 h-3.5 animate-spin" />
                  <Trash2 v-else class="w-3.5 h-3.5" />
                </button>

                <div
                  class="max-w-[82%] sm:max-w-[74%] rounded-2xl px-3.5 py-2 shadow-xs"
                  :class="
                    msg.remitente_id === currentUid
                      ? 'bg-indigo-600 text-white rounded-br-sm'
                      : 'bg-white border border-slate-200 text-slate-800 rounded-bl-sm'
                  "
                >
                  <div
                    v-if="canalActual === 'general' && msg.remitente_id !== currentUid"
                    class="flex items-center gap-1.5 mb-0.5"
                  >
                    <span class="text-[11px] font-semibold text-indigo-700">
                      {{ msg.remitente_nombre }}
                    </span>
                    <span
                      v-if="msg.remitente_rol"
                      class="text-[9px] px-1 py-0.2 rounded bg-slate-100 text-slate-500 font-medium"
                    >
                      {{ msg.remitente_rol }}
                    </span>
                  </div>

                  <p class="text-[13px] leading-relaxed whitespace-pre-wrap break-words">{{ msg.texto }}</p>

                  <div
                    class="flex items-center justify-end gap-1 mt-1 text-[10px]"
                    :class="msg.remitente_id === currentUid ? 'text-indigo-100/90' : 'text-slate-400'"
                  >
                    <span>{{ msg.hora_corta }}</span>
                    <template v-if="msg.remitente_id === currentUid && canalActual !== 'general'">
                      <CheckCheck v-if="msg.leido" class="w-3 h-3 text-emerald-300" />
                      <Check v-else class="w-3 h-3 text-indigo-200" />
                    </template>
                  </div>
                </div>

                <!-- Botón eliminar (para master sobre mensajes entrantes) -->
                <button
                  v-if="msg.remitente_id !== currentUid && puedeEliminarMensaje(msg)"
                  type="button"
                  @click="borrarMensaje(msg)"
                  :disabled="eliminandoMsgId === msg.id"
                  class="opacity-70 sm:opacity-0 sm:group-hover:opacity-100 p-1 rounded-md text-slate-400 hover:text-rose-600 hover:bg-rose-50 transition-all shrink-0"
                  title="Eliminar mensaje"
                >
                  <Loader2 v-if="eliminandoMsgId === msg.id" class="w-3.5 h-3.5 animate-spin" />
                  <Trash2 v-else class="w-3.5 h-3.5" />
                </button>
              </div>
            </template>
          </template>

          <!-- Indicador visual tipo WhatsApp "escribiendo..." -->
          <div v-if="escribiendoActual.length > 0" class="flex items-end gap-1.5 justify-start pt-1">
            <div class="bg-white border border-slate-200 rounded-2xl rounded-bl-sm px-3.5 py-2.5 shadow-xs inline-flex flex-col gap-1">
              <span v-if="canalActual === 'general'" class="text-[10px] font-semibold text-emerald-600">
                {{ escribiendoTexto }}
              </span>
              <div class="flex items-center gap-1 h-3">
                <span class="w-1.5 h-1.5 rounded-full bg-emerald-500 animate-bounce" style="animation-delay: 0ms" />
                <span class="w-1.5 h-1.5 rounded-full bg-emerald-500 animate-bounce" style="animation-delay: 150ms" />
                <span class="w-1.5 h-1.5 rounded-full bg-emerald-500 animate-bounce" style="animation-delay: 300ms" />
              </div>
            </div>
          </div>
        </div>

        <!-- Barra de envío -->
        <form
          @submit.prevent="enviar"
          class="p-2.5 sm:p-3 bg-white border-t border-slate-200 flex items-end gap-2 shrink-0"
        >
          <textarea
            ref="inputMensajeRef"
            v-model="textoNuevo"
            rows="1"
            maxlength="2000"
            @input="alEscribirTexto"
            @keydown="manejarTecla"
            :placeholder="
              canalActual === 'general'
                ? 'Escribe un mensaje para todo el equipo...'
                : `Escribe un mensaje para ${contactoActivo?.nombre || 'el usuario'}...`
            "
            class="flex-1 resize-none px-3 py-2 text-sm bg-slate-50 border border-slate-200 rounded-xl text-slate-800 placeholder:text-slate-400 focus:outline-none focus:ring-2 focus:ring-indigo-500/20 focus:border-indigo-400 max-h-28 leading-snug"
          />
          <button
            type="submit"
            :disabled="enviando || !textoNuevo.trim()"
            class="h-9 px-3.5 rounded-xl bg-indigo-600 hover:bg-indigo-700 text-white text-xs font-semibold inline-flex items-center gap-1.5 transition-colors disabled:opacity-45 disabled:pointer-events-none shrink-0"
          >
            <Loader2 v-if="enviando" class="w-3.5 h-3.5 animate-spin" />
            <Send v-else class="w-3.5 h-3.5" />
            <span class="hidden sm:inline">Enviar</span>
          </button>
        </form>
      </section>
    </div>
  </div>
</template>
