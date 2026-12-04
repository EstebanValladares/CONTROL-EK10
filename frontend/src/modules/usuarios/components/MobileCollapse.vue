<script setup lang="ts">
import { ref, type Component } from 'vue'
import { ChevronDown } from 'lucide-vue-next'

/**
 * Menú desplegable SOLO para móvil/tablet (< xl).
 * - Modo normal: el encabezado y el contenido forman UNA sola tarjeta (sin tarjeta dentro de tarjeta).
 * - Modo compact: un botón-icono redondo que abre la tarjeta debajo.
 * En escritorio (xl+) todo se ve igual que antes.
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
  <div
    class="xl:h-full"
    :class="
      compact
        ? ''
        : [
            'rounded-2xl border bg-white shadow-sm transition-colors',
            open ? 'border-indigo-200' : 'border-slate-200',
            'xl:rounded-none xl:border-0 xl:bg-transparent xl:shadow-none',
          ]
    "
  >
    <!-- Encabezado: solo móvil -->
    <button
      type="button"
      class="xl:hidden cursor-pointer transition-all"
      :class="
        compact
          ? [
              'inline-flex items-center gap-2 rounded-full border px-3.5 py-2 text-xs font-bold shadow-xs',
              open
                ? 'border-indigo-600 bg-indigo-600 text-white'
                : 'border-slate-200 bg-white text-slate-700',
            ]
          : [
              'w-full flex items-center justify-between gap-3 px-3.5 py-3 text-left',
              open ? 'rounded-t-2xl bg-indigo-50/60' : 'rounded-2xl',
            ]
      "
      :aria-expanded="open"
      @click="toggle"
    >
      <span class="flex items-center gap-2.5 min-w-0">
        <span
          class="flex items-center justify-center shrink-0 rounded-xl"
          :class="
            compact
              ? ['w-5 h-5', open ? 'text-white' : 'text-indigo-600']
              : 'w-9 h-9 bg-indigo-100 text-indigo-700'
          "
        >
          <component :is="icon" :size="compact ? 16 : 18" />
        </span>
        <span
          class="font-extrabold tracking-tight truncate uppercase"
          :class="compact ? 'text-xs' : 'text-sm text-slate-900'"
        >
          {{ title }}
        </span>
        <span v-if="hint && !compact" class="text-[10px] font-semibold text-slate-400 shrink-0">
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
      class="mc-body xl:block xl:h-full"
      :class="[
        open ? 'block' : 'hidden',
        open && !compact ? 'border-t border-indigo-100' : '',
        open && compact ? 'mt-2.5' : '',
        compact ? 'mc-compact' : 'mc-merged',
      ]"
    >
      <slot />
    </div>
  </div>
</template>

<style scoped>
@media (max-width: 1279.98px) {
  /* Título duplicado de la tarjeta interna: ya lo muestra el encabezado desplegable */
  .mc-body :deep([data-mc-hide]) {
    display: none;
  }

  /* Modo normal: la tarjeta interna se funde con la tarjeta contenedora */
  .mc-merged :deep(section) {
    border: 0;
    box-shadow: none;
    background: transparent;
    border-radius: 0;
  }
}
</style>
