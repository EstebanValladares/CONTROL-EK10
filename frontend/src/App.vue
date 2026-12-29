<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { RouterView, useRoute, useRouter } from 'vue-router'
import { AlertTriangle, Cloud, Download, KeyRound, RefreshCw, User, X } from 'lucide-vue-next'
import ConsultasFlotantesLauncher from '@/core/components/ConsultasFlotantesLauncher.vue'
import DockNav from '@/core/components/DockNav.vue'
import { useAuthStore } from '@/modules/login/store'
import { useUsuariosStore } from '@/modules/usuarios/store'

const route = useRoute()
const router = useRouter()
const auth = useAuthStore()
const usuariosStore = useUsuariosStore()

const isLoginRoute = computed(() => route.name === 'login')
const syncingAryve = ref(false)
const syncMsg = ref('')
const syncError = ref(false)
const firestoreQuotaExceeded = ref(false)

const showAryveModal = ref(false)
const apkTagRemoto = ref('')
const apkTieneActualizacion = ref(false)
const _APK_SEEN_KEY = 'ek10_apk_seen_tag'

async function verificarApkVersion() {
  try {
    const res = await fetch(`/ek10-version.json?t=${Date.now()}`, { cache: 'no-store' })
    if (!res.ok) return
    const data = (await res.json()) as { tag?: string; version?: string }
    const tag = String(data?.tag || data?.version || '').trim()
    if (!tag) return
    apkTagRemoto.value = tag
    const visto = localStorage.getItem(_APK_SEEN_KEY) || ''
    apkTieneActualizacion.value = visto !== tag
  } catch {
    // ignore
  }
}

function marcarApkDescargado() {
  if (apkTagRemoto.value) {
    localStorage.setItem(_APK_SEEN_KEY, apkTagRemoto.value)
  }
  apkTieneActualizacion.value = false
}
const aryveUserInput = ref('')
const aryvePassInput = ref('')
const savingAryveCreds = ref(false)
const aryveCredsMsg = ref<{ type: 'ok' | 'err'; text: string } | null>(null)

function openAryveModal() {
  aryveUserInput.value = auth.user?.aryve_user ?? ''
  aryvePassInput.value = ''
  aryveCredsMsg.value = null
  showAryveModal.value = true
}

async function handleSaveAryveCreds() {
  if (!aryveUserInput.value.trim() || !aryvePassInput.value) {
    aryveCredsMsg.value = { type: 'err', text: 'Ingresa tu usuario y contraseña de Aryve.' }
    return
  }
  savingAryveCreds.value = true
  aryveCredsMsg.value = null
  try {
    await auth.saveAryveCredentials(aryveUserInput.value.trim(), aryvePassInput.value)
    aryveCredsMsg.value = { type: 'ok', text: 'Credenciales de Aryve guardadas de forma segura.' }
    aryvePassInput.value = ''
    setTimeout(() => {
      showAryveModal.value = false
    }, 900)
  } catch (err) {
    aryveCredsMsg.value = {
      type: 'err',
      text: err instanceof Error ? err.message : 'Error guardando credenciales',
    }
  } finally {
    savingAryveCreds.value = false
  }
}

const API_BASE = import.meta.env.VITE_API_URL ?? '/api/v1'

async function checkHealthQuota() {
  try {
    const res = await fetch(`${API_BASE}/health`)
    if (res.ok) {
      const data = await res.json()
      firestoreQuotaExceeded.value = Boolean(data.firestore_quota_exceeded)
    }
  } catch {
    // Silencioso si el backend aún está arrancando
  }
}

onMounted(() => {
  checkHealthQuota()
  verificarApkVersion()
})

async function handleSyncAryve() {
  if (syncingAryve.value) return
  syncingAryve.value = true
  syncMsg.value = ''
  syncError.value = false
  try {
    const res = await usuariosStore.syncFromAryve()
    syncMsg.value = `${res.total_sincronizados} usuarios actualizados`
  } catch (err) {
    syncError.value = true
    syncMsg.value = err instanceof Error ? err.message : 'Error al sincronizar'
  } finally {
    syncingAryve.value = false
    setTimeout(() => {
      syncMsg.value = ''
    }, 4500)
  }
}

async function handleLogout() {
  await auth.logout()
  await router.push({ name: 'login' })
}
</script>

<template>
  <RouterView v-if="isLoginRoute" />

  <div v-else class="min-h-screen flex flex-col bg-white text-slate-900">
    <!-- Barra única moderna -->
    <header class="sticky top-0 z-20 border-b border-slate-200/80 bg-white/90 backdrop-blur-md">
      <div class="max-w-[1680px] mx-auto px-3 sm:px-6 h-14 sm:h-16 flex items-center justify-between gap-2 sm:gap-4">
        <!-- Izquierda: Marca interactiva con menú Vision Glass -->
        <ConsultasFlotantesLauncher />

        <!-- Centro: Dock de íconos pastel (desktop/tablet) -->
        <div class="hidden md:flex">
          <DockNav />
        </div>

        <!-- Derecha: Usuario + Botón Monito/Nube (Sync Aryve -> Firestore) + Salir -->
        <div class="flex items-center gap-1.5 sm:gap-2.5 shrink-0 min-w-0">
          <button
            v-if="auth.user"
            type="button"
            :title="
              auth.user.has_aryve_credentials
                ? `Cuenta de Aryve vinculada (${auth.user.aryve_user || auth.user.username})`
                : 'Configurar cuenta de Aryve para auditoría'
            "
            class="inline-flex items-center gap-1.5 rounded-full border border-slate-200 bg-slate-50/70 hover:bg-indigo-50 hover:border-indigo-200 px-2.5 sm:px-3 py-1 text-xs text-slate-600 transition-colors cursor-pointer max-w-[140px] sm:max-w-none"
            @click="openAryveModal"
          >
            <span
              class="w-1.5 h-1.5 rounded-full shrink-0"
              :class="auth.user.has_aryve_credentials ? 'bg-emerald-500' : 'bg-amber-400'"
            />
            <span class="font-medium text-slate-700 truncate">{{ auth.user.nombre }}</span>
            <KeyRound :size="12" class="text-slate-400 shrink-0" />
          </button>

          <span
            v-if="firestoreQuotaExceeded"
            title="Se alcanzó el límite diario gratuito de Firestore (429). La app sigue operando con SQLite y caché local."
            class="hidden sm:inline-flex items-center gap-1 rounded-full px-2.5 py-1 text-[11px] font-semibold bg-amber-50 text-amber-700 border border-amber-200"
          >
            <AlertTriangle :size="12" />
            Límite Firestore (caché local)
          </span>

          <span
            v-if="syncMsg"
            class="hidden sm:inline-flex items-center rounded-full px-2.5 py-1 text-[11px] font-semibold border"
            :class="
              syncError
                ? 'bg-rose-50 text-rose-700 border-rose-200'
                : 'bg-emerald-50 text-emerald-700 border-emerald-200'
            "
          >
            {{ syncMsg }}
          </span>

          <!-- Botón APK Android junto al nombre de usuario -->
          <a
            href="/ek10.apk"
            download="EK10.apk"
            :title="apkTieneActualizacion ? 'Hay una nueva versión de la app Android disponible' : 'Descargar app Android (EK10.apk)'"
            class="inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-[11px] font-bold transition-colors"
            :class="
              apkTieneActualizacion
                ? 'bg-emerald-600 hover:bg-emerald-700 border-emerald-600 text-white shadow-xs'
                : 'bg-white hover:bg-slate-50 border-slate-200 text-slate-600'
            "
            @click="marcarApkDescargado"
          >
            <span v-if="apkTieneActualizacion" class="h-1.5 w-1.5 rounded-full bg-white animate-pulse shrink-0" />
            <Download :size="12" class="shrink-0" />
            <span class="hidden sm:inline">{{ apkTieneActualizacion ? 'Actualizar APK' : 'APK' }}</span>
          </a>

          <!-- Botón Monito + Nube: Sincronizar usuarios de Aryve a Firestore -->
          <button
            type="button"
            :disabled="syncingAryve"
            title="Sincronizar usuarios de Aryve a Firestore"
            class="inline-flex items-center gap-1 rounded-full border border-sky-200 bg-sky-50 hover:bg-sky-100 disabled:opacity-60 px-3 py-1.5 text-sky-700 transition-colors cursor-pointer"
            @click="handleSyncAryve"
          >
            <User :size="14" :stroke-width="2.2" />
            <RefreshCw v-if="syncingAryve" :size="13" class="animate-spin" />
            <Cloud v-else :size="14" :stroke-width="2.2" />
          </button>

          <button
            type="button"
            title="Cerrar sesión"
            class="inline-flex items-center gap-1.5 rounded-full border border-slate-200 bg-white px-2.5 sm:px-3.5 py-1.5 text-xs font-medium text-slate-600 hover:bg-rose-50 hover:text-rose-600 hover:border-rose-200 transition-colors cursor-pointer"
            @click="handleLogout"
          >
            <svg
              class="w-3.5 h-3.5"
              fill="none"
              viewBox="0 0 24 24"
              stroke="currentColor"
              stroke-width="2"
            >
              <path
                stroke-linecap="round"
                stroke-linejoin="round"
                d="M15.75 9V5.25A2.25 2.25 0 0013.5 3h-6a2.25 2.25 0 00-2.25 2.25v13.5A2.25 2.25 0 007.5 21h6a2.25 2.25 0 002.25-2.25V15m3 0l3-3m0 0l-3-3m3 3H9"
              />
            </svg>
            <span class="hidden sm:inline">Salir</span>
          </button>
        </div>
      </div>
    </header>

    <main class="flex-1 max-w-[1680px] w-full mx-auto px-3 py-3 sm:px-6 sm:py-6 pb-24 md:pb-6">
      <RouterView />
    </main>

    <!-- Dock inferior flotante en móvil -->
    <div class="md:hidden fixed bottom-3 left-1/2 -translate-x-1/2 z-30 max-w-[calc(100vw-1.5rem)]">
      <DockNav />
    </div>

    <!-- Modal: Cuenta personal de Aryve -->
    <div
      v-if="showAryveModal"
      class="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/35 backdrop-blur-xs p-4"
      @click.self="showAryveModal = false"
    >
      <div class="w-full max-w-md rounded-2xl border border-slate-200 bg-white shadow-xl p-5 space-y-4">
        <div class="flex items-start justify-between gap-3">
          <div>
            <h3 class="text-sm font-extrabold text-slate-900">Mi Cuenta de Aryve</h3>
            <p class="text-xs text-slate-500 mt-0.5">
              {{
                auth.user?.has_aryve_credentials
                  ? 'Tu sesión ya está vinculada automáticamente con Aryve. Puedes actualizarla aquí si cambias tu contraseña.'
                  : 'Los movimientos en Aryve se registrarán a tu nombre para auditoría.'
              }}
            </p>
          </div>
          <button
            type="button"
            class="p-1 rounded-lg text-slate-400 hover:text-slate-600 hover:bg-slate-100 cursor-pointer"
            @click="showAryveModal = false"
          >
            <X :size="16" />
          </button>
        </div>

        <form class="space-y-3" @submit.prevent="handleSaveAryveCreds">
          <div>
            <label class="block text-[11px] font-bold uppercase tracking-wider text-slate-500 mb-1">
              Usuario Aryve
            </label>
            <input
              v-model="aryveUserInput"
              type="text"
              autocomplete="username"
              placeholder="Tu usuario o clave de Aryve"
              class="w-full rounded-xl border border-slate-200 bg-slate-50/50 px-3 py-2 text-sm text-slate-800 focus:border-indigo-500 focus:bg-white focus:outline-none"
            />
          </div>

          <div>
            <label class="block text-[11px] font-bold uppercase tracking-wider text-slate-500 mb-1">
              Contraseña Aryve
            </label>
            <input
              v-model="aryvePassInput"
              type="password"
              autocomplete="current-password"
              placeholder="••••••••"
              class="w-full rounded-xl border border-slate-200 bg-slate-50/50 px-3 py-2 text-sm text-slate-800 focus:border-indigo-500 focus:bg-white focus:outline-none"
            />
          </div>

          <p
            v-if="aryveCredsMsg"
            class="text-xs font-medium rounded-lg px-3 py-2 border"
            :class="
              aryveCredsMsg.type === 'ok'
                ? 'bg-emerald-50 text-emerald-700 border-emerald-200'
                : 'bg-rose-50 text-rose-700 border-rose-200'
            "
          >
            {{ aryveCredsMsg.text }}
          </p>

          <div class="flex justify-end gap-2 pt-1">
            <button
              type="button"
              class="rounded-xl border border-slate-200 px-3.5 py-1.5 text-xs font-semibold text-slate-600 hover:bg-slate-50 cursor-pointer"
              @click="showAryveModal = false"
            >
              Cancelar
            </button>
            <button
              type="submit"
              :disabled="savingAryveCreds"
              class="rounded-xl bg-indigo-600 hover:bg-indigo-500 disabled:opacity-60 px-4 py-1.5 text-xs font-bold text-white cursor-pointer"
            >
              {{ savingAryveCreds ? 'Guardando...' : 'Guardar Cuenta' }}
            </button>
          </div>
        </form>
      </div>
    </div>
  </div>
</template>
