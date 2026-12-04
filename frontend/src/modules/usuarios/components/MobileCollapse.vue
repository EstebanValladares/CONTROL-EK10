<script setup lang="ts">
import { ref, type Component } from 'vue'
import { ChevronDown } from 'lucide-vue-next'

/**
 * Menú desplegable SOLO para móvil/tablet (< xl).
 * En escritorio (xl+) el encabezado se oculta y el contenido se ve siempre igual que antes.
 */
const props = withDefaults(
  defineProps<{
    title: string
    icon: Component
    hint?: string
    compact?: boolean
    defaultOpen?: boolean
  }>(),
  { hint: '', compact: false, defaultOpen: false },
)

const open = ref(props.defaultOpen)

function toggle() {
  open.value = !open.value
}

defineExpose({ open })
</script>

<template>
  <div class="xl:h-full">
    <!-- Encabezado: solo móvil -->
    <button
      type="button"
      class="xl:hidden cursor-pointer transition-all"
      :class="
        compact
          ? [
              'inline-flex items-center gap-2 rounded-full border px-3.5 py-2 text-xs font-bold shadow-xs',
              open
                ? 'border-indigo-300 bg-indigo-600 text-white'
                : 'border-slate-200 bg-white text-slate-700',
            ]
          : [
              'w-full flex items-center justify-between gap-3 rounded-2xl border px-3.5 py-3 shadow-sm text-left',
              open ? 'border-indigo-300 bg-indigo-50/60' : 'border-slate-200 bg-white',
            ]
      "
      :aria-expanded="open"
      @click="toggle"
    >
      <span class="flex items-center gap-2.5 min-w-0">
        <span
          class="flex items-center justify-center shrink-0 rounded-xl"
          :class="[
            compact ? 'w-5 h-5' : 'w-9 h-9 bg-indigo-100 text-indigo-700',
            compact && open ? 'text-white' : compact ? 'text-indigo-600' : '',
          ]"
        >
          <component :is="icon" :size="compact ? 16 : 18" />
        </span>
        <span
          class="font-extrabold tracking-tight truncate"
          :class="compact ? 'text-xs uppercase' : 'text-sm text-slate-900 uppercase'"
        >
          {{ title }}
        </span>
        <span
          v-if="hint && !compact"
          class="text-[10px] font-semibold text-slate-400 shrink-0"
        >
          {{ hint }}
        </span>
      </span>

      <ChevronDown
        :size="compact ? 14 : 18"
        class="shrink-0 transition-transform duration-200"
        :class="[open ? 'rotate-180' : '', compact ? '' : 'text-slate-400']"
      />
    </button>

    <!-- Contenido: oculto en móvil hasta abrir; siempre visible en xl+ -->
    <div
      class="xl:block xl:h-full"
      :class="open ? 'block mt-2.5' : 'hidden'"
    >
      <slot />
    </div>
  </div>
</template>
