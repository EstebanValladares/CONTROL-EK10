<script setup lang="ts">
import { onMounted } from 'vue'
import BuscadorUsuariosCard from '../components/BuscadorUsuariosCard.vue'
import CreacionUsuariosCard from '../components/CreacionUsuariosCard.vue'
import DetalleUsuarioCard from '../components/DetalleUsuarioCard.vue'
import PosicionUsuariosCard from '../components/PosicionUsuariosCard.vue'
import { useUsuariosStore } from '../store'

const store = useUsuariosStore()

onMounted(() => {
  store.loadPosiciones()
  store.loadUsuarios()
})
</script>

<template>
  <div class="space-y-4">
    <!-- Fila 1: Creación de Usuarios y Posición de Usuarios -->
    <div class="grid grid-cols-1 xl:grid-cols-2 gap-5 items-stretch">
      <CreacionUsuariosCard />
      <PosicionUsuariosCard />
    </div>

    <!-- Fila 2: Buscador y Detalle del Usuario -->
    <div class="grid grid-cols-1 xl:grid-cols-2 gap-5 items-stretch">
      <BuscadorUsuariosCard />
      <DetalleUsuarioCard />
    </div>
  </div>
</template>
