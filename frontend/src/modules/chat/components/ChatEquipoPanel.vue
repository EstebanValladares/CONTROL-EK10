<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import {
  ArrowLeft,
  Check,
  CheckCheck,
  Copy,
  Hash,
  Loader2,
  MessageCircle,
  MessageSquare,
  Palette,
  Reply,
  Search,
  Send,
  Trash2,
  Users,
  X,
} from 'lucide-vue-next'
import { useAuthStore } from '../../login/store'
import {
  deleteChatMensaje,
  fetchChatMensajes,
  fetchChatTema,
  fetchChatUsuarios,
  postChatEscribiendo,
  postChatPresencia,
  postEnviarMensaje,
  postVaciarChat,
  putChatTema,
  type ChatEscribiendoUser,
  type ChatGeneralInfo,
  type ChatMensaje,
  type ChatUsuarioItem,
} from '../api'

const props = withDefaults(
  defineProps<{
    modoFlotante?: boolean
    canalInicial?: string
  }>(),
  {
    modoFlotante: false,
    canalInicial: 'general',
  },
)

export interface ChatBurbujaPayload {
  canal: string
  titulo: string
  iniciales: string
  enLinea: boolean
  accent: string
  accentSoft: string
}

const emit = defineEmits<{
  (e: 'actualizado'): void
  (e: 'minimizar-burbuja', payload: ChatBurbujaPayload): void
  (e: 'cambio-canal', payload: ChatBurbujaPayload): void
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
const vistaMovil = ref<'lista' | 'chat'>(props.modoFlotante ? 'chat' : 'lista')

const canalActual = ref(props.canalInicial || 'general')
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
const respondiendoA = ref<ChatMensaje | null>(null)
const mensajeResaltadoId = ref<number | null>(null)
const copiadoMsgId = ref<number | null>(null)
const selectorTemaAbierto = ref(false)
const menuContextual = ref<{
  abierto: boolean
  x: number
  y: number
  msg: ChatMensaje | null
}>({
  abierto: false,
  x: 0,
  y: 0,
  msg: null,
})

interface ChatTheme {
  id: string
  nombre: string
  grupo: 'pastel' | 'clasico'
  swatch: string
  bgChat: string
  bubbleBg: string
  bubbleText: string
  bubbleMeta: string
  bubbleCheckRead: string
  bubbleCheckSent: string
  quoteOnMineBg: string
  quoteOnMineBorder: string
  quoteOnMineAuthor: string
  quoteOnOtherBg: string
  quoteOnOtherBorder: string
  accent: string
  accentSoft: string
  buttonBg: string
}

const CHAT_THEMES: ChatTheme[] = [
  {
    id: 'lavanda',
    nombre: 'Lavanda',
    grupo: 'pastel',
    swatch: '#c4b5fd',
    bgChat: '#faf7ff',
    bubbleBg: '#e9d5ff',
    bubbleText: '#3b0764',
    bubbleMeta: '#6b21a8',
    bubbleCheckRead: '#7c3aed',
    bubbleCheckSent: '#9333ea',
    quoteOnMineBg: 'rgba(255, 255, 255, 0.58)',
    quoteOnMineBorder: '#8b5cf6',
    quoteOnMineAuthor: '#6d28d9',
    quoteOnOtherBg: '#f5f3ff',
    quoteOnOtherBorder: '#a78bfa',
    accent: '#7c3aed',
    accentSoft: '#f3e8ff',
    buttonBg: '#7c3aed',
  },
  {
    id: 'rosa',
    nombre: 'Rosa',
    grupo: 'pastel',
    swatch: '#f9a8d4',
    bgChat: '#fff6f9',
    bubbleBg: '#fce7f3',
    bubbleText: '#831843',
    bubbleMeta: '#9d174d',
    bubbleCheckRead: '#db2777',
    bubbleCheckSent: '#ec4899',
    quoteOnMineBg: 'rgba(255, 255, 255, 0.62)',
    quoteOnMineBorder: '#ec4899',
    quoteOnMineAuthor: '#be185d',
    quoteOnOtherBg: '#fdf2f8',
    quoteOnOtherBorder: '#f472b6',
    accent: '#db2777',
    accentSoft: '#fce7f3',
    buttonBg: '#db2777',
  },
  {
    id: 'durazno',
    nombre: 'Durazno',
    grupo: 'pastel',
    swatch: '#fdba74',
    bgChat: '#fffaf5',
    bubbleBg: '#ffedd5',
    bubbleText: '#7c2d12',
    bubbleMeta: '#9a3412',
    bubbleCheckRead: '#ea580c',
    bubbleCheckSent: '#f97316',
    quoteOnMineBg: 'rgba(255, 255, 255, 0.62)',
    quoteOnMineBorder: '#f97316',
    quoteOnMineAuthor: '#c2410c',
    quoteOnOtherBg: '#fff7ed',
    quoteOnOtherBorder: '#fb923c',
    accent: '#ea580c',
    accentSoft: '#ffedd5',
    buttonBg: '#ea580c',
  },
  {
    id: 'menta',
    nombre: 'Menta',
    grupo: 'pastel',
    swatch: '#6ee7b7',
    bgChat: '#f2fdf7',
    bubbleBg: '#d1fae5',
    bubbleText: '#064e3b',
    bubbleMeta: '#047857',
    bubbleCheckRead: '#059669',
    bubbleCheckSent: '#10b981',
    quoteOnMineBg: 'rgba(255, 255, 255, 0.6)',
    quoteOnMineBorder: '#10b981',
    quoteOnMineAuthor: '#047857',
    quoteOnOtherBg: '#ecfdf5',
    quoteOnOtherBorder: '#34d399',
    accent: '#059669',
    accentSoft: '#d1fae5',
    buttonBg: '#059669',
  },
  {
    id: 'cielo',
    nombre: 'Cielo',
    grupo: 'pastel',
    swatch: '#93c5fd',
    bgChat: '#f4f9ff',
    bubbleBg: '#dbeafe',
    bubbleText: '#1e3a8a',
    bubbleMeta: '#1d4ed8',
    bubbleCheckRead: '#2563eb',
    bubbleCheckSent: '#3b82f6',
    quoteOnMineBg: 'rgba(255, 255, 255, 0.62)',
    quoteOnMineBorder: '#3b82f6',
    quoteOnMineAuthor: '#1d4ed8',
    quoteOnOtherBg: '#eff6ff',
    quoteOnOtherBorder: '#60a5fa',
    accent: '#2563eb',
    accentSoft: '#dbeafe',
    buttonBg: '#2563eb',
  },
  {
    id: 'purpura',
    nombre: 'Messenger',
    grupo: 'clasico',
    swatch: '#9333ea',
    bgChat: '#faf7ff',
    bubbleBg: 'linear-gradient(135deg, #7c3aed 0%, #a855f7 100%)',
    bubbleText: '#ffffff',
    bubbleMeta: 'rgba(255, 255, 255, 0.82)',
    bubbleCheckRead: '#86efac',
    bubbleCheckSent: 'rgba(255, 255, 255, 0.78)',
    quoteOnMineBg: 'rgba(255, 255, 255, 0.16)',
    quoteOnMineBorder: '#f5d0fe',
    quoteOnMineAuthor: '#ffffff',
    quoteOnOtherBg: '#f5f3ff',
    quoteOnOtherBorder: '#9333ea',
    accent: '#9333ea',
    accentSoft: '#f3e8ff',
    buttonBg: '#9333ea',
  },
  {
    id: 'indigo',
    nombre: 'Indigo',
    grupo: 'clasico',
    swatch: '#4f46e5',
    bgChat: '#f8fafc',
    bubbleBg: '#4f46e5',
    bubbleText: '#ffffff',
    bubbleMeta: 'rgba(224, 231, 255, 0.9)',
    bubbleCheckRead: '#6ee7b7',
    bubbleCheckSent: '#c7d2fe',
    quoteOnMineBg: 'rgba(255, 255, 255, 0.15)',
    quoteOnMineBorder: '#a5b4fc',
    quoteOnMineAuthor: '#ffffff',
    quoteOnOtherBg: '#eef2ff',
    quoteOnOtherBorder: '#6366f1',
    accent: '#4f46e5',
    accentSoft: '#e0e7ff',
    buttonBg: '#4f46e5',
  },
  {
    id: 'grafito',
    nombre: 'Grafito',
    grupo: 'clasico',
    swatch: '#334155',
    bgChat: '#f8fafc',
    bubbleBg: '#334155',
    bubbleText: '#ffffff',
    bubbleMeta: 'rgba(226, 232, 240, 0.85)',
    bubbleCheckRead: '#6ee7b7',
    bubbleCheckSent: '#cbd5e1',
    quoteOnMineBg: 'rgba(255, 255, 255, 0.14)',
    quoteOnMineBorder: '#94a3b8',
    quoteOnMineAuthor: '#ffffff',
    quoteOnOtherBg: '#f1f5f9',
    quoteOnOtherBorder: '#64748b',
    accent: '#334155',
    accentSoft: '#e2e8f0',
    buttonBg: '#334155',
  },
]

const themeStorageKey = computed(() => `ek10_chat_theme_${currentUid.value || 'anon'}`)
const temaId = ref<string>('indigo')

async function cargarTemaGuardado() {
  try {
    const saved = localStorage.getItem(themeStorageKey.value)
    if (saved && CHAT_THEMES.some((t) => t.id === saved)) {
      temaId.value = saved
    } else {
      temaId.value = 'indigo'
    }
  } catch {
    temaId.value = 'indigo'
  }
  if (!currentUid.value) return
  try {
    const res = await fetchChatTema()
    if (res.tema_id && CHAT_THEMES.some((t) => t.id === res.tema_id)) {
      temaId.value = res.tema_id
      try {
        localStorage.setItem(themeStorageKey.value, res.tema_id)
      } catch {
        // ignore storage errors
      }
    }
  } catch {
    // keep local fallback
  }
}

function elegirTema(id: string) {
  temaId.value = id
  selectorTemaAbierto.value = false
  try {
    localStorage.setItem(themeStorageKey.value, id)
  } catch {
    // ignore storage errors
  }
  if (currentUid.value) {
    void putChatTema(id).catch(() => {})
  }
}

const temaActual = computed<ChatTheme>(
  () => CHAT_THEMES.find((t) => t.id === temaId.value) ?? CHAT_THEMES[6]!,
)

let highlightTimer: number | null = null
let copyTimer: number | null = null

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
  respondiendoA.value = null
  selectorTemaAbierto.value = false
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
    const reply = respondiendoA.value
    const res = await postEnviarMensaje({
      canal: canalEnvio,
      texto,
      destinatario_id: contacto ? contacto.usuario_id : '',
      destinatario_nombre: contacto ? contacto.nombre : '',
      reply_to_id: reply ? reply.id : null,
      reply_to_nombre: reply ? reply.remitente_nombre : '',
      reply_to_texto: reply ? reply.texto.slice(0, 220) : '',
    })
    textoNuevo.value = ''
    respondiendoA.value = null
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
  if (ev.key === 'Escape' && respondiendoA.value) {
    ev.preventDefault()
    respondiendoA.value = null
    return
  }
  if (ev.key === 'Enter' && !ev.shiftKey) {
    ev.preventDefault()
    void enviar()
  }
}

function iniciarRespuesta(msg: ChatMensaje) {
  respondiendoA.value = msg
  void nextTick(() => {
    inputMensajeRef.value?.focus()
  })
}

async function copiarTextoMensaje(msg: ChatMensaje) {
  try {
    await navigator.clipboard.writeText(msg.texto)
    copiadoMsgId.value = msg.id
    if (copyTimer !== null) window.clearTimeout(copyTimer)
    copyTimer = window.setTimeout(() => {
      copiadoMsgId.value = null
    }, 1500)
  } catch {
    // ignore clipboard errors
  }
}

let longPressTimer: number | null = null

function abrirMenuContextualCoords(clientX: number, clientY: number, msg: ChatMensaje) {
  selectorTemaAbierto.value = false
  const menuW = 188
  const menuH = puedeEliminarMensaje(msg) ? 136 : 92
  const vw = window.innerWidth
  const vh = window.innerHeight
  const x = Math.max(8, Math.min(clientX, vw - menuW - 8))
  const y = Math.max(8, Math.min(clientY, vh - menuH - 8))
  menuContextual.value = { abierto: true, x, y, msg }
}

function abrirMenuContextual(ev: MouseEvent, msg: ChatMensaje) {
  abrirMenuContextualCoords(ev.clientX, ev.clientY, msg)
}

function iniciarToqueLargo(ev: TouchEvent, msg: ChatMensaje) {
  if (longPressTimer !== null) window.clearTimeout(longPressTimer)
  const touch = ev.touches[0]
  if (!touch) return
  const tx = touch.clientX
  const ty = touch.clientY
  longPressTimer = window.setTimeout(() => {
    longPressTimer = null
    abrirMenuContextualCoords(tx, ty, msg)
  }, 460)
}

function cancelarToqueLargo() {
  if (longPressTimer !== null) {
    window.clearTimeout(longPressTimer)
    longPressTimer = null
  }
}

function cerrarMenuContextual() {
  if (menuContextual.value.abierto) {
    menuContextual.value = { abierto: false, x: 0, y: 0, msg: null }
  }
}

function accionMenuResponder() {
  const m = menuContextual.value.msg
  cerrarMenuContextual()
  if (m) iniciarRespuesta(m)
}

function accionMenuCopiar() {
  const m = menuContextual.value.msg
  cerrarMenuContextual()
  if (m) void copiarTextoMensaje(m)
}

function accionMenuEliminar() {
  const m = menuContextual.value.msg
  cerrarMenuContextual()
  if (m) void borrarMensaje(m)
}

function alTeclaGlobal(ev: KeyboardEvent) {
  if (ev.key === 'Escape') {
    cerrarMenuContextual()
    selectorTemaAbierto.value = false
  }
}

function irAMensajeOriginal(msgId: number) {
  const container = mensajesContainerRef.value
  if (!container) return
  const target = container.querySelector(`[data-msg-id="${msgId}"]`) as HTMLElement | null
  if (!target) return
  target.scrollIntoView({ behavior: 'smooth', block: 'center' })
  mensajeResaltadoId.value = msgId
  if (highlightTimer !== null) window.clearTimeout(highlightTimer)
  highlightTimer = window.setTimeout(() => {
    mensajeResaltadoId.value = null
  }, 1600)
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
  respondiendoA.value = null
})

function construirPayloadBurbuja(): ChatBurbujaPayload {
  const contacto = contactoActivo.value
  const esGeneral = canalActual.value === 'general' || !contacto
  return {
    canal: canalActual.value,
    titulo: esGeneral ? 'Canal General' : contacto.nombre,
    iniciales: esGeneral ? '#' : iniciales(contacto.nombre),
    enLinea: esGeneral ? totalEnLinea.value > 0 : contacto.en_linea,
    accent: temaActual.value.accent,
    accentSoft: temaActual.value.accentSoft,
  }
}

function emitirMinimizarBurbuja() {
  selectorTemaAbierto.value = false
  cerrarMenuContextual()
  emit('minimizar-burbuja', construirPayloadBurbuja())
}

watch(
  [canalActual, contactoActivo, temaActual, totalEnLinea],
  () => {
    emit('cambio-canal', construirPayloadBurbuja())
  },
)

watch(currentUid, () => {
  cargarTemaGuardado()
}, { immediate: true })

onMounted(async () => {
  window.addEventListener('keydown', alTeclaGlobal)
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
  window.removeEventListener('keydown', alTeclaGlobal)
  detenerEstadoEscribiendo()
  if (pollTimer !== null) {
    window.clearInterval(pollTimer)
    pollTimer = null
  }
  if (highlightTimer !== null) window.clearTimeout(highlightTimer)
  if (copyTimer !== null) window.clearTimeout(copyTimer)
  if (longPressTimer !== null) window.clearTimeout(longPressTimer)
})
</script>

<template>
  <div
    class="flex flex-col bg-slate-50 overflow-hidden"
    :class="
      props.modoFlotante
        ? 'h-full w-full'
        : 'h-[calc(100dvh-9.5rem)] min-h-[380px] sm:h-[72vh] sm:max-h-[680px] border border-slate-200 rounded-2xl'
    "
  >
    <div v-if="cargandoInicial" class="flex-1 flex flex-col items-center justify-center gap-2 text-slate-500">
      <Loader2 class="w-6 h-6 animate-spin text-indigo-600" />
      <p class="text-xs font-medium">Conectando al chat del equipo...</p>
    </div>

    <div v-else class="flex-1 flex min-h-0 overflow-hidden">
      <!-- Sidebar de canales y usuarios -->
      <aside
        class="shrink-0 bg-white border-r border-slate-200 flex-col min-h-0"
        :class="
          props.modoFlotante
            ? vistaMovil === 'lista'
              ? 'flex w-full'
              : 'hidden'
            : [
                'w-full sm:w-64 lg:w-72',
                vistaMovil === 'lista' ? 'flex' : 'hidden sm:flex',
              ]
        "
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
        class="flex-1 flex-col min-w-0 min-h-0 transition-colors duration-300"
        :style="{ backgroundColor: temaActual.bgChat }"
        :class="
          props.modoFlotante
            ? vistaMovil === 'chat'
              ? 'flex'
              : 'hidden'
            : vistaMovil === 'chat'
              ? 'flex'
              : 'hidden sm:flex'
        "
      >
        <!-- Header conversación -->
        <div class="relative z-30 px-3 sm:px-4 py-2.5 bg-white border-b border-slate-200 flex items-center justify-between gap-2 shrink-0">
          <div class="flex items-center gap-2.5 min-w-0">
            <button
              type="button"
              @click="vistaMovil = 'lista'"
              class="p-1.5 -ml-1 rounded-lg text-slate-500 hover:text-slate-700 hover:bg-slate-100 cursor-pointer"
              :class="props.modoFlotante ? '' : 'sm:hidden'"
              aria-label="Volver a contactos"
              title="Cambiar conversación"
            >
              <ArrowLeft class="w-4 h-4" />
            </button>

            <template v-if="canalActual === 'general'">
              <div
                class="w-8 h-8 rounded-xl text-white flex items-center justify-center shrink-0 transition-colors"
                :style="{ backgroundColor: temaActual.accent }"
              >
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
                <div
                  class="w-8 h-8 rounded-full flex items-center justify-center text-xs font-bold transition-colors"
                  :style="{ backgroundColor: temaActual.accentSoft, color: temaActual.accent }"
                >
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

          <!-- Acciones del header: Burbuja flotante + Selector de color personal + Vaciar chat -->
          <div class="flex items-center gap-1.5 shrink-0">
            <button
              v-if="!props.modoFlotante"
              type="button"
              @click="emitirMinimizarBurbuja"
              class="inline-flex items-center justify-center p-1.5 rounded-lg text-slate-500 hover:text-indigo-600 hover:bg-indigo-50 border border-slate-200/80 transition-colors cursor-pointer"
              title="Pasar a burbuja flotante (estilo Messenger)"
            >
              <MessageCircle class="w-4 h-4" />
            </button>

            <div class="relative">
              <button
                type="button"
                @click="selectorTemaAbierto = !selectorTemaAbierto"
                class="inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg text-[11px] font-medium text-slate-600 hover:bg-slate-100 border border-slate-200/80 transition-colors cursor-pointer"
                title="Personalizar color del chat (solo visible para ti)"
              >
                <span
                  class="w-3 h-3 rounded-full ring-1 ring-black/10 shrink-0"
                  :style="{ backgroundColor: temaActual.swatch }"
                />
                <Palette class="w-3.5 h-3.5 text-slate-500" />
                <span v-if="!props.modoFlotante" class="hidden md:inline">Tema</span>
              </button>

              <!-- Backdrop invisible para cerrar popover al hacer clic fuera -->
              <div
                v-if="selectorTemaAbierto"
                class="fixed inset-0 z-40"
                @click="selectorTemaAbierto = false"
              />

              <!-- Popover de temas pastel y clásicos -->
              <div
                v-if="selectorTemaAbierto"
                class="absolute right-0 top-full mt-2 z-50 w-[min(18rem,calc(100vw-2rem))] rounded-2xl bg-white border border-slate-200 shadow-2xl p-3.5 space-y-3"
              >
                <div class="flex items-center justify-between">
                  <div>
                    <p class="text-xs font-bold text-slate-800">Color de tu chat</p>
                    <p class="text-[10px] text-slate-400">Solo tú ves este color</p>
                  </div>
                  <button
                    type="button"
                    @click="selectorTemaAbierto = false"
                    class="p-1 rounded-lg text-slate-400 hover:text-slate-600 hover:bg-slate-100 cursor-pointer"
                  >
                    <X class="w-3.5 h-3.5" />
                  </button>
                </div>

                <div class="space-y-1.5">
                  <p class="text-[10px] font-semibold uppercase tracking-wide text-slate-400">Tonos pastel</p>
                  <div class="grid grid-cols-5 gap-1">
                    <button
                      v-for="t in CHAT_THEMES.filter((x) => x.grupo === 'pastel')"
                      :key="t.id"
                      type="button"
                      @click="elegirTema(t.id)"
                      class="flex flex-col items-center gap-1 py-1.5 px-1 rounded-xl border transition-all cursor-pointer"
                      :class="
                        temaId === t.id
                          ? 'border-slate-800 bg-slate-50 shadow-xs'
                          : 'border-transparent hover:bg-slate-50'
                      "
                      :title="t.nombre"
                    >
                      <span
                        class="w-6 h-6 rounded-full flex items-center justify-center ring-1 ring-black/10"
                        :style="{ backgroundColor: t.swatch }"
                      >
                        <Check v-if="temaId === t.id" class="w-3.5 h-3.5 text-slate-900" :stroke-width="3" />
                      </span>
                      <span class="text-[10px] font-medium text-slate-600 leading-tight">{{ t.nombre }}</span>
                    </button>
                  </div>
                </div>

                <div class="space-y-1.5 pt-2 border-t border-slate-100">
                  <p class="text-[10px] font-semibold uppercase tracking-wide text-slate-400">Clásicos</p>
                  <div class="grid grid-cols-3 gap-1.5">
                    <button
                      v-for="t in CHAT_THEMES.filter((x) => x.grupo === 'clasico')"
                      :key="t.id"
                      type="button"
                      @click="elegirTema(t.id)"
                      class="flex items-center justify-center gap-1.5 px-2 py-1.5 rounded-xl border transition-all cursor-pointer"
                      :class="
                        temaId === t.id
                          ? 'border-slate-800 bg-slate-50 shadow-xs'
                          : 'border-slate-100 hover:bg-slate-50'
                      "
                    >
                      <span
                        class="w-3.5 h-3.5 rounded-full flex items-center justify-center shrink-0"
                        :style="{ background: t.bubbleBg }"
                      >
                        <Check v-if="temaId === t.id" class="w-2.5 h-2.5 text-white" :stroke-width="3" />
                      </span>
                      <span class="text-[10px] font-medium text-slate-700">{{ t.nombre }}</span>
                    </button>
                  </div>
                </div>
              </div>
            </div>

            <!-- Acción vaciar chat con confirmación inline -->
            <template v-if="mensajes.length > 0 && (canalActual !== 'general' || isMaster)">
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
                class="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg text-[11px] font-medium text-slate-500 hover:text-rose-600 hover:bg-rose-50 border border-transparent hover:border-rose-200 transition-colors cursor-pointer"
                title="Eliminar mensajes de esta conversación"
              >
                <Trash2 class="w-3.5 h-3.5" />
                <span v-if="!props.modoFlotante" class="hidden sm:inline">Vaciar</span>
              </button>
            </template>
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
          @scroll="cerrarMenuContextual"
          class="relative z-10 flex-1 overflow-y-auto px-3 sm:px-4 py-3 space-y-2.5 min-h-0"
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
                :data-msg-id="msg.id"
                class="group flex items-end gap-1.5 rounded-2xl transition-all duration-300"
                :class="[
                  msg.remitente_id === currentUid ? 'justify-end' : 'justify-start',
                  mensajeResaltadoId === msg.id ? 'ring-2 ring-offset-2 ring-amber-400/80 bg-amber-100/40 px-1 py-0.5' : '',
                ]"
              >
                <!-- Acciones (mensaje propio: izquierda) -->
                <div
                  v-if="msg.remitente_id === currentUid"
                  class="flex items-center gap-0.5 opacity-75 sm:opacity-0 sm:group-hover:opacity-100 transition-opacity shrink-0"
                >
                  <button
                    type="button"
                    @click="iniciarRespuesta(msg)"
                    class="p-1.5 rounded-lg text-slate-400 hover:text-slate-700 hover:bg-white/90 transition-colors cursor-pointer"
                    title="Responder"
                  >
                    <Reply class="w-3.5 h-3.5" />
                  </button>
                  <button
                    type="button"
                    @click="copiarTextoMensaje(msg)"
                    class="p-1.5 rounded-lg text-slate-400 hover:text-slate-700 hover:bg-white/90 transition-colors cursor-pointer"
                    title="Copiar texto"
                  >
                    <Check v-if="copiadoMsgId === msg.id" class="w-3.5 h-3.5 text-emerald-600" />
                    <Copy v-else class="w-3.5 h-3.5" />
                  </button>
                  <button
                    v-if="puedeEliminarMensaje(msg)"
                    type="button"
                    @click="borrarMensaje(msg)"
                    :disabled="eliminandoMsgId === msg.id"
                    class="p-1.5 rounded-lg text-slate-400 hover:text-rose-600 hover:bg-rose-50 transition-colors cursor-pointer"
                    title="Eliminar mensaje"
                  >
                    <Loader2 v-if="eliminandoMsgId === msg.id" class="w-3.5 h-3.5 animate-spin" />
                    <Trash2 v-else class="w-3.5 h-3.5" />
                  </button>
                </div>

                <div
                  @dblclick="iniciarRespuesta(msg)"
                  @contextmenu.prevent="abrirMenuContextual($event, msg)"
                  @touchstart.passive="iniciarToqueLargo($event, msg)"
                  @touchend="cancelarToqueLargo"
                  @touchmove="cancelarToqueLargo"
                  class="max-w-[82%] sm:max-w-[74%] rounded-2xl px-3.5 py-2 shadow-xs transition-colors select-text"
                  :class="
                    msg.remitente_id === currentUid
                      ? 'rounded-br-sm'
                      : 'bg-white border border-slate-200/90 text-slate-800 rounded-bl-sm'
                  "
                  :style="
                    msg.remitente_id === currentUid
                      ? { background: temaActual.bubbleBg, color: temaActual.bubbleText }
                      : undefined
                  "
                >
                  <div
                    v-if="canalActual === 'general' && msg.remitente_id !== currentUid"
                    class="flex items-center gap-1.5 mb-0.5"
                  >
                    <span class="text-[11px] font-semibold" :style="{ color: temaActual.accent }">
                      {{ msg.remitente_nombre }}
                    </span>
                    <span
                      v-if="msg.remitente_rol"
                      class="text-[9px] px-1 py-0.2 rounded bg-slate-100 text-slate-500 font-medium"
                    >
                      {{ msg.remitente_rol }}
                    </span>
                  </div>

                  <!-- Cita de mensaje respondido -->
                  <button
                    v-if="msg.reply_to"
                    type="button"
                    @click.stop="irAMensajeOriginal(msg.reply_to.id)"
                    class="w-full text-left mb-1.5 px-2.5 py-1.5 rounded-xl border-l-[3px] transition-opacity hover:opacity-90 cursor-pointer block"
                    :style="
                      msg.remitente_id === currentUid
                        ? {
                            backgroundColor: temaActual.quoteOnMineBg,
                            borderLeftColor: temaActual.quoteOnMineBorder,
                          }
                        : {
                            backgroundColor: temaActual.quoteOnOtherBg,
                            borderLeftColor: temaActual.quoteOnOtherBorder,
                          }
                    "
                    title="Ir al mensaje original"
                  >
                    <p
                      class="text-[10px] font-bold truncate"
                      :style="{
                        color:
                          msg.remitente_id === currentUid
                            ? temaActual.quoteOnMineAuthor
                            : temaActual.accent,
                      }"
                    >
                      {{ msg.reply_to.remitente_nombre || 'Mensaje' }}
                    </p>
                    <p
                      class="text-[11px] leading-snug line-clamp-2 opacity-85 break-words"
                      :class="msg.remitente_id === currentUid ? '' : 'text-slate-600'"
                    >
                      {{ msg.reply_to.texto }}
                    </p>
                  </button>

                  <p class="text-[13px] leading-relaxed whitespace-pre-wrap break-words">{{ msg.texto }}</p>

                  <div
                    class="flex items-center justify-end gap-1 mt-1 text-[10px]"
                    :style="msg.remitente_id === currentUid ? { color: temaActual.bubbleMeta } : undefined"
                    :class="msg.remitente_id === currentUid ? '' : 'text-slate-400'"
                  >
                    <span>{{ msg.hora_corta }}</span>
                    <template v-if="msg.remitente_id === currentUid && canalActual !== 'general'">
                      <CheckCheck
                        v-if="msg.leido"
                        class="w-3 h-3"
                        :style="{ color: temaActual.bubbleCheckRead }"
                      />
                      <Check
                        v-else
                        class="w-3 h-3"
                        :style="{ color: temaActual.bubbleCheckSent }"
                      />
                    </template>
                  </div>
                </div>

                <!-- Acciones (mensaje entrante: derecha) -->
                <div
                  v-if="msg.remitente_id !== currentUid"
                  class="flex items-center gap-0.5 opacity-75 sm:opacity-0 sm:group-hover:opacity-100 transition-opacity shrink-0"
                >
                  <button
                    type="button"
                    @click="iniciarRespuesta(msg)"
                    class="p-1.5 rounded-lg text-slate-400 hover:text-slate-700 hover:bg-white/90 transition-colors cursor-pointer"
                    title="Responder"
                  >
                    <Reply class="w-3.5 h-3.5" />
                  </button>
                  <button
                    type="button"
                    @click="copiarTextoMensaje(msg)"
                    class="p-1.5 rounded-lg text-slate-400 hover:text-slate-700 hover:bg-white/90 transition-colors cursor-pointer"
                    title="Copiar texto"
                  >
                    <Check v-if="copiadoMsgId === msg.id" class="w-3.5 h-3.5 text-emerald-600" />
                    <Copy v-else class="w-3.5 h-3.5" />
                  </button>
                  <button
                    v-if="puedeEliminarMensaje(msg)"
                    type="button"
                    @click="borrarMensaje(msg)"
                    :disabled="eliminandoMsgId === msg.id"
                    class="p-1.5 rounded-lg text-slate-400 hover:text-rose-600 hover:bg-rose-50 transition-colors cursor-pointer"
                    title="Eliminar mensaje"
                  >
                    <Loader2 v-if="eliminandoMsgId === msg.id" class="w-3.5 h-3.5 animate-spin" />
                    <Trash2 v-else class="w-3.5 h-3.5" />
                  </button>
                </div>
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

        <!-- Barra de vista previa "Respondiendo a..." -->
        <div
          v-if="respondiendoA"
          class="px-3 sm:px-4 pt-2.5 pb-1 bg-white border-t border-slate-200 shrink-0"
        >
          <div
            class="flex items-center justify-between gap-2.5 px-3 py-2 rounded-xl border-l-[3px]"
            :style="{
              backgroundColor: temaActual.accentSoft,
              borderLeftColor: temaActual.accent,
            }"
          >
            <div class="min-w-0 flex-1">
              <p class="text-[11px] font-bold truncate" :style="{ color: temaActual.accent }">
                Respondiendo a {{ respondiendoA.remitente_id === currentUid ? 'ti mismo' : respondiendoA.remitente_nombre }}
              </p>
              <p class="text-xs text-slate-600 truncate mt-0.5">{{ respondiendoA.texto }}</p>
            </div>
            <button
              type="button"
              @click="respondiendoA = null"
              class="p-1 rounded-lg text-slate-400 hover:text-slate-700 hover:bg-white/70 transition-colors cursor-pointer shrink-0"
              title="Cancelar respuesta (Esc)"
            >
              <X class="w-4 h-4" />
            </button>
          </div>
        </div>

        <!-- Barra de envío -->
        <form
          @submit.prevent="enviar"
          class="p-2.5 sm:p-3 bg-white flex items-end gap-2 shrink-0"
          :class="respondiendoA ? '' : 'border-t border-slate-200'"
        >
          <textarea
            ref="inputMensajeRef"
            v-model="textoNuevo"
            rows="1"
            maxlength="2000"
            @input="alEscribirTexto"
            @keydown="manejarTecla"
            :placeholder="
              respondiendoA
                ? `Responder a ${respondiendoA.remitente_id === currentUid ? 'tu mensaje' : respondiendoA.remitente_nombre}...`
                : props.modoFlotante
                  ? 'Escribe un mensaje...'
                  : canalActual === 'general'
                    ? 'Escribe un mensaje para todo el equipo...'
                    : `Escribe un mensaje para ${contactoActivo?.nombre || 'el usuario'}...`
            "
            class="flex-1 resize-none px-3 py-2 text-sm bg-slate-50 border border-slate-200 rounded-xl text-slate-800 placeholder:text-slate-400 focus:outline-none focus:ring-2 focus:ring-slate-300/60 focus:bg-white max-h-28 leading-snug"
          />
          <button
            type="submit"
            :disabled="enviando || !textoNuevo.trim()"
            class="h-9 px-3.5 rounded-xl text-white text-xs font-semibold inline-flex items-center gap-1.5 transition-all hover:opacity-90 disabled:opacity-45 disabled:pointer-events-none shrink-0 cursor-pointer shadow-xs"
            :style="{ backgroundColor: temaActual.buttonBg }"
          >
            <Loader2 v-if="enviando" class="w-3.5 h-3.5 animate-spin" />
            <Send v-else class="w-3.5 h-3.5" />
            <span class="hidden sm:inline">Enviar</span>
          </button>
        </form>
      </section>
    </div>

    <!-- Menú contextual al hacer clic derecho sobre un mensaje -->
    <Teleport to="body">
      <div
        v-if="menuContextual.abierto && menuContextual.msg"
        data-chat-context-menu
        class="fixed inset-0 z-[110]"
        @click="cerrarMenuContextual"
        @contextmenu.prevent="cerrarMenuContextual"
      />
      <div
        v-if="menuContextual.abierto && menuContextual.msg"
        data-chat-context-menu
        class="fixed z-[120] w-44 rounded-2xl bg-white/95 backdrop-blur-md border border-slate-200/90 shadow-2xl p-1.5 text-slate-700"
        :style="{ left: `${menuContextual.x}px`, top: `${menuContextual.y}px` }"
      >
        <button
          type="button"
          @click="accionMenuResponder"
          class="w-full flex items-center gap-2.5 px-3 py-2 rounded-xl text-xs font-medium text-slate-700 hover:bg-slate-100 transition-colors cursor-pointer"
        >
          <Reply class="w-4 h-4 text-slate-500" />
          <span>Responder</span>
        </button>
        <button
          type="button"
          @click="accionMenuCopiar"
          class="w-full flex items-center gap-2.5 px-3 py-2 rounded-xl text-xs font-medium text-slate-700 hover:bg-slate-100 transition-colors cursor-pointer"
        >
          <Copy class="w-4 h-4 text-slate-500" />
          <span>Copiar</span>
        </button>
        <template v-if="puedeEliminarMensaje(menuContextual.msg)">
          <div class="my-1 border-t border-slate-100" />
          <button
            type="button"
            @click="accionMenuEliminar"
            class="w-full flex items-center gap-2.5 px-3 py-2 rounded-xl text-xs font-medium text-rose-600 hover:bg-rose-50 transition-colors cursor-pointer"
          >
            <Trash2 class="w-4 h-4" />
            <span>Eliminar</span>
          </button>
        </template>
      </div>
    </Teleport>
  </div>
</template>
