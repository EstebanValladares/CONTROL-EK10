<script setup lang="ts">
import { ArrowRightLeft } from 'lucide-vue-next'
import MobileCollapse from '@/modules/usuarios/components/MobileCollapse.vue'
import MapeoOcEk9Card from '../components/MapeoOcEk9Card.vue'
</script>

<template>
  <div class="space-y-3 xl:space-y-4">
    <div class="grid grid-cols-1 xl:grid-cols-2 gap-3 sm:gap-4 xl:gap-5 items-stretch">
      <MobileCollapse title="MAPEO OC A EK9" :icon="ArrowRightLeft">
        <MapeoOcEk9Card />
      </MobileCollapse>
    </div>
  </div>
</template>
