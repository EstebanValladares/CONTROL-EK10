<script setup lang="ts">
import { ShieldCheck } from 'lucide-vue-next'
import MobileCollapse from '@/modules/usuarios/components/MobileCollapse.vue'
import PermisosProyectoCard from '../components/PermisosProyectoCard.vue'
</script>

<template>
  <div class="space-y-3 xl:space-y-4">
    <div class="grid grid-cols-1 xl:grid-cols-2 gap-3 sm:gap-4 xl:gap-5 items-stretch">
      <MobileCollapse title="Permisos de Obra" :icon="ShieldCheck">
        <PermisosProyectoCard />
      </MobileCollapse>
    </div>
  </div>
</template>
