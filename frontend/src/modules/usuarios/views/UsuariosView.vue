<script setup lang="ts">
import { onMounted, ref } from 'vue'
import BuscadorUsuariosCard from '../components/BuscadorUsuariosCard.vue'
import ClasificadoresUsuarioCard from '../components/ClasificadoresUsuarioCard.vue'
import CreacionUsuariosCard from '../components/CreacionUsuariosCard.vue'
import DetalleUsuarioCard from '../components/DetalleUsuarioCard.vue'
import PosicionUsuariosCard from '../components/PosicionUsuariosCard.vue'
import { useUsuariosStore } from '../store'

const store = useUsuariosStore()
const mobileTab = ref<'todo' | 'crear' | 'posicion' | 'buscar'>('todo')

const mobileTabs: Array<{ id: 'todo' | 'crear' | 'posicion' | 'buscar'; label: string }> = [
  { id: 'todo', label: 'Todo' },
  { id: 'buscar', label: 'Buscar' },
  { id: 'crear', label: 'Crear' },
  { id: 'posicion', label: 'Posición' },
]

onMounted(() => {
  store.loadPosiciones()
  store.loadUsuarios()
})
</script>

<template>
  <div class="space-y-4">
    <!-- Selector rápido en móvil/tablet -->
    <div class="xl:hidden flex items-center gap-1.5 p-1 rounded-2xl bg-slate-100/90 border border-slate-200/80">
      <button
        v-for="tab in mobileTabs"
        :key="tab.id"
        type="button"
        class="flex-1 rounded-xl py-2 px-2.5 text-xs font-bold transition-all cursor-pointer"
        :class="
          mobileTab === tab.id
            ? 'bg-white text-indigo-700 shadow-xs border border-slate-200/70'
            : 'text-slate-500 hover:text-slate-800'
        "
        @click="mobileTab = tab.id"
      >
        {{ tab.label }}
      </button>
    </div>

    <!-- Fila 1: Creación de Usuarios y Posición de Usuarios -->
    <div
      v-show="mobileTab === 'todo' || mobileTab === 'crear' || mobileTab === 'posicion'"
      class="grid grid-cols-1 xl:grid-cols-2 gap-4 sm:gap-5 items-stretch"
    >
      <div v-show="mobileTab === 'todo' || mobileTab === 'crear'">
        <CreacionUsuariosCard />
      </div>
      <div v-show="mobileTab === 'todo' || mobileTab === 'posicion'">
        <PosicionUsuariosCard />
      </div>
    </div>

    <!-- Fila 2: Buscador, Detalle y Clasificadores (en móvil Clasificadores queda abajo) -->
    <div
      v-show="mobileTab === 'todo' || mobileTab === 'buscar'"
      class="grid grid-cols-1 xl:grid-cols-2 gap-4 sm:gap-5 items-start"
    >
      <div class="order-1 xl:order-none xl:col-start-1 xl:row-start-1">
        <BuscadorUsuariosCard />
      </div>
      <div class="order-2 xl:order-none xl:col-start-2 xl:row-start-1 xl:row-span-2">
        <DetalleUsuarioCard />
      </div>
      <div class="order-3 xl:order-none xl:col-start-1 xl:row-start-2">
        <ClasificadoresUsuarioCard />
      </div>
    </div>
  </div>
</template>
