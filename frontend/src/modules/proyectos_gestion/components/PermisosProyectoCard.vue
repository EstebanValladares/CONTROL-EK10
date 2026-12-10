<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { Briefcase, Building2, Loader2, ShieldCheck, User, UserCheck } from 'lucide-vue-next'
import { buscarCentrosCosto, type CatalogItem } from '@/modules/orden_compra/api'
import { fetchPosiciones, fetchUsuarios, type Posicion, type Usuario } from '@/modules/usuarios/api'
import { asignarPermisoProyecto, type PermisoProyectoItem } from '../api'

const props = defineProps<{
  permisosObra: PermisoProyectoItem[]
  cargandoLista: boolean
}>()

const emit = defineEmits<{
  (e: 'obra-cambiada', payload: { obraClave: string; obraNombre: string; idProyecto: number | null }): void
  (e: 'permiso-guardado'): void
  (e: 'criterio-cambiado', payload: { usuarioId: string; usuarioNombre: string; posicionClave: string }): void
}>()

// Catálogos base
const usuarios = ref<Usuario[]>([])
const posiciones = ref<Posicion[]>([])
const cargandoCatalogos = ref(false)

// Usuario
const usuarioQuery = ref('')
const selectedUsuario = ref<Usuario | null>(null)
const showUserDropdown = ref(false)

// Posición
const posicionQuery = ref('')
const selectedPosicion = ref<Posicion | null>(null)
const showPosDropdown = ref(false)

// Obra / Centro de Costo
const obraQuery = ref('')
const selectedObra = ref<CatalogItem | null>(null)
const obraOpciones = ref<CatalogItem[]>([])
const showObraDropdown = ref(false)
const loadingObra = ref(false)
let obraTimer: ReturnType<typeof setTimeout> | null = null

// Acción
const enviando = ref(false)
const feedback = ref<{ type: 'ok' | 'err'; text: string } | null>(null)

const usuariosFiltrados = computed(() => {
  const q = usuarioQuery.value.trim().toLowerCase()
  const base = usuarios.value.filter((u) => u.activo)
  if (!q) return base.slice(0, 25)
  return base
    .filter(
      (u) =>
        `${u.nombres} ${u.apellidos}`.toLowerCase().includes(q) ||
        u.correo_clave.toLowerCase().includes(q) ||
        u.posicion.toLowerCase().includes(q) ||
        u.id_aryve.toLowerCase().includes(q),
    )
    .slice(0, 25)
})

const posicionesFiltradas = computed(() => {
  const q = posicionQuery.value.trim().toLowerCase()
  if (!q) return posiciones.value.slice(0, 25)
  return posiciones.value
    .filter((p) => p.nombre.toLowerCase().includes(q) || p.clave.toLowerCase().includes(q))
    .slice(0, 25)
})

// Verifica si el usuario o posición ya está en la lista en vivo de la obra
const coincidenciaEnObra = computed<PermisoProyectoItem | null>(() => {
  if (!props.permisosObra.length) return null
  const posClave = (selectedPosicion.value?.clave || '').trim().toUpperCase()
  const uId = (selectedUsuario.value?.id_aryve || '').trim()
  const uNom = (
    selectedUsuario.value
      ? `${selectedUsuario.value.nombres} ${selectedUsuario.value.apellidos}`.trim()
      : usuarioQuery.value.trim()
  ).toUpperCase()

  if (!posClave && !uId && !uNom) return null

  return (
    props.permisosObra.find((item) => {
      if (posClave && item.clave_posicion.toUpperCase() === posClave) return true
      if (uId && /^\d+$/.test(uId) && item.usuario_id === Number(uId)) return true
      if (uNom && uNom.length >= 4 && item.usuario_nombre.toUpperCase().includes(uNom)) return true
      return false
    }) || null
  )
})

// Estado visual del ícono de usuario (naranja = en proceso, verde = encontrado o agregado)
const userStatus = computed<'idle' | 'processing' | 'found' | 'saved' | 'not_found' | 'error'>(() => {
  if (enviando.value || props.cargandoLista) return 'processing'
  if (feedback.value?.type === 'err') return 'error'
  if (feedback.value?.type === 'ok') return 'saved'
  if (coincidenciaEnObra.value) return 'found'
  if (selectedObra.value && (selectedUsuario.value || selectedPosicion.value)) return 'not_found'
  return 'idle'
})

const statusTexto = computed(() => {
  switch (userStatus.value) {
    case 'processing':
      return enviando.value ? 'Agregando y guardando en Aryve...' : 'Consultando lista de la obra...'
    case 'saved':
      return feedback.value?.text || 'Agregado y guardado en EK10'
    case 'found':
      return `Encontrado en la obra (${coincidenciaEnObra.value?.clave_posicion || 'con acceso'})`
    case 'not_found':
      return 'No está en la obra — listo para agregar'
    case 'error':
      return feedback.value?.text || 'Error al aplicar permiso'
    default:
      return 'Selecciona usuario, posición y obra'
  }
})

const canAplicar = computed(() =>
  Boolean(
    (selectedUsuario.value || usuarioQuery.value.trim()) &&
      (selectedObra.value || obraQuery.value.trim()),
  ),
)

function emitCriterio() {
  emit('criterio-cambiado', {
    usuarioId: selectedUsuario.value?.id_aryve || '',
    usuarioNombre: selectedUsuario.value
      ? `${selectedUsuario.value.nombres} ${selectedUsuario.value.apellidos}`.trim()
      : usuarioQuery.value.trim(),
    posicionClave: selectedPosicion.value?.clave || '',
  })
}

watch([selectedUsuario, selectedPosicion, usuarioQuery], () => {
  feedback.value = null
  emitCriterio()
})

function seleccionarUsuario(u: Usuario) {
  selectedUsuario.value = u
  usuarioQuery.value = `${u.nombres} ${u.apellidos}`.trim() || u.correo_clave
  showUserDropdown.value = false

  if (u.posicion) {
    const posMatch = posiciones.value.find(
      (p) => p.nombre.toUpperCase() === u.posicion.trim().toUpperCase(),
    )
    selectedPosicion.value = posMatch || null
    posicionQuery.value = posMatch ? posMatch.nombre : u.posicion
  }
}

function seleccionarPosicion(p: Posicion) {
  selectedPosicion.value = p
  posicionQuery.value = p.nombre
  showPosDropdown.value = false
}

function onObraInput() {
  selectedObra.value = null
  feedback.value = null
  if (obraTimer) clearTimeout(obraTimer)
  const q = obraQuery.value.trim()
  if (!q) {
    obraOpciones.value = []
    showObraDropdown.value = false
    return
  }
  obraTimer = setTimeout(async () => {
    loadingObra.value = true
    try {
      const res = await buscarCentrosCosto(q)
      obraOpciones.value = (res.items || []).slice(0, 20)
      showObraDropdown.value = obraOpciones.value.length > 0
    } catch {
      obraOpciones.value = []
    } finally {
      loadingObra.value = false
    }
  }, 260)
}

function seleccionarObra(cc: CatalogItem) {
  selectedObra.value = cc
  obraQuery.value = `${cc.Clave || ''} · ${cc.Nombre || ''}`.replace(/^ · /, '')
  showObraDropdown.value = false
  feedback.value = null
  emit('obra-cambiada', {
    obraClave: cc.Clave || '',
    obraNombre: cc.Nombre || '',
    idProyecto: cc.IdProyecto ?? null,
  })
}

function delayHide(fn: () => void) {
  setTimeout(fn, 160)
}

async function handleAplicar() {
  feedback.value = null
  const uId = selectedUsuario.value?.id_aryve || selectedUsuario.value?.correo_clave || usuarioQuery.value.trim()
  const uNom = selectedUsuario.value
    ? `${selectedUsuario.value.nombres} ${selectedUsuario.value.apellidos}`.trim()
    : usuarioQuery.value.trim()
  const oClave = selectedObra.value?.Clave || obraQuery.value.trim()
  if (!uId || !oClave) {
    feedback.value = { type: 'err', text: 'Selecciona un Usuario y una Obra.' }
    return
  }

  enviando.value = true
  try {
    const res = await asignarPermisoProyecto({
      usuario_id: uId,
      usuario_nombre: uNom,
      posicion_clave: selectedPosicion.value?.clave || '',
      posicion_nombre: selectedPosicion.value?.nombre || posicionQuery.value.trim(),
      obra_id: selectedObra.value?.ID ?? null,
      id_proyecto: selectedObra.value?.IdProyecto ?? null,
      obra_clave: oClave,
      obra_nombre: selectedObra.value?.Nombre || '',
    })
    feedback.value = { type: 'ok', text: res.mensaje }
    emit('permiso-guardado')
  } catch (err) {
    feedback.value = {
      type: 'err',
      text: err instanceof Error ? err.message : 'No se pudo aplicar el permiso.',
    }
  } finally {
    enviando.value = false
  }
}

onMounted(async () => {
  cargandoCatalogos.value = true
  try {
    const [uList, pList] = await Promise.all([
      fetchUsuarios().catch(() => []),
      fetchPosiciones().catch(() => []),
    ])
    usuarios.value = uList
    posiciones.value = pList
  } finally {
    cargandoCatalogos.value = false
  }
})
</script>

<template>
  <section class="h-full flex flex-col rounded-2xl border border-slate-200 bg-white shadow-sm p-4 sm:p-5 gap-3.5">
    <!-- Encabezado (desktop) -->
    <div class="hidden xl:flex items-center justify-between gap-2 border-b border-slate-100 pb-3">
      <div class="flex items-center gap-2.5">
        <div class="h-9 w-9 rounded-xl bg-indigo-50 text-indigo-600 flex items-center justify-center shrink-0">
          <ShieldCheck :size="18" />
        </div>
        <div>
          <h2 class="text-sm font-bold tracking-wide text-slate-900 uppercase">Permisos de Obra</h2>
          <p class="text-xs text-slate-500">Busca si existe en la obra; si no, lo agrega y guarda en Aryve</p>
        </div>
      </div>
      <Loader2 v-if="cargandoCatalogos" :size="15" class="animate-spin text-slate-400" />
    </div>

    <!-- Formulario -->
    <form class="flex-1 flex flex-col gap-3" @submit.prevent="handleAplicar">
      <!-- 1. Usuario -->
      <div class="relative">
        <label class="flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wider text-slate-500 mb-1">
          <UserCheck :size="12" class="text-indigo-600" />
          <span>Usuario</span>
        </label>
        <input
          v-model="usuarioQuery"
          type="text"
          placeholder="Buscar usuario por nombre, correo o ID..."
          class="w-full rounded-xl border border-slate-200 bg-slate-50/60 px-3 py-2 text-sm text-slate-800 placeholder-slate-400 focus:border-indigo-500 focus:bg-white focus:outline-none transition-colors"
          @input="selectedUsuario = null; showUserDropdown = true"
          @focus="showUserDropdown = true"
          @blur="delayHide(() => { showUserDropdown = false })"
        />
        <ul
          v-if="showUserDropdown && usuariosFiltrados.length"
          class="absolute z-20 mt-1 w-full max-h-52 overflow-y-auto rounded-xl border border-slate-200 bg-white shadow-lg py-1 text-xs"
        >
          <li
            v-for="u in usuariosFiltrados"
            :key="u.id_aryve || u.correo_clave"
            class="px-3 py-2 hover:bg-indigo-50 cursor-pointer flex items-center justify-between gap-2"
            @mousedown.prevent="seleccionarUsuario(u)"
          >
            <div class="min-w-0">
              <span class="font-semibold text-slate-900 block truncate">
                {{ `${u.nombres} ${u.apellidos}`.trim() || u.correo_clave }}
              </span>
              <span class="text-[11px] text-slate-400 block truncate">{{ u.correo_clave }}</span>
            </div>
            <span v-if="u.posicion" class="text-[10px] px-2 py-0.5 rounded-md bg-slate-100 text-slate-600 shrink-0 max-w-[140px] truncate">
              {{ u.posicion }}
            </span>
          </li>
        </ul>
      </div>

      <!-- 2. Posición -->
      <div class="relative">
        <label class="flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wider text-slate-500 mb-1">
          <Briefcase :size="12" class="text-indigo-600" />
          <span>Posición</span>
        </label>
        <input
          v-model="posicionQuery"
          type="text"
          placeholder="Se llena al elegir usuario o busca posición..."
          class="w-full rounded-xl border border-slate-200 bg-slate-50/60 px-3 py-2 text-sm text-slate-800 placeholder-slate-400 focus:border-indigo-500 focus:bg-white focus:outline-none transition-colors"
          @input="selectedPosicion = null; showPosDropdown = true"
          @focus="showPosDropdown = true"
          @blur="delayHide(() => { showPosDropdown = false })"
        />
        <ul
          v-if="showPosDropdown && posicionesFiltradas.length"
          class="absolute z-20 mt-1 w-full max-h-48 overflow-y-auto rounded-xl border border-slate-200 bg-white shadow-lg py-1 text-xs"
        >
          <li
            v-for="p in posicionesFiltradas"
            :key="p.clave || p.nombre"
            class="px-3 py-2 hover:bg-indigo-50 cursor-pointer flex items-center justify-between gap-2"
            @mousedown.prevent="seleccionarPosicion(p)"
          >
            <span class="font-semibold text-slate-800 truncate">{{ p.nombre }}</span>
            <span class="font-mono text-[10px] text-slate-400 shrink-0">{{ p.clave }}</span>
          </li>
        </ul>
      </div>

      <!-- 3. Obra / Proyecto -->
      <div class="relative">
        <label class="flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wider text-slate-500 mb-1">
          <Building2 :size="12" class="text-indigo-600" />
          <span>Obra / Proyecto</span>
        </label>
        <div class="relative">
          <input
            v-model="obraQuery"
            type="text"
            placeholder="Ej. EDA, EY0 o nombre de obra..."
            class="w-full rounded-xl border border-slate-200 bg-slate-50/60 px-3 py-2 text-sm text-slate-800 placeholder-slate-400 focus:border-indigo-500 focus:bg-white focus:outline-none transition-colors"
            @input="onObraInput"
            @focus="showObraDropdown = obraOpciones.length > 0"
            @blur="delayHide(() => { showObraDropdown = false })"
          />
          <Loader2
            v-if="loadingObra"
            :size="14"
            class="animate-spin text-slate-400 absolute right-3 top-1/2 -translate-y-1/2"
          />
        </div>
        <ul
          v-if="showObraDropdown && obraOpciones.length"
          class="absolute z-20 mt-1 w-full max-h-52 overflow-y-auto rounded-xl border border-slate-200 bg-white shadow-lg py-1 text-xs"
        >
          <li
            v-for="cc in obraOpciones"
            :key="cc.ID"
            class="px-3 py-2 hover:bg-indigo-50 cursor-pointer flex items-center justify-between gap-2"
            @mousedown.prevent="seleccionarObra(cc)"
          >
            <span class="font-semibold text-indigo-700 shrink-0">{{ cc.Clave }}</span>
            <span class="text-slate-600 truncate">{{ cc.Nombre }}</span>
          </li>
        </ul>
      </div>

      <!-- Barra inferior: ícono de usuario (naranja/verde) + botón Dar acceso -->
      <div class="mt-auto pt-3 border-t border-slate-100 space-y-2">
        <div class="flex items-center justify-between gap-2 rounded-xl bg-slate-50 border border-slate-200 px-3 py-2">
          <div class="flex items-center gap-2.5 min-w-0">
            <!-- Ícono de usuario con estado (naranja = en proceso, verde = encontrado o creado) -->
            <div
              class="h-8 w-8 rounded-full border flex items-center justify-center shrink-0 transition-all"
              :class="
                userStatus === 'processing'
                  ? 'bg-amber-100 text-amber-600 border-amber-300 animate-pulse'
                  : userStatus === 'found' || userStatus === 'saved'
                    ? 'bg-emerald-100 text-emerald-700 border-emerald-300'
                    : userStatus === 'error'
                      ? 'bg-rose-100 text-rose-600 border-rose-300'
                      : 'bg-slate-200/70 text-slate-500 border-slate-300'
              "
              :title="statusTexto"
            >
              <Loader2 v-if="userStatus === 'processing'" :size="15" class="animate-spin" />
              <User v-else :size="15" />
            </div>

            <div class="text-xs min-w-0">
              <div class="truncate font-semibold text-slate-800">
                {{ selectedUsuario ? `${selectedUsuario.nombres} ${selectedUsuario.apellidos}`.trim() : (usuarioQuery || 'Sin usuario') }}
                <span class="mx-1 text-slate-400 font-normal">→</span>
                <span class="font-mono text-indigo-700">{{ selectedObra?.Clave || obraQuery || 'Sin obra' }}</span>
              </div>
              <p
                class="text-[11px] truncate"
                :class="
                  userStatus === 'processing'
                    ? 'text-amber-700 font-semibold'
                    : userStatus === 'found' || userStatus === 'saved'
                      ? 'text-emerald-700 font-semibold'
                      : userStatus === 'error'
                        ? 'text-rose-700 font-medium'
                        : 'text-slate-500'
                "
              >
                {{ statusTexto }}
              </p>
            </div>
          </div>

          <button
            type="submit"
            :disabled="!canAplicar || enviando"
            class="inline-flex items-center justify-center gap-1.5 rounded-lg bg-indigo-600 hover:bg-indigo-500 disabled:bg-slate-200 disabled:text-slate-400 px-3.5 py-1.5 text-xs font-semibold text-white transition-colors cursor-pointer shrink-0"
          >
            <Loader2 v-if="enviando" :size="13" class="animate-spin" />
            <ShieldCheck v-else :size="13" />
            <span>{{ coincidenciaEnObra ? 'Ya tiene acceso' : 'Dar acceso' }}</span>
          </button>
        </div>
      </div>
    </form>
  </section>
</template>
