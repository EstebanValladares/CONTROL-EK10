<script setup lang="ts">
import { computed } from 'vue'
import { useRoute } from 'vue-router'

const route = useRoute()

const title = computed(() => (route.meta.title as string) ?? 'Módulo')
const folder = computed(() => (route.meta.folder as string) ?? '')
</script>

<template>
  <section class="rounded-2xl border border-slate-200 bg-white p-8 shadow-xs space-y-2">
    <h2 class="text-xl font-bold text-slate-900">{{ title }}</h2>
    <p class="text-sm text-slate-500">
      Vista lista para construir dentro de
      <code class="px-1.5 py-0.5 rounded bg-slate-100 text-slate-700 font-mono text-xs">
        src/modules/{{ folder }}/
      </code>
    </p>
  </section>
</template>
