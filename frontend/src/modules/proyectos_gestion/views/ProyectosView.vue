<script setup lang="ts">
import { FolderGit2 } from 'lucide-vue-next'
</script>

<template>
  <section class="rounded-2xl border border-slate-200 bg-white shadow-sm p-8 sm:p-12 flex flex-col items-center justify-center text-center gap-3 min-h-[320px]">
    <div class="h-12 w-12 rounded-2xl bg-indigo-50 text-indigo-600 flex items-center justify-center">
      <FolderGit2 :size="24" />
    </div>
    <h1 class="text-lg font-bold text-slate-900">Proyectos</h1>
    <p class="text-xs sm:text-sm text-slate-500 max-w-md">
      Módulo depurado y listo para los nuevos apartados.
    </p>
  </section>
</template>
