<script setup lang="ts">
import { ref } from 'vue'
import { useRouter } from 'vue-router'
import InteractiveGridBackground from '../components/InteractiveGridBackground.vue'
import VelasEyesLogo from '../components/VelasEyesLogo.vue'
import { useAuthStore } from '../store'

const router = useRouter()
const auth = useAuthStore()

const isRegisterMode = ref(false)
const username = ref('')
const nombre = ref('')
const password = ref('')
const rememberMe = ref(true)
const showPassword = ref(false)
const errorMsg = ref('')

function toggleMode() {
  isRegisterMode.value = !isRegisterMode.value
  errorMsg.value = ''
}

async function handleSubmit() {
  errorMsg.value = ''
  try {
    if (isRegisterMode.value) {
      await auth.register(
        username.value.trim(),
        nombre.value.trim(),
        password.value,
        rememberMe.value,
      )
    } else {
      await auth.login(username.value.trim(), password.value, rememberMe.value)
    }
    await router.push({ name: 'dashboard' })
  } catch (err) {
    errorMsg.value = err instanceof Error ? err.message : 'No se pudo completar la operación'
  }
}
</script>

<template>
  <div class="relative min-h-screen w-full flex items-center justify-center p-4">
    <InteractiveGridBackground />

    <!-- Tarjeta Glassmorphism blanca transparente (deja ver el efecto de cuadritos atrás) -->
    <form
      class="w-full max-w-sm rounded-3xl border border-slate-200/90 bg-white/55 backdrop-blur-md shadow-xl px-8 py-9 text-slate-900 space-y-5"
      @submit.prevent="handleSubmit"
    >
      <div class="flex flex-col items-center text-center space-y-2">
        <VelasEyesLogo />
        <h1 class="text-3xl font-bold tracking-tight text-slate-900 pt-1">
          {{ isRegisterMode ? 'Crear cuenta' : 'Login' }}
        </h1>
        <p class="text-sm text-slate-600">
          {{
            isRegisterMode
              ? 'Registra tu usuario en Firestore'
              : 'Bienvenido, inicia sesión en tu cuenta'
          }}
        </p>
      </div>

      <div class="space-y-3.5">
        <!-- Nombre completo (solo en modo registro) -->
        <div v-if="isRegisterMode" class="relative">
          <input
            v-model="nombre"
            type="text"
            required
            minlength="2"
            autocomplete="name"
            placeholder="Nombre completo"
            class="w-full rounded-xl border border-slate-300/80 bg-white/70 px-4 py-3 text-sm text-slate-900 placeholder-slate-400 focus:border-sky-500 focus:bg-white/95 focus:outline-none transition-colors"
          />
        </div>

        <!-- Usuario -->
        <div class="relative">
          <input
            v-model="username"
            type="text"
            required
            :minlength="isRegisterMode ? 3 : 1"
            autocomplete="username"
            placeholder="Usuario"
            class="w-full rounded-xl border border-slate-300/80 bg-white/70 px-4 py-3 pr-11 text-sm text-slate-900 placeholder-slate-400 focus:border-sky-500 focus:bg-white/95 focus:outline-none transition-colors"
          />
          <svg
            class="w-5 h-5 text-slate-400 absolute right-3.5 top-1/2 -translate-y-1/2 pointer-events-none"
            fill="none"
            viewBox="0 0 24 24"
            stroke="currentColor"
            stroke-width="1.75"
          >
            <path
              stroke-linecap="round"
              stroke-linejoin="round"
              d="M15.75 6a3.75 3.75 0 11-7.5 0 3.75 3.75 0 017.5 0zM4.501 20.118a7.5 7.5 0 0114.998 0A17.933 17.933 0 0112 21.75c-2.676 0-5.216-.584-7.499-1.632z"
            />
          </svg>
        </div>

        <!-- Contraseña -->
        <div class="relative">
          <input
            v-model="password"
            :type="showPassword ? 'text' : 'password'"
            required
            :minlength="isRegisterMode ? 6 : 1"
            :autocomplete="isRegisterMode ? 'new-password' : 'current-password'"
            :placeholder="isRegisterMode ? 'Contraseña (mín. 6 caracteres)' : 'Contraseña'"
            class="w-full rounded-xl border border-slate-300/80 bg-white/70 px-4 py-3 pr-11 text-sm text-slate-900 placeholder-slate-400 focus:border-sky-500 focus:bg-white/95 focus:outline-none transition-colors"
          />
          <button
            type="button"
            class="absolute right-3.5 top-1/2 -translate-y-1/2 text-slate-400 hover:text-slate-700 cursor-pointer"
            @click="showPassword = !showPassword"
          >
            <svg
              v-if="showPassword"
              class="w-5 h-5"
              fill="none"
              viewBox="0 0 24 24"
              stroke="currentColor"
              stroke-width="1.75"
            >
              <path
                stroke-linecap="round"
                stroke-linejoin="round"
                d="M2.036 12.322a1.012 1.012 0 010-.639C3.423 7.51 7.36 4.5 12 4.5c4.638 0 8.573 3.007 9.963 7.178.07.207.07.431 0 .639C20.577 16.49 16.64 19.5 12 19.5c-4.638 0-8.573-3.007-9.963-7.178z"
              />
              <path stroke-linecap="round" stroke-linejoin="round" d="M15 12a3 3 0 11-6 0 3 3 0 016 0z" />
            </svg>
            <svg
              v-else
              class="w-5 h-5"
              fill="none"
              viewBox="0 0 24 24"
              stroke="currentColor"
              stroke-width="1.75"
            >
              <path
                stroke-linecap="round"
                stroke-linejoin="round"
                d="M3.98 8.223A10.477 10.477 0 001.934 12C3.226 16.338 7.244 19.5 12 19.5c.993 0 1.953-.138 2.863-.395M6.228 6.228A10.45 10.45 0 0112 4.5c4.756 0 8.773 3.162 10.065 7.498a10.523 10.523 0 01-4.293 5.774M6.228 6.228L3 3m3.228 3.228l3.65 3.65m7.894 7.894L21 21m-3.228-3.228l-3.65-3.65m0 0a3 3 0 10-4.243-4.243m4.242 4.242L9.88 9.88"
              />
            </svg>
          </button>
        </div>

        <!-- Recordarme -->
        <label class="inline-flex items-center gap-2.5 text-sm text-slate-700 cursor-pointer select-none">
          <input
            v-model="rememberMe"
            type="checkbox"
            class="h-4 w-4 rounded border-slate-300 bg-white accent-sky-500 cursor-pointer"
          />
          <span>Recordarme</span>
        </label>
      </div>

      <p
        v-if="errorMsg"
        class="rounded-xl bg-rose-50 border border-rose-200 px-3 py-2 text-xs text-rose-700"
      >
        {{ errorMsg }}
      </p>

      <button
        type="submit"
        :disabled="auth.loading"
        class="w-full rounded-xl bg-gradient-to-r from-sky-500 to-cyan-600 hover:from-sky-400 hover:to-cyan-500 disabled:opacity-60 py-3 text-base font-semibold text-white shadow-md shadow-sky-900/15 transition-all cursor-pointer"
      >
        {{
          auth.loading
            ? 'Procesando...'
            : isRegisterMode
              ? 'Crear usuario'
              : 'Login'
        }}
      </button>

      <p class="text-center text-xs text-slate-600">
        {{ isRegisterMode ? '¿Ya tienes cuenta?' : '¿No tienes cuenta?' }}
        <button
          type="button"
          class="font-semibold text-sky-700 underline underline-offset-2 hover:text-sky-600 cursor-pointer ml-1"
          @click="toggleMode"
        >
          {{ isRegisterMode ? 'Inicia sesión' : 'Crear usuario' }}
        </button>
      </p>
    </form>
  </div>
</template>
