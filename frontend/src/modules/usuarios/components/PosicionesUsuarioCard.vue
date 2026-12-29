<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import {
  CheckCircle2,
  ExternalLink,
  GitBranch,
  Loader2,
  Save,
  Search,
  X,
} from 'lucide-vue-next'
import {
  actualizarPadrePosicionAryve,
  fetchPosicionDetalleAryve,
  type PadrePosicionOption,
  type PosicionDetalleAryve,
} from '../api'
import { useUsuariosStore } from '../store'

const store = useUsuariosStore()

const loading = ref(false)
const saving = ref(false)
const loadError = ref('')
const saveStatus = ref<'idle' | 'ok' | 'error'>('idle')
const saveError = ref('')
const detalle = ref<PosicionDetalleAryve | null>(null)
const padreSeleccionadoId = ref<number | null>(null)
const busquedaPadre = ref('')
const showDropdown = ref(false)
let loadSeq = 0

const user = computed(() => store.selectedUsuario)
const clavePosicionUsuario = computed(() => (user.value?.posicion_clave || '').trim().toUpperCase())
const nombreUsuarioActual = computed(() => {
  if (!user.value) return ''
  return `${user.value.nombres || ''} ${user.value.apellidos || ''}`.trim() || user.value.correo_clave || ''
})

// Mapa POS-XXXX -> Nombre completo del usuario que ocupa esa posición
const ocupantePorClave = computed(() => {
  const map = new Map<string, string>()
  for (const u of store.usuarios) {
    const cve = (u.posicion_clave || '').trim().toUpperCase()
    if (!cve) continue
    const nom = `${u.nombres || ''} ${u.apellidos || ''}`.trim()
    if (nom && !map.has(cve)) {
      map.set(cve, nom)
    }
  }
  return map
})

function nombreOcupante(clave: string): string {
  return ocupantePorClave.value.get((clave || '').trim().toUpperCase()) || ''
}

const padresFiltrados = computed(() => {
  const lista = detalle.value?.padres_disponibles ?? []
  const q = busquedaPadre.value.trim().toUpperCase()
  if (!q) return lista.slice(0, 45)
  return lista
    .filter((p) => {
      const ocupante = nombreOcupante(p.clave).toUpperCase()
      return (
        p.clave.toUpperCase().includes(q) ||
        p.nombre.toUpperCase().includes(q) ||
        ocupante.includes(q) ||
        (p.categoria || '').toUpperCase().includes(q)
      )
    })
    .slice(0, 45)
})

const padreSeleccionadoObj = computed<PadrePosicionOption | null>(() => {
  if (!padreSeleccionadoId.value || !detalle.value) return null
  return detalle.value.padres_disponibles.find((p) => p.id === padreSeleccionadoId.value) ?? null
})

const padrePlaceholder = computed(() => {
  if (loading.value) return 'Consultando padre actual...'
  if (padreSeleccionadoObj.value) {
    const oc = nombreOcupante(padreSeleccionadoObj.value.clave)
    return `Padre: ${padreSeleccionadoObj.value.clave} · ${oc || padreSeleccionadoObj.value.nombre}`
  }
  if (padreSeleccionadoId.value && detalle.value?.id_padre === padreSeleccionadoId.value) {
    const oc = nombreOcupante(detalle.value.padre_clave)
    return `Padre: ${detalle.value.padre_clave} · ${oc || detalle.value.padre_nombre}`
  }
  return 'Sin padre · Buscar por nombre de persona, puesto o POS-XXXX...'
})

const hayCambios = computed(() => {
  if (!detalle.value) return false
  return (detalle.value.id_padre ?? null) !== (padreSeleccionadoId.value ?? null)
})

async function cargarDetalle() {
  const seq = ++loadSeq
  const clave = clavePosicionUsuario.value
  if (!clave) {
    detalle.value = null
    loadError.value = ''
    loading.value = false
    return
  }
  loading.value = true
  loadError.value = ''
  saveStatus.value = 'idle'
  saveError.value = ''
  try {
    const res = await fetchPosicionDetalleAryve({ clave })
    if (seq !== loadSeq) return
    detalle.value = res
    padreSeleccionadoId.value = res.id_padre ?? null
    busquedaPadre.value = ''
  } catch (err) {
    if (seq !== loadSeq) return
    detalle.value = null
    loadError.value = err instanceof Error ? err.message : 'No se pudo consultar la posición.'
  } finally {
    if (seq === loadSeq) loading.value = false
  }
}

watch(
  () => [user.value?.uid, clavePosicionUsuario.value],
  () => {
    void cargarDetalle()
  },
  { immediate: true },
)

function elegirPadre(p: PadrePosicionOption) {
  padreSeleccionadoId.value = p.id
  busquedaPadre.value = ''
  showDropdown.value = false
  saveStatus.value = 'idle'
  saveError.value = ''
}

function quitarPadre() {
  padreSeleccionadoId.value = null
  busquedaPadre.value = ''
  showDropdown.value = false
  saveStatus.value = 'idle'
  saveError.value = ''
}

function cerrarDropdownDelay() {
  window.setTimeout(() => {
    showDropdown.value = false
  }, 150)
}

async function guardarPadre() {
  if (!detalle.value || saving.value) return
  saving.value = true
  saveStatus.value = 'idle'
  saveError.value = ''
  try {
    const res = await actualizarPadrePosicionAryve({
      id_posicion: detalle.value.id_posicion,
      id_padre: padreSeleccionadoId.value,
    })
    detalle.value = {
      ...detalle.value,
      id_padre: res.id_padre,
      padre_clave: res.padre_clave,
      padre_nombre: res.padre_nombre,
    }
    saveStatus.value = 'ok'
  } catch (err) {
    saveStatus.value = 'error'
    saveError.value = err instanceof Error ? err.message : 'Error guardando padre.'
  } finally {
    saving.value = false
  }
}
</script>

<template>
  <section class="h-full rounded-2xl border border-slate-200 bg-white shadow-sm p-4 flex flex-col justify-between gap-2.5">
    <!-- Cabecera compacta igual a Clasificadores -->
    <div class="flex items-center justify-between gap-2">
      <div class="flex items-center gap-2 min-w-0">
        <div
          class="w-7 h-7 rounded-xl bg-sky-50 border border-sky-200 text-sky-600 flex items-center justify-center shrink-0"
        >
          <GitBranch :size="14" />
        </div>
        <h3 class="text-xs font-extrabold tracking-wider text-slate-800 uppercase shrink-0">
          POSICIONES
        </h3>
        <span
          v-if="nombreUsuarioActual"
          class="text-xs font-semibold text-slate-500 truncate"
          :title="nombreUsuarioActual"
        >
          · {{ nombreUsuarioActual }}
        </span>
      </div>

      <div class="flex items-center gap-1.5 shrink-0">
        <Loader2 v-if="loading" :size="12" class="animate-spin text-sky-600" />
        <span
          v-if="clavePosicionUsuario"
          class="px-2.5 py-0.5 rounded-full bg-sky-50 border border-sky-200 text-sky-700 text-[11px] font-bold font-mono"
        >
          {{ clavePosicionUsuario }}
        </span>
        <a
          v-if="detalle?.id_posicion"
          :href="`https://suite.ekloud.net:1445/Aryve/#/kontrol/posiciones/${detalle.id_posicion}`"
          target="_blank"
          rel="noopener"
          title="Abrir posición en Aryve"
          class="p-1 rounded-lg border border-slate-200 text-slate-500 hover:bg-slate-50"
        >
          <ExternalLink :size="11" />
        </a>
      </div>
    </div>

    <!-- Sin usuario seleccionado -->
    <div
      v-if="!user"
      class="rounded-xl border border-dashed border-slate-200 bg-slate-50/70 px-3 py-4 text-center text-xs text-slate-400"
    >
      Selecciona un usuario para ver o cambiar el Padre de su posición.
    </div>

    <!-- Usuario sin POS-XXXX -->
    <div
      v-else-if="!clavePosicionUsuario"
      class="rounded-xl border border-amber-200 bg-amber-50/70 px-3 py-3 text-xs text-amber-800"
    >
      Sin clave de posición (<span class="font-mono font-bold">POS-XXXX</span>) asignada.
    </div>

    <!-- Error de carga -->
    <div
      v-else-if="loadError"
      class="rounded-xl border border-rose-200 bg-rose-50 px-3 py-2.5 text-xs text-rose-700 flex items-center justify-between gap-2"
    >
      <span class="truncate">{{ loadError }}</span>
      <button
        type="button"
        class="px-2 py-1 rounded-lg bg-white border border-rose-200 text-rose-700 font-semibold text-[11px] hover:bg-rose-100 cursor-pointer shrink-0"
        @click="cargarDetalle"
      >
        Reintentar
      </button>
    </div>

    <!-- Bloque compacto igual al de Clasificadores -->
    <template v-else>
      <div class="rounded-xl border border-slate-200/80 bg-slate-50/60 p-3 space-y-2">
        <div class="flex items-center justify-between gap-2">
          <p class="text-xs font-extrabold text-slate-900 truncate">
            <span class="font-mono text-sky-700 mr-1.5">{{ clavePosicionUsuario }}</span>{{ detalle?.nombre || user?.posicion || '...' }}
          </p>
          <span v-if="detalle?.estatus" class="text-[10px] font-bold text-emerald-700 shrink-0">
            ✓ {{ detalle.estatus }}
          </span>
        </div>

        <div class="relative">
          <Search :size="12" class="absolute left-2.5 top-1/2 -translate-y-1/2 text-slate-400 pointer-events-none" />
          <input
            v-model="busquedaPadre"
            type="text"
            :disabled="loading || !detalle"
            :placeholder="padrePlaceholder"
            class="w-full pl-7 pr-7 py-1.5 rounded-lg border border-slate-200 bg-white text-xs placeholder:text-slate-600 focus:outline-none focus:ring-2 focus:ring-sky-200 disabled:opacity-60"
            @focus="showDropdown = true"
            @input="showDropdown = true"
            @blur="cerrarDropdownDelay"
          />
          <button
            v-if="padreSeleccionadoId !== null && !loading"
            type="button"
            title="Quitar padre"
            class="absolute right-2 top-1/2 -translate-y-1/2 text-slate-400 hover:text-rose-600 cursor-pointer"
            @click="quitarPadre"
          >
            <X :size="12" />
          </button>

          <div
            v-if="showDropdown && detalle"
            class="absolute left-0 right-0 bottom-full mb-1 z-30 max-h-56 overflow-y-auto rounded-xl border border-slate-200 bg-white shadow-xl divide-y divide-slate-100"
          >
            <div
              v-if="padresFiltrados.length === 0"
              class="px-3 py-2.5 text-center text-[11px] text-slate-400"
            >
              Sin posiciones padre coincidentes.
            </div>
            <button
              v-for="p in padresFiltrados"
              :key="p.id"
              type="button"
              class="w-full text-left px-3 py-2 flex items-center justify-between gap-2 hover:bg-sky-50/70 transition cursor-pointer"
              :class="padreSeleccionadoId === p.id ? 'bg-sky-50 text-sky-900' : 'text-slate-700'"
              @mousedown.prevent="elegirPadre(p)"
            >
              <div class="min-w-0">
                <p class="text-xs font-semibold truncate">
                  <span class="font-mono font-bold text-sky-700 mr-1.5">{{ p.clave }}</span>{{ p.nombre }}
                </p>
                <p v-if="nombreOcupante(p.clave)" class="text-[10px] font-semibold text-indigo-600 truncate">
                  {{ nombreOcupante(p.clave) }}
                </p>
              </div>
              <CheckCircle2 v-if="padreSeleccionadoId === p.id" :size="13" class="text-sky-600 shrink-0" />
            </button>
          </div>
        </div>
      </div>

      <!-- Footer limpio con bolita de estado -->
      <div class="flex items-center justify-between gap-2 pt-0.5">
        <div class="flex items-center gap-1.5 min-w-0">
          <span
            class="h-2.5 w-2.5 rounded-full shrink-0 transition-colors"
            :class="
              saveStatus === 'ok'
                ? 'bg-emerald-500 ring-2 ring-emerald-200'
                : saveStatus === 'error'
                  ? 'bg-rose-500 ring-2 ring-rose-200'
                  : 'bg-slate-300'
            "
          />
          <span
            class="text-[11px] truncate"
            :class="
              saveStatus === 'ok'
                ? 'text-emerald-700 font-semibold'
                : saveStatus === 'error'
                  ? 'text-rose-600 font-semibold'
                  : 'text-slate-400'
            "
          >
            {{
              saveStatus === 'ok'
                ? 'Guardado'
                : saveStatus === 'error'
                  ? saveError
                  : `${detalle?.padres_disponibles.length ?? 0} padres válidos`
            }}
          </span>
        </div>

        <button
          type="button"
          :disabled="!hayCambios || saving || loading"
          class="inline-flex items-center gap-1 px-3.5 py-1.5 rounded-xl bg-blue-600 hover:bg-blue-700 disabled:opacity-40 disabled:cursor-not-allowed text-white text-[11px] font-bold shadow-xs transition cursor-pointer shrink-0"
          @click="guardarPadre"
        >
          <Loader2 v-if="saving" :size="11" class="animate-spin" />
          <Save v-else :size="11" />
          <span>{{ saving ? 'Guardando...' : 'Guardar Padre' }}</span>
        </button>
      </div>
    </template>
  </section>
</template>
