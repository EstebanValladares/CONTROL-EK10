<script setup lang="ts">
import { computed } from 'vue'
import { ArrowDownRight, ExternalLink, Mail, Phone, Calendar, KeyRound, Building2 } from 'lucide-vue-next'
import { useUsuariosStore } from '../store'

const store = useUsuariosStore()

const user = computed(() => store.selectedUsuario)

const fullName = computed(() => {
  if (!user.value) return ''
  return `${user.value.nombres} ${user.value.apellidos}`.trim() || user.value.correo_clave
})

const avatarInitial = computed(() => {
  const ch = fullName.value.charAt(0).toUpperCase()
  return ch || 'U'
})

// Resuelve el código POS-XXXX de la posición en O(1)
const resolvedPosClave = computed(() => {
  if (!user.value) return ''
  if (user.value.posicion_clave) return user.value.posicion_clave
  const posObj = store.posicionPorNombre.get((user.value.posicion || '').toUpperCase())
  return posObj?.clave || ''
})

const aryveProfileUrl = computed(() => {
  if (!user.value?.id_aryve) return ''
  return `https://suite.ekloud.net:1445/Aryve/#/kontrol/usuarios/${user.value.id_aryve}`
})

function handleEnviarAPadre() {
  if (!user.value) return
  const valor = resolvedPosClave.value || user.value.posicion
  if (valor) {
    store.asignarPadreDesdePosicion(valor)
  }
}
</script>

<template>
  <section class="h-full flex flex-col rounded-2xl border border-slate-200 bg-white shadow-sm p-4 gap-3">
    <template v-if="user">
      <!-- Cabecera elegante del usuario -->
      <div class="flex items-start justify-between gap-3 border-b border-slate-100 pb-3">
        <div class="flex items-center gap-3.5 min-w-0">
          <div
            class="w-11 h-11 rounded-2xl bg-gradient-to-br from-indigo-50 to-sky-100 border border-indigo-200/80 text-indigo-700 font-extrabold text-base flex items-center justify-center shrink-0"
          >
            {{ avatarInitial }}
          </div>
          <div class="min-w-0">
            <h2 class="text-base font-extrabold tracking-tight text-slate-900 truncate">
              {{ fullName }}
            </h2>
            <p class="text-xs text-slate-400 font-mono mt-0.5">
              ID Aryve / Enkontrol: #{{ user.id_aryve || 'N/D' }}
            </p>
          </div>
        </div>

        <span
          class="text-[11px] font-extrabold px-3 py-1 rounded-full border shrink-0"
          :class="
            user.activo
              ? 'bg-emerald-50 text-emerald-700 border-emerald-200'
              : 'bg-rose-50 text-rose-600 border-rose-200'
          "
        >
          {{ user.activo ? 'ACTIVO' : 'INACTIVO' }}
        </span>
      </div>

      <!-- Grid de información moderno -->
      <div class="grid grid-cols-1 sm:grid-cols-2 gap-2.5 flex-1 content-start">
        <!-- Posición / Puesto (Botón interactivo -> PADRE) -->
        <div class="rounded-xl border border-slate-200/80 bg-slate-50/70 p-2.5 space-y-1">
          <div class="flex items-center justify-between">
            <span class="text-[10px] font-bold tracking-wider text-slate-400 uppercase">
              POSICIÓN / PUESTO
            </span>
            <span class="text-[10px] text-indigo-500 font-medium">Clic → Padre</span>
          </div>

          <button
            type="button"
            :disabled="!user.posicion && !resolvedPosClave"
            title="Asignar esta posición como PADRE en Posición de Usuarios"
            class="w-full text-left inline-flex items-center gap-2 rounded-lg border border-indigo-200/80 bg-white hover:bg-indigo-50 hover:border-indigo-300 disabled:opacity-50 px-2.5 py-1.5 transition-all cursor-pointer group"
            @click="handleEnviarAPadre"
          >
            <span
              v-if="resolvedPosClave"
              class="text-[11px] font-mono font-bold px-1.5 py-0.5 rounded bg-indigo-100 text-indigo-700 shrink-0"
            >
              [ {{ resolvedPosClave }} ]
            </span>
            <span class="text-xs font-bold text-slate-800 truncate flex-1">
              {{ user.posicion || 'No especificada' }}
            </span>
            <ArrowDownRight
              :size="14"
              class="text-indigo-500 opacity-70 group-hover:opacity-100 shrink-0"
            />
          </button>
        </div>

        <!-- Área Organizacional -->
        <div class="rounded-xl border border-slate-200/80 bg-slate-50/70 p-2.5 space-y-1">
          <span class="flex items-center gap-1.5 text-[10px] font-bold tracking-wider text-slate-400 uppercase">
            <Building2 :size="11" />
            ÁREA ORGANIZACIONAL
          </span>
          <p class="text-xs font-bold text-slate-800 truncate pt-1">
            {{ user.area || 'GENERAL' }}
          </p>
        </div>

        <!-- Correo electrónico -->
        <div class="rounded-xl border border-slate-200/80 bg-slate-50/70 p-2.5 space-y-1">
          <span class="flex items-center gap-1.5 text-[10px] font-bold tracking-wider text-slate-400 uppercase">
            <Mail :size="11" />
            CORREO ELECTRÓNICO
          </span>
          <p class="text-xs font-semibold text-indigo-700 truncate pt-0.5">
            {{ user.correo_clave || 'Sin correo' }}
          </p>
        </div>

        <!-- Clave de usuario -->
        <div class="rounded-xl border border-slate-200/80 bg-slate-50/70 p-2.5 space-y-1">
          <span class="flex items-center gap-1.5 text-[10px] font-bold tracking-wider text-slate-400 uppercase">
            <KeyRound :size="11" />
            CLAVE DE USUARIO
          </span>
          <p class="text-xs font-mono font-semibold text-slate-800 truncate pt-0.5">
            {{ user.clave || user.correo_clave }}
          </p>
        </div>

        <!-- Vigencia Fin -->
        <div class="rounded-xl border border-slate-200/80 bg-slate-50/70 p-2.5 space-y-1">
          <span class="flex items-center gap-1.5 text-[10px] font-bold tracking-wider text-slate-400 uppercase">
            <Calendar :size="11" />
            VIGENCIA FIN
          </span>
          <p class="text-xs font-mono font-semibold text-amber-700 truncate pt-0.5">
            {{ user.vigencia_fin || 'Sin vigencia definida' }}
          </p>
        </div>

        <!-- Teléfono -->
        <div class="rounded-xl border border-slate-200/80 bg-slate-50/70 p-2.5 space-y-1">
          <span class="flex items-center gap-1.5 text-[10px] font-bold tracking-wider text-slate-400 uppercase">
            <Phone :size="11" />
            TELÉFONO / CELULAR
          </span>
          <p class="text-xs font-mono font-semibold text-slate-800 truncate pt-0.5">
            {{ user.telefono || 'Sin teléfono' }}
          </p>
        </div>
      </div>

      <!-- Footer: Abrir en Aryve -->
      <div class="mt-auto pt-2 border-t border-slate-100">
        <a
          v-if="aryveProfileUrl"
          :href="aryveProfileUrl"
          target="_blank"
          rel="noopener noreferrer"
          class="w-full inline-flex items-center justify-center gap-2 rounded-xl border border-slate-200 bg-white hover:bg-indigo-50 hover:border-indigo-200 hover:text-indigo-700 py-2.5 text-xs font-bold text-slate-700 transition-colors"
        >
          <ExternalLink :size="14" />
          Abrir Perfil en Portal Aryve
        </a>
      </div>
    </template>

    <div
      v-else
      class="h-full min-h-[220px] flex items-center justify-center text-sm text-slate-400"
    >
      Selecciona un usuario de la lista para ver su información.
    </div>
  </section>
</template>
