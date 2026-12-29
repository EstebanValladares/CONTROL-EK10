<script setup lang="ts">
import { onMounted } from 'vue'
import { FolderPlus, GitBranch, Search, Tag, User, UserPlus } from 'lucide-vue-next'
import BuscadorUsuariosCard from '../components/BuscadorUsuariosCard.vue'
import ClasificadoresUsuarioCard from '../components/ClasificadoresUsuarioCard.vue'
import CreacionUsuariosCard from '../components/CreacionUsuariosCard.vue'
import DetalleUsuarioCard from '../components/DetalleUsuarioCard.vue'
import MobileCollapse from '../components/MobileCollapse.vue'
import PosicionUsuariosCard from '../components/PosicionUsuariosCard.vue'
import PosicionesUsuarioCard from '../components/PosicionesUsuarioCard.vue'
import { useUsuariosStore } from '../store'

const store = useUsuariosStore()

onMounted(() => {
  store.loadPosiciones()
  store.loadUsuarios()
})
</script>

<template>
  <div class="space-y-3 xl:space-y-4">
    <!-- Fila 1: Creación de Usuarios y Posición de Usuarios -->
    <!-- En móvil/tablet cada tarjeta es un menú desplegable; en escritorio se ve igual que siempre -->
    <div class="grid grid-cols-1 xl:grid-cols-2 gap-3 sm:gap-4 xl:gap-5 items-stretch">
      <MobileCollapse title="Creación de usuarios" :icon="UserPlus">
        <CreacionUsuariosCard />
      </MobileCollapse>

      <MobileCollapse
        title="Posición de usuarios"
        :icon="FolderPlus"
        :hint="store.posiciones.length ? `${store.posiciones.length}` : ''"
      >
        <PosicionUsuariosCard />
      </MobileCollapse>
    </div>

    <!-- Fila 2: Buscador, Detalle (misma altura) y Clasificadores debajo del buscador -->
    <div class="grid grid-cols-1 xl:grid-cols-2 gap-3 sm:gap-4 xl:gap-5 items-stretch">
      <div class="order-1 xl:order-none xl:col-start-1 xl:row-start-1">
        <MobileCollapse title="Buscar usuario" :icon="Search">
          <BuscadorUsuariosCard />
        </MobileCollapse>
      </div>
      <div class="order-2 xl:order-none xl:col-start-2 xl:row-start-1">
        <MobileCollapse title="Información del usuario" :icon="User">
          <DetalleUsuarioCard />
        </MobileCollapse>
      </div>
      <div class="order-3 xl:order-none xl:col-start-1 xl:row-start-2">
        <!-- Icono de etiqueta: abre/cierra la tarjeta de clasificadores -->
        <MobileCollapse title="Clasificadores" :icon="Tag" compact>
          <ClasificadoresUsuarioCard />
        </MobileCollapse>
      </div>
      <div class="order-4 xl:order-none xl:col-start-2 xl:row-start-2">
        <MobileCollapse title="Posiciones" :icon="GitBranch" compact>
          <PosicionesUsuarioCard />
        </MobileCollapse>
      </div>
    </div>
  </div>
</template>
