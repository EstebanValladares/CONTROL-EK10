import { computed, ref } from 'vue'
import { defineStore } from 'pinia'
import {
  loginRequest,
  logoutRequest,
  registerRequest,
  restoreSessionRequest,
  saveAryveCredentialsRequest,
  type SessionData,
} from './api'

const TOKEN_KEY = 'ek10_token'

export const useAuthStore = defineStore('auth', () => {
  const token = ref<string>(localStorage.getItem(TOKEN_KEY) ?? '')
  const user = ref<SessionData | null>(null)
  const loading = ref(false)

  const isAuthenticated = computed(() => Boolean(user.value))
  const isMaster = computed(() => user.value?.rol === 'master')

  async function login(username: string, password: string, rememberMe: boolean) {
    loading.value = true
    try {
      const data = await loginRequest(username, password, rememberMe)
      user.value = data
      token.value = data.access_token
      if (rememberMe) {
        localStorage.setItem(TOKEN_KEY, data.access_token)
      } else {
        sessionStorage.setItem(TOKEN_KEY, data.access_token)
        localStorage.removeItem(TOKEN_KEY)
      }
    } finally {
      loading.value = false
    }
  }

  async function register(username: string, nombre: string, password: string, rememberMe: boolean) {
    loading.value = true
    try {
      const data = await registerRequest(username, nombre, password, rememberMe)
      user.value = data
      token.value = data.access_token
      if (rememberMe) {
        localStorage.setItem(TOKEN_KEY, data.access_token)
      } else {
        sessionStorage.setItem(TOKEN_KEY, data.access_token)
        localStorage.removeItem(TOKEN_KEY)
      }
    } finally {
      loading.value = false
    }
  }

  async function restoreSession() {
    const saved = token.value || sessionStorage.getItem(TOKEN_KEY) || ''
    if (!saved || user.value) return
    try {
      const data = await restoreSessionRequest(saved)
      user.value = data
      token.value = data.access_token || saved
    } catch {
      logout()
    }
  }

  async function logout() {
    if (token.value || user.value) {
      try {
        const apiBase = import.meta.env.VITE_API_URL ?? '/api/v1'
        const headers: Record<string, string> = {}
        if (token.value) headers['Authorization'] = `Bearer ${token.value}`
        await fetch(`${apiBase}/chat/offline`, {
          method: 'POST',
          credentials: 'include',
          headers,
        }).catch(() => {})
      } catch {
        // best-effort offline notification
      }
    }
    user.value = null
    token.value = ''
    localStorage.removeItem(TOKEN_KEY)
    sessionStorage.removeItem(TOKEN_KEY)
    await logoutRequest()
  }

  async function saveAryveCredentials(aryveUser: string, aryvePassword: string) {
    const res = await saveAryveCredentialsRequest(aryveUser, aryvePassword, token.value)
    if (user.value) {
      user.value = {
        ...user.value,
        aryve_user: res.aryve_user,
        has_aryve_credentials: res.has_aryve_credentials,
      }
    }
    return res
  }

  return { token, user, loading, isAuthenticated, isMaster, login, register, restoreSession, saveAryveCredentials, logout }
})
