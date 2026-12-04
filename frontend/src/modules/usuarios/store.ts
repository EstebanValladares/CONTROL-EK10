import { computed, reactive, ref } from 'vue'
import { defineStore } from 'pinia'
import {
  createCompletoAryve,
  createPosicion,
  createPosicionAryve,
  createUsuario,
  createUsuarioAryve,
  fetchPosiciones,
  fetchSiguientePosicion,
  fetchUsuarios,
  recalcularPosiciones,
  subscribeCrearAryve,
  subscribeCrearPosicionAryve,
  syncUsuariosAryve,
  updateUsuario,
  type Posicion,
  type PosicionCreatePayload,
  type Usuario,
  type UsuarioCreatePayload,
} from './api'

export type BotState = 'idle' | 'running' | 'done' | 'error'

export const useUsuariosStore = defineStore('usuarios', () => {
  const posiciones = ref<Posicion[]>([])
  const ultimaClave = ref('POS-1000')
  const siguienteClave = ref('POS-1001')
  const usuarios = ref<Usuario[]>([])
  const loadingPosiciones = ref(false)
  const loadingUsuarios = ref(false)

  // Estados silenciosos de los bots (carpeta y usuario)
  const posBotStatus = ref<BotState>('idle')
  const posBotError = ref('')
  const botStatus = ref<BotState>('idle')
  const botError = ref('')

  // Borradores compartidos para permitir flujo independiente o encadenado (Posición -> Usuario)
  const draftPosicion = reactive({
    clave: 'POS-1001',
    nombre: '',
    categoria: '',
    padre: '',
    estatus: 'ACTIVO' as 'ACTIVO' | 'INACTIVO',
  })

  const draftUsuario = reactive({
    nombres: '',
    apellidos: '',
    correoClave: '',
    posicionQuery: '',
  })

  const selectedUsuario = ref<Usuario | null>(null)
  const padreSeleccionado = ref('')
  const padreTrigger = ref(0)

  // Índice hash O(1) de nombre de posición -> Posicion
  const posicionPorNombre = computed(() => {
    const map = new Map<string, Posicion>()
    for (const p of posiciones.value) {
      map.set(p.nombre.toUpperCase(), p)
    }
    return map
  })

  const isAnyBotRunning = computed(
    () => posBotStatus.value === 'running' || botStatus.value === 'running',
  )

  function seleccionarUsuario(user: Usuario | null) {
    selectedUsuario.value = user
  }

  function asignarPadreDesdePosicion(valor: string) {
    padreSeleccionado.value = valor
    draftPosicion.padre = valor
    padreTrigger.value += 1
  }

  async function loadPosiciones(forzar = false) {
    loadingPosiciones.value = true
    try {
      const data = await fetchPosiciones(forzar)
      posiciones.value = data.posiciones
      ultimaClave.value = data.ultima_clave
      siguienteClave.value = data.siguiente_clave
      if (!draftPosicion.nombre.trim()) {
        draftPosicion.clave = data.siguiente_clave
      }
    } finally {
      loadingPosiciones.value = false
    }
  }

  async function syncSiguientePosicion() {
    loadingPosiciones.value = true
    try {
      const data = await recalcularPosiciones()
      posiciones.value = data.posiciones
      ultimaClave.value = data.ultima_clave
      siguienteClave.value = data.siguiente_clave
      draftPosicion.clave = data.siguiente_clave
      return data.siguiente_clave
    } finally {
      loadingPosiciones.value = false
    }
  }

  async function refreshSiguienteSilencioso() {
    try {
      const data = await fetchSiguientePosicion()
      const prevSiguiente = siguienteClave.value
      ultimaClave.value = data.ultima_clave
      siguienteClave.value = data.siguiente_clave
      if (!draftPosicion.clave.trim() || draftPosicion.clave === prevSiguiente) {
        draftPosicion.clave = data.siguiente_clave
      }
    } catch {
      // Silencioso en segundo plano
    }
  }

  async function addPosicion(payload: PosicionCreatePayload) {
    const created = await createPosicion(payload)
    const idx = posiciones.value.findIndex((p) => p.clave === created.clave)
    if (idx >= 0) {
      posiciones.value[idx] = created
    } else {
      posiciones.value.push(created)
    }
    await loadPosiciones(false)
    return created
  }

  async function loadUsuarios() {
    loadingUsuarios.value = true
    try {
      usuarios.value = await fetchUsuarios()
      if (!selectedUsuario.value && usuarios.value.length > 0) {
        selectedUsuario.value = usuarios.value[0]
      }
    } finally {
      loadingUsuarios.value = false
    }
  }

  async function addUsuario(payload: UsuarioCreatePayload) {
    const created = await createUsuario(payload)
    const idx = usuarios.value.findIndex((u) => u.id === created.id)
    if (idx >= 0) {
      usuarios.value[idx] = created
    } else {
      usuarios.value.unshift(created)
    }
    return created
  }

  async function editUsuario(uid: string, payload: Partial<UsuarioCreatePayload>) {
    const updated = await updateUsuario(uid, payload)
    const idx = usuarios.value.findIndex((u) => u.id === updated.id)
    if (idx >= 0) {
      usuarios.value[idx] = updated
    }
    return updated
  }

  async function syncFromAryve() {
    const res = await syncUsuariosAryve()
    await Promise.all([loadUsuarios(), loadPosiciones(true)])
    return res
  }

  async function _runPosicionPlaywright(): Promise<string> {
    const nombreCreado = draftPosicion.nombre.trim().toUpperCase()
    posBotStatus.value = 'running'
    posBotError.value = ''

    const { job_id } = await createPosicionAryve({
      clave: draftPosicion.clave.trim().toUpperCase(),
      nombre: nombreCreado,
      categoria: draftPosicion.categoria.trim().toUpperCase() || nombreCreado,
      padre: draftPosicion.padre.trim().toUpperCase(),
      estatus: draftPosicion.estatus,
      solo_local: false,
    })

    await new Promise<void>((resolve, reject) => {
      subscribeCrearPosicionAryve(
        job_id,
        (data) => {
          if (data.status === 'done') {
            posBotStatus.value = 'done'
            resolve()
          } else if (data.status === 'error') {
            const msg = data.error || data.message || 'Error creando posición'
            posBotStatus.value = 'error'
            posBotError.value = msg
            reject(new Error(msg))
          }
        },
        () => {
          const msg = 'Se perdió la conexión SSE con Playwright (Posición).'
          posBotStatus.value = 'error'
          posBotError.value = msg
          reject(new Error(msg))
        },
      )
    })

    draftPosicion.nombre = ''
    draftPosicion.categoria = ''
    draftPosicion.padre = ''
    await loadPosiciones(true)
    draftPosicion.clave = siguienteClave.value
    return nombreCreado
  }

  async function _runUsuarioPlaywright(posicionFallback = ''): Promise<void> {
    botStatus.value = 'running'
    botError.value = ''

    const posicionFinal = draftUsuario.posicionQuery.trim() || posicionFallback
    if (!draftUsuario.posicionQuery.trim() && posicionFallback) {
      draftUsuario.posicionQuery = posicionFallback
    }

    const { job_id } = await createUsuarioAryve({
      nombres: draftUsuario.nombres.trim(),
      apellidos: draftUsuario.apellidos.trim(),
      correo_clave: draftUsuario.correoClave.trim(),
      posicion: posicionFinal,
      guardar_produccion: true,
    })

    await new Promise<void>((resolve, reject) => {
      subscribeCrearAryve(
        job_id,
        (data) => {
          if (data.status === 'done') {
            botStatus.value = 'done'
            resolve()
          } else if (data.status === 'error') {
            const msg = data.error || data.message || 'Error creando usuario'
            botStatus.value = 'error'
            botError.value = msg
            reject(new Error(msg))
          }
        },
        () => {
          const msg = 'Se perdió la conexión SSE con Playwright (Usuario).'
          botStatus.value = 'error'
          botError.value = msg
          reject(new Error(msg))
        },
      )
    })

    await loadUsuarios()
  }

  async function _runCompletoPlaywright(): Promise<void> {
    const nombreCreado = draftPosicion.nombre.trim().toUpperCase()
    const posicionFinal = draftUsuario.posicionQuery.trim() || nombreCreado
    if (!draftUsuario.posicionQuery.trim() && nombreCreado) {
      draftUsuario.posicionQuery = nombreCreado
    }

    posBotStatus.value = 'running'
    posBotError.value = ''
    botStatus.value = 'running'
    botError.value = ''

    const { job_id } = await createCompletoAryve(
      {
        clave: draftPosicion.clave.trim().toUpperCase(),
        nombre: nombreCreado,
        categoria: draftPosicion.categoria.trim().toUpperCase() || nombreCreado,
        padre: draftPosicion.padre.trim().toUpperCase(),
        estatus: draftPosicion.estatus,
        solo_local: false,
      },
      {
        nombres: draftUsuario.nombres.trim(),
        apellidos: draftUsuario.apellidos.trim(),
        correo_clave: draftUsuario.correoClave.trim(),
        posicion: posicionFinal,
        guardar_produccion: true,
      },
    )

    let posYaHecha = false
    await new Promise<void>((resolve, reject) => {
      subscribeCrearAryve(
        job_id,
        (data) => {
          const resObj = data.result as Record<string, unknown> | undefined
          if (resObj && resObj.posicion_ok && !posYaHecha) {
            posYaHecha = true
            posBotStatus.value = 'done'
            draftPosicion.nombre = ''
            draftPosicion.categoria = ''
            draftPosicion.padre = ''
          }
          if (data.status === 'done') {
            posBotStatus.value = 'done'
            botStatus.value = 'done'
            resolve()
          } else if (data.status === 'error') {
            const msg = data.error || data.message || 'Error en flujo completo'
            if (!posYaHecha) {
              posBotStatus.value = 'error'
              posBotError.value = msg
            }
            botStatus.value = 'error'
            botError.value = msg
            reject(new Error(msg))
          }
        },
        () => {
          const msg = 'Se perdió la conexión SSE con Playwright.'
          if (!posYaHecha) posBotStatus.value = 'error'
          botStatus.value = 'error'
          botError.value = msg
          reject(new Error(msg))
        },
      )
    })

    await Promise.all([loadPosiciones(true), loadUsuarios()])
    draftPosicion.clave = siguienteClave.value
  }

  /**
   * Flujo inteligente:
   * - Si solo hay datos de Posición -> crea Posición (pinta carpeta verde).
   * - Si solo hay datos de Usuario -> crea Usuario (pinta usuario verde).
   * - Si hay datos en AMBOS -> crea Posición y Usuario en 1 sola sesión Playwright.
   */
  async function ejecutarFlujoInteligente(origen: 'posicion' | 'usuario'): Promise<void> {
    const tienePosicion = Boolean(draftPosicion.clave.trim() && draftPosicion.nombre.trim())
    const tieneUsuario = Boolean(
      draftUsuario.nombres.trim() &&
        draftUsuario.apellidos.trim() &&
        draftUsuario.correoClave.trim(),
    )

    if (tienePosicion && tieneUsuario) {
      await _runCompletoPlaywright()
      return
    }

    if (origen === 'posicion') {
      if (!tienePosicion) {
        throw new Error('La Clave y el Nombre de la posición son obligatorios.')
      }
      await _runPosicionPlaywright()
      return
    }

    if (!tieneUsuario) {
      throw new Error('Completa Nombre(s), Apellidos y Correo o Clave.')
    }
    await _runUsuarioPlaywright()
  }

  return {
    posiciones,
    ultimaClave,
    siguienteClave,
    usuarios,
    loadingPosiciones,
    loadingUsuarios,
    posBotStatus,
    posBotError,
    botStatus,
    botError,
    isAnyBotRunning,
    draftPosicion,
    draftUsuario,
    selectedUsuario,
    padreSeleccionado,
    padreTrigger,
    posicionPorNombre,
    seleccionarUsuario,
    asignarPadreDesdePosicion,
    loadPosiciones,
    syncSiguientePosicion,
    refreshSiguienteSilencioso,
    addPosicion,
    loadUsuarios,
    addUsuario,
    editUsuario,
    syncFromAryve,
    ejecutarFlujoInteligente,
  }
})
