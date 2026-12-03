const API_BASE = import.meta.env.VITE_API_URL ?? '/api/v1'

export interface SessionData {
  uid: string
  username: string
  nombre: string
  rol: string
  access_token: string
  aryve_user?: string
  has_aryve_credentials?: boolean
}

export async function loginRequest(
  username: string,
  password: string,
  rememberMe: boolean,
): Promise<SessionData> {
  const res = await fetch(`${API_BASE}/login`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    credentials: 'include',
    body: JSON.stringify({
      username,
      password,
      remember_me: rememberMe,
    }),
  })
  if (!res.ok) {
    const err = await res.json().catch(() => ({}))
    throw new Error(err.detail || `Error de autenticación (${res.status})`)
  }
  return (await res.json()) as SessionData
}

export async function registerRequest(
  username: string,
  nombre: string,
  password: string,
  rememberMe: boolean,
): Promise<SessionData> {
  const res = await fetch(`${API_BASE}/login/register`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    credentials: 'include',
    body: JSON.stringify({
      username,
      nombre,
      password,
      remember_me: rememberMe,
    }),
  })
  if (!res.ok) {
    const err = await res.json().catch(() => ({}))
    throw new Error(err.detail || `Error al crear usuario (${res.status})`)
  }
  return (await res.json()) as SessionData
}

export async function restoreSessionRequest(token: string): Promise<SessionData> {
  const res = await fetch(`${API_BASE}/login/session`, {
    headers: token ? { Authorization: `Bearer ${token}` } : {},
    credentials: 'include',
  })
  if (!res.ok) {
    throw new Error('Sesión expirada')
  }
  return (await res.json()) as SessionData
}

export async function saveAryveCredentialsRequest(
  aryveUser: string,
  aryvePassword: string,
  token: string,
): Promise<{ ok: boolean; aryve_user: string; has_aryve_credentials: boolean }> {
  const res = await fetch(`${API_BASE}/login/aryve-credentials`, {
    method: 'PUT',
    headers: {
      'Content-Type': 'application/json',
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
    },
    credentials: 'include',
    body: JSON.stringify({
      aryve_user: aryveUser,
      aryve_password: aryvePassword,
    }),
  })
  if (!res.ok) {
    const err = await res.json().catch(() => ({}))
    throw new Error(err.detail || `Error guardando credenciales (${res.status})`)
  }
  return (await res.json()) as { ok: boolean; aryve_user: string; has_aryve_credentials: boolean }
}

export async function logoutRequest(): Promise<void> {
  await fetch(`${API_BASE}/login/logout`, {
    method: 'POST',
    credentials: 'include',
  }).catch(() => undefined)
}
