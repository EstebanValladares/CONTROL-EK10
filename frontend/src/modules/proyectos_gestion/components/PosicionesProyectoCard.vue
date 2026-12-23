<script setup lang="ts">
import { computed, ref } from 'vue'
import { CheckCircle2, Loader2, RefreshCw, Search, Users } from 'lucide-vue-next'
import type { PermisoProyectoItem } from '../api'

const props = defineProps<{
  obraClave: string
  obraNombre: string
  items: PermisoProyectoItem[]
  loading: boolean
  errorMsg: string
  criterio?: { usuarioId: string; usuarioNombre: string; posicionClave: string } | null
}>()

const emit = defineEmits<{
  (e: 'recargar'): void
}>()

const search = ref('')

const itemsFiltrados = computed(() => {
  const q = search.value.trim().toLowerCase()
  if (!q) return props.items
  return props.items.filter(
    (it) =>
      it.usuario_nombre.toLowerCase().includes(q) ||
      it.nombre_posicion.toLowerCase().includes(q) ||
      it.clave_posicion.toLowerCase().includes(q),
  )
})

function esSeleccionado(it: PermisoProyectoItem): boolean {
  if (!props.criterio) return false
  const { usuarioId, usuarioNombre, posicionClave } = props.criterio
  if (posicionClave && it.clave_posicion.toUpperCase() === posicionClave.toUpperCase()) return true
  if (usuarioId && /^\d+$/.test(usuarioId) && it.usuario_id === Number(usuarioId)) return true
  if (usuarioNombre && usuarioNombre.length >= 4 && it.usuario_nombre.toUpperCase().includes(usuarioNombre.toUpperCase())) {
    return true
  }
  return false
}
</script>

<template>
  <section class="h-full flex flex-col rounded-2xl border border-slate-200 bg-white shadow-sm p-4 sm:p-5 gap-3">
    <!-- Header -->
    <div class="hidden xl:flex items-center justify-between gap-2 border-b border-slate-100 pb-3">
      <div class="flex items-center gap-2.5 min-w-0">
        <div class="h-9 w-9 rounded-xl bg-emerald-50 text-emerald-600 flex items-center justify-center shrink-0">
          <Users :size="18" />
        </div>
        <div class="min-w-0">
          <h2 class="text-sm font-bold tracking-wide text-slate-900 uppercase">Posiciones en la Obra</h2>
          <p class="text-xs text-slate-500 truncate">
            {{ obraClave ? `${obraClave} · ${obraNombre || ''} (${items.length})` : 'Elige una obra para ver su lista en vivo' }}
          </p>
        </div>
      </div>

      <button
        v-if="obraClave"
        type="button"
        title="Actualizar lista"
        class="p-1.5 rounded-lg border border-slate-200 hover:bg-slate-50 text-slate-600 cursor-pointer shrink-0"
        @click="emit('recargar')"
      >
        <RefreshCw :size="14" :class="loading ? 'animate-spin text-emerald-600' : ''" />
      </button>
    </div>

    <!-- Buscador -->
    <div v-if="obraClave" class="relative">
      <Search :size="14" class="text-slate-400 absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none" />
      <input
        v-model="search"
        type="text"
        placeholder="Buscar en la lista por usuario o posición..."
        class="w-full rounded-xl border border-slate-200 bg-slate-50/60 pl-9 pr-3 py-2 text-xs text-slate-800 placeholder-slate-400 focus:border-emerald-500 focus:bg-white focus:outline-none transition-colors"
      />
    </div>

    <p v-if="errorMsg" class="rounded-xl bg-rose-50 border border-rose-200 px-3 py-2 text-xs text-rose-700">
      {{ errorMsg }}
    </p>

    <!-- Cargando -->
    <div v-if="loading" class="flex-1 flex items-center justify-center py-10 text-slate-400 gap-2 text-xs">
      <Loader2 :size="16" class="animate-spin text-emerald-600" />
      <span>Cargando posiciones de {{ obraClave }}...</span>
    </div>

    <!-- Lista en vivo -->
    <div v-else-if="itemsFiltrados.length" class="flex-1 overflow-y-auto max-h-[340px] space-y-1.5 pr-0.5">
      <div
        v-for="it in itemsFiltrados"
        :key="it.id_pp ?? it.id_posicion"
        class="rounded-xl border px-3 py-2 text-xs flex items-center justify-between gap-2 transition-colors"
        :class="
          esSeleccionado(it)
            ? 'border-emerald-400 bg-emerald-50/60 ring-1 ring-emerald-400/30'
            : 'border-slate-200/80 bg-slate-50/40'
        "
      >
        <div class="min-w-0">
          <div class="flex items-center gap-1.5">
            <CheckCircle2 v-if="esSeleccionado(it)" :size="13" class="text-emerald-600 shrink-0" />
            <span class="font-bold text-slate-900 truncate">
              {{ it.usuario_nombre || 'Sin usuario asignado' }}
            </span>
          </div>
          <p class="text-[11px] text-slate-500 truncate">
            <span class="font-mono font-semibold text-slate-600">{{ it.clave_posicion }}</span>
            <span v-if="it.nombre_posicion"> · {{ it.nombre_posicion }}</span>
          </p>
        </div>

        <div class="flex items-center gap-1 shrink-0">
          <span
            class="px-1.5 py-0.5 rounded text-[10px] font-bold"
            :class="it.editar ? 'bg-indigo-100 text-indigo-700' : 'bg-slate-200 text-slate-500'"
          >
            Editar: {{ it.editar ? 'SI' : 'NO' }}
          </span>
          <span
            class="px-1.5 py-0.5 rounded text-[10px] font-bold"
            :class="it.vista ? 'bg-emerald-100 text-emerald-700' : 'bg-slate-200 text-slate-500'"
          >
            Vista: {{ it.vista ? 'SI' : 'NO' }}
          </span>
        </div>
      </div>
    </div>

    <div
      v-else
      class="flex-1 flex flex-col items-center justify-center text-center py-8 px-4 rounded-xl border border-dashed border-slate-200 bg-slate-50/40"
    >
      <Users :size="22" class="text-slate-300 mb-2" />
      <p class="text-xs font-medium text-slate-600">
        {{ obraClave ? 'Sin posiciones encontradas en esta obra' : 'Selecciona una Obra en el panel izquierdo' }}
      </p>
    </div>
  </section>
</template>
