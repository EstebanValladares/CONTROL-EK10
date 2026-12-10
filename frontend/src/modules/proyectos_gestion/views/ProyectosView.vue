<script setup lang="ts">
import { ref } from 'vue'
import { ShieldCheck, Users } from 'lucide-vue-next'
import MobileCollapse from '@/modules/usuarios/components/MobileCollapse.vue'
import { listarPermisosProyecto, type PermisoProyectoItem } from '../api'
import PermisosProyectoCard from '../components/PermisosProyectoCard.vue'
import PosicionesProyectoCard from '../components/PosicionesProyectoCard.vue'

const obraClave = ref('')
const obraNombre = ref('')
const idProyecto = ref<number | null>(null)
const items = ref<PermisoProyectoItem[]>([])
const loadingLista = ref(false)
const errorLista = ref('')
const criterio = ref<{ usuarioId: string; usuarioNombre: string; posicionClave: string } | null>(null)

async function cargarListaObra() {
  if (!obraClave.value && !idProyecto.value) return
  loadingLista.value = true
  errorLista.value = ''
  try {
    const res = await listarPermisosProyecto(obraClave.value, idProyecto.value)
    items.value = res.items || []
    if (!res.ok && res.mensaje) {
      errorLista.value = res.mensaje
    }
  } catch (err) {
    errorLista.value = err instanceof Error ? err.message : 'Error cargando posiciones de la obra.'
    items.value = []
  } finally {
    loadingLista.value = false
  }
}

function onObraCambiada(payload: { obraClave: string; obraNombre: string; idProyecto: number | null }) {
  obraClave.value = payload.obraClave
  obraNombre.value = payload.obraNombre
  idProyecto.value = payload.idProyecto
  void cargarListaObra()
}
</script>

<template>
  <div class="space-y-3 xl:space-y-4">
    <div class="grid grid-cols-1 xl:grid-cols-2 gap-3 sm:gap-4 xl:gap-5 items-stretch">
      <MobileCollapse title="Permisos de Obra" :icon="ShieldCheck">
        <PermisosProyectoCard
          :permisos-obra="items"
          :cargando-lista="loadingLista"
          @obra-cambiada="onObraCambiada"
          @permiso-guardado="cargarListaObra"
          @criterio-cambiado="(c) => { criterio = c }"
        />
      </MobileCollapse>

      <MobileCollapse
        title="Posiciones en la Obra"
        :icon="Users"
        :hint="items.length ? `${items.length}` : ''"
      >
        <PosicionesProyectoCard
          :obra-clave="obraClave"
          :obra-nombre="obraNombre"
          :items="items"
          :loading="loadingLista"
          :error-msg="errorLista"
          :criterio="criterio"
          @recargar="cargarListaObra"
        />
      </MobileCollapse>
    </div>
  </div>
</template>
