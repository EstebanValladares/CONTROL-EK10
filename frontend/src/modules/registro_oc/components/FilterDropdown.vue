<script setup lang="ts">
import { Check, ChevronDown } from 'lucide-vue-next'
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'

export interface DropdownOption {
  value: string
  label: string
}

const props = defineProps<{
  modelValue: string
  options: DropdownOption[]
  placeholder?: string
}>()

const emit = defineEmits<{
  (e: 'update:modelValue', value: string): void
  (e: 'change', value: string): void
}>()

const abierto = ref(false)
const rootEl = ref<HTMLElement | null>(null)

const etiquetaActual = computed(() => {
  const found = props.options.find((o) => o.value === props.modelValue)
  return found ? found.label : (props.placeholder || 'Seleccionar')
})

function seleccionar(val: string) {
  emit('update:modelValue', val)
  emit('change', val)
  abierto.value = false
}

function onClickOutside(ev: MouseEvent) {
  if (rootEl.value && !rootEl.value.contains(ev.target as Node)) {
    abierto.value = false
  }
}

onMounted(() => document.addEventListener('click', onClickOutside))
onBeforeUnmount(() => document.removeEventListener('click', onClickOutside))
</script>

<template>
  <div ref="rootEl" class="relative w-full min-w-0">
    <button
      type="button"
      @click="abierto = !abierto"
      class="w-full px-3 py-2 text-xs rounded-xl border border-slate-200 bg-slate-50/70 text-slate-700 hover:bg-white focus:outline-none focus:border-cyan-500 transition flex items-center justify-between gap-2 cursor-pointer"
    >
      <span class="flex items-center gap-2 min-w-0 truncate">
        <slot name="icon" />
        <span class="truncate">{{ etiquetaActual }}</span>
      </span>
      <ChevronDown
        :size="14"
        class="shrink-0 text-slate-400 transition-transform"
        :class="abierto ? 'rotate-180' : ''"
      />
    </button>

    <div
      v-if="abierto"
      class="absolute left-0 right-0 mt-1.5 z-30 rounded-xl border border-slate-200 bg-white shadow-lg py-1 max-h-56 overflow-y-auto"
    >
      <button
        v-for="opt in options"
        :key="opt.value"
        type="button"
        @click="seleccionar(opt.value)"
        class="w-full px-3 py-2 text-left text-xs flex items-center justify-between gap-2 transition cursor-pointer"
        :class="modelValue === opt.value ? 'bg-cyan-50 text-cyan-800 font-semibold' : 'text-slate-700 hover:bg-slate-50'"
      >
        <span class="truncate">{{ opt.label }}</span>
        <Check v-if="modelValue === opt.value" :size="13" class="shrink-0 text-cyan-600" />
      </button>
    </div>
  </div>
</template>
