<script setup lang="ts">
import { computed, ref } from 'vue'
import { Briefcase, Search } from 'lucide-vue-next'
import type { Usuario } from '../api'
import { useUsuariosStore } from '../store'

const store = useUsuariosStore()

const searchQuery = ref('')
const statusFilter = ref<'TODOS' | 'ACTIVOS' | 'INACTIVOS'>('TODOS')

const filteredUsuarios = computed(() => {
  const q = searchQuery.value.trim().toLowerCase()
  return store.usuarios
    .filter((u) => {
      if (statusFilter.value === 'ACTIVOS' && !u.activo) return false
      if (statusFilter.value === 'INACTIVOS' && u.activo) return false
      if (!q) return true
      const fullName = `${u.nombres} ${u.apellidos}`.toLowerCase()
      return (
        u.id_aryve.toLowerCase().includes(q) ||
        fullName.includes(q) ||
        u.correo_clave.toLowerCase().includes(q) ||
        u.clave.toLowerCase().includes(q) ||
        u.posicion.toLowerCase().includes(q) ||
        u.area.toLowerCase().includes(q)
      )
    })
    .sort((a, b) => Number(b.activo) - Number(a.activo))
    .slice(0, 200)
})

function selectUser(user: Usuario) {
  store.seleccionarUsuario(user)
}
</script>

<template>
  <section class="h-full flex flex-col rounded-2xl border border-slate-200 bg-white shadow-sm p-4 gap-3">
    <!-- Buscador y filtro -->
    <div class="flex flex-wrap items-center gap-3">
      <div class="relative flex-1 min-w-[220px]">
        <Search
          :size="15"
          class="text-slate-400 absolute left-3.5 top-1/2 -translate-y-1/2 pointer-events-none"
        />
        <input
          v-model="searchQuery"
          type="text"
          placeholder="Buscar por ID, nombre, correo, puesto o área..."
          class="w-full rounded-xl border border-slate-200 bg-slate-50/50 pl-9 pr-3.5 py-2 text-sm text-slate-800 placeholder-slate-400 focus:border-indigo-500 focus:bg-white focus:outline-none transition-colors"
        />
      </div>

      <select
        v-model="statusFilter"
        class="rounded-xl border border-slate-200 bg-white px-3.5 py-2 text-xs font-semibold text-slate-700 focus:border-indigo-500 focus:outline-none cursor-pointer"
      >
        <option value="TODOS">Todos los Estados</option>
        <option value="ACTIVOS">Solo Activos</option>
        <option value="INACTIVOS">Inactivos</option>
      </select>
    </div>

    <!-- Contador -->
    <div class="flex items-center justify-between text-[11px] font-bold tracking-wider text-slate-400 uppercase">
      <span>MOSTRANDO {{ filteredUsuarios.length }} DE {{ store.usuarios.length }} USUARIOS</span>
      <span v-if="store.loadingUsuarios" class="text-indigo-600 normal-case font-medium">
        Cargando...
      </span>
    </div>

    <!-- Lista con scroll -->
    <div class="max-h-[340px] xl:max-h-[310px] xl:flex-1 overflow-y-auto pr-1 space-y-1.5">
      <button
        v-for="(u, idx) in filteredUsuarios"
        :key="u.id"
        type="button"
        class="w-full text-left rounded-xl border px-3.5 py-2.5 flex items-center justify-between gap-3 transition-all cursor-pointer"
        :class="
          store.selectedUsuario?.id === u.id
            ? 'border-indigo-400 bg-indigo-50/50 ring-1 ring-indigo-200 shadow-xs'
            : 'border-slate-200/80 bg-white hover:border-slate-300 hover:bg-slate-50/60'
        "
        @click="store.seleccionarUsuario(u)"
      >
        <div class="flex items-center gap-3 min-w-0">
          <span
            class="px-2 py-1 rounded-lg text-xs font-mono font-bold shrink-0 border"
            :class="
              u.activo
                ? 'bg-emerald-50 text-emerald-700 border-emerald-200'
                : 'bg-slate-100 text-slate-500 border-slate-200'
            "
          >
            #{{ u.id_aryve || idx + 1 }}
          </span>

          <div class="min-w-0">
            <div class="flex items-center gap-1.5">
              <p class="text-xs sm:text-sm font-bold text-slate-900 truncate">
                {{ `${u.nombres} ${u.apellidos}`.trim() || u.correo_clave }}
              </p>
              <span
                class="w-1.5 h-1.5 rounded-full shrink-0"
                :class="u.activo ? 'bg-emerald-500' : 'bg-slate-400'"
              />
            </div>
            <p class="text-[11px] text-slate-500 flex items-center gap-1 truncate mt-0.5">
              <Briefcase :size="11" class="shrink-0 text-slate-400" />
              <span class="truncate">
                {{ u.posicion || 'Sin posición' }}
                <template v-if="u.area"> • {{ u.area }}</template>
              </span>
            </p>
          </div>
        </div>

        <div class="flex flex-col items-end gap-1 shrink-0">
          <span
            class="text-[10px] font-bold px-2 py-0.5 rounded-md border"
            :class="
              u.activo
                ? 'bg-emerald-50 text-emerald-700 border-emerald-200'
                : 'bg-rose-50 text-rose-600 border-rose-200'
            "
          >
            {{ u.activo ? 'Activo' : 'Inactivo' }}
          </span>
          <span v-if="u.vigencia_fin" class="text-[10px] font-mono text-slate-400">
            {{ u.vigencia_fin }}
          </span>
        </div>
      </button>

      <div
        v-if="!store.loadingUsuarios && filteredUsuarios.length === 0"
        class="h-full flex items-center justify-center text-sm text-slate-400"
      >
        No se encontraron usuarios con ese criterio.
      </div>
    </div>
  </section>
</template>
