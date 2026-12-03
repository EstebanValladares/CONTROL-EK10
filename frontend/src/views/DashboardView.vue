<script setup lang="ts">
import { ref } from 'vue'
import { createJob, subscribeJobProgress, type JobStatus } from '@/api/jobs'

const jobState = ref<JobStatus | null>(null)
const isRunning = ref(false)
const errorMsg = ref('')

async function startSampleJob() {
  errorMsg.value = ''
  isRunning.value = true
  try {
    const { job_id } = await createJob('sync_aryve_excel', { fuente: 'enkontrol', limite: 1000 })
    subscribeJobProgress(
      job_id,
      (data) => {
        jobState.value = data
        if (data.status === 'done' || data.status === 'error') {
          isRunning.value = false
        }
      },
      () => {
        errorMsg.value = 'Se perdió la conexión SSE con el servidor'
        isRunning.value = false
      },
    )
  } catch (err) {
    errorMsg.value = err instanceof Error ? err.message : 'Error inesperado'
    isRunning.value = false
  }
}
</script>

<template>
  <section class="space-y-6">
    <div>
      <h1 class="text-2xl font-bold text-slate-900">Panel de Control</h1>
      <p class="text-slate-500 text-sm mt-1">
        Arquitectura asíncrona: FastAPI + Redis + ARQ Worker + SSE.
      </p>
    </div>

    <div class="rounded-xl border border-slate-200 bg-white shadow-sm p-5 space-y-4">
      <button
        type="button"
        :disabled="isRunning"
        class="px-4 py-2 rounded-lg bg-emerald-600 hover:bg-emerald-500 disabled:opacity-50 text-white font-medium text-sm transition-colors cursor-pointer"
        @click="startSampleJob"
      >
        {{ isRunning ? 'Procesando en segundo plano...' : 'Probar tarea en segundo plano' }}
      </button>

      <div v-if="jobState" class="space-y-2 text-sm">
        <div class="flex justify-between text-slate-700">
          <span>{{ jobState.message }}</span>
          <span>{{ jobState.progress }}%</span>
        </div>
        <div class="w-full h-2 rounded-full bg-slate-200 overflow-hidden">
          <div
            class="h-full bg-emerald-500 transition-all duration-300"
            :style="{ width: `${jobState.progress}%` }"
          />
        </div>
        <pre v-if="jobState.result" class="text-xs bg-slate-50 border border-slate-200 p-3 rounded-lg text-slate-700 overflow-x-auto">{{ jobState.result }}</pre>
      </div>

      <p v-if="errorMsg" class="text-sm text-rose-600">{{ errorMsg }}</p>
    </div>
  </section>
</template>
