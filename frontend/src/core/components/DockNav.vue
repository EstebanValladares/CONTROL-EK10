<script setup lang="ts">
import type { Component } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import {
  ArrowLeftRight,
  Bot,
  Building2,
  ClipboardList,
  FolderGit2,
  FolderKanban,
  HardHat,
  ShieldAlert,
  ShoppingCart,
  Users,
} from 'lucide-vue-next'

interface DockItem {
  id: string
  nombre: string
  routeName: string
  tileClass: string
  icon: Component
}

const route = useRoute()
const router = useRouter()

const items: DockItem[] = [
  { id: 'usuarios', nombre: 'Usuarios', routeName: 'usuarios', tileClass: 'tile-usuarios', icon: Users },
  { id: 'proyectos', nombre: 'Reporte de Insumos', routeName: 'proyectos', tileClass: 'tile-proyectos', icon: FolderKanban },
  { id: 'proyectos_gestion', nombre: 'Proyectos', routeName: 'proyectos_gestion', tileClass: 'tile-proyectos_gestion', icon: FolderGit2 },
  { id: 'proveedores', nombre: 'Proveedores', routeName: 'proveedores', tileClass: 'tile-proveedores', icon: Building2 },
  { id: 'obras', nombre: 'Obras', routeName: 'obras', tileClass: 'tile-obras', icon: HardHat },
  { id: 'ek9_ek10', nombre: 'EK9 - EK10', routeName: 'ek9_ek10', tileClass: 'tile-ek9_ek10', icon: ArrowLeftRight },
  { id: 'orden_compra', nombre: 'Órdenes de Compra', routeName: 'orden_compra', tileClass: 'tile-orden_compra', icon: ShoppingCart },
  { id: 'puffy', nombre: 'Puffy', routeName: 'puffy', tileClass: 'tile-puffy', icon: Bot },
  { id: 'ppto_kontrol', nombre: 'PptoKontrol', routeName: 'ppto_kontrol', tileClass: 'tile-ppto_kontrol', icon: ShieldAlert },
  { id: 'registro_oc', nombre: 'Registro OC', routeName: 'registro_oc', tileClass: 'tile-registro_oc', icon: ClipboardList },
]

function goTo(item: DockItem) {
  router.push({ name: item.routeName })
}
</script>

<template>
  <nav
    class="inline-flex items-center gap-2 p-1.5 rounded-2xl bg-slate-50/90 border border-slate-200/80 shadow-[0_2px_10px_rgba(15,23,42,0.04)] select-none overflow-x-auto max-w-full"
    aria-label="Módulos"
  >
    <button
      v-for="item in items"
      :key="item.id"
      type="button"
      class="squircle-dock-btn"
      :class="[item.tileClass, route.name === item.routeName ? 'is-active' : '']"
      :title="item.nombre"
      @click="goTo(item)"
    >
      <component :is="item.icon" :size="18" :stroke-width="2.1" class="shrink-0" />

      <span class="squircle-dock-label font-semibold text-xs sm:text-[13px]">
        {{ item.nombre }}
      </span>
    </button>
  </nav>
</template>

<style scoped>
/* Estilo tarjeta redondeada (squircle) con relieve suave, compacta en reposo */
.squircle-dock-btn {
  height: 44px;
  min-width: 44px;
  max-width: 44px;
  padding: 0 12px;
  border-radius: 14px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  overflow: hidden;
  cursor: pointer;
  border: 1px solid rgba(15, 23, 42, 0.06);
  box-shadow:
    0 2px 6px rgba(15, 23, 42, 0.05),
    0 1px 2px rgba(15, 23, 42, 0.04);
  transition:
    max-width 0.32s cubic-bezier(0.16, 1, 0.3, 1),
    padding 0.32s cubic-bezier(0.16, 1, 0.3, 1),
    background-color 0.2s ease,
    border-color 0.2s ease,
    box-shadow 0.2s ease,
    transform 0.2s ease;
  will-change: max-width, padding;
}

/* Expansión suave al pasar el mouse para mostrar el nombre de la vista */
.squircle-dock-btn:hover {
  max-width: 260px;
  padding: 0 15px;
  justify-content: flex-start;
  transform: translateY(-1px);
}

.squircle-dock-label {
  max-width: 0;
  opacity: 0;
  margin-left: 0;
  overflow: hidden;
  white-space: nowrap;
  pointer-events: none;
  transition:
    max-width 0.32s cubic-bezier(0.16, 1, 0.3, 1),
    opacity 0.22s ease,
    margin-left 0.32s cubic-bezier(0.16, 1, 0.3, 1);
  will-change: max-width, opacity, margin-left;
}

.squircle-dock-btn:hover .squircle-dock-label {
  max-width: 200px;
  opacity: 1;
  margin-left: 9px;
}

/* Colores pastel diversos (reposo) */
.tile-usuarios {
  background-color: #eff6ff;
  color: #3b82f6;
}
.tile-proyectos {
  background-color: #f5f3ff;
  color: #8b5cf6;
}
.tile-proveedores {
  background-color: #fffbeb;
  color: #f59e0b;
}
.tile-obras {
  background-color: #ecfdf5;
  color: #10b981;
}
.tile-ek9_ek10 {
  background-color: #fdf2f8;
  color: #db2777;
}
.tile-orden_compra {
  background-color: #fff7ed;
  color: #ea580c;
}
.tile-proyectos_gestion {
  background-color: #eef2ff;
  color: #4f46e5;
}

/* Hover o Activo (pastel más definido + borde + sombra suave) */
.tile-usuarios:hover,
.tile-usuarios.is-active {
  background-color: #dbeafe;
  color: #1d4ed8;
  border-color: #93c5fd;
  box-shadow: 0 4px 12px rgba(59, 130, 246, 0.16);
}
.tile-proyectos:hover,
.tile-proyectos.is-active {
  background-color: #ede9fe;
  color: #7c3aed;
  border-color: #c4b5fd;
  box-shadow: 0 4px 12px rgba(124, 58, 237, 0.16);
}
.tile-proveedores:hover,
.tile-proveedores.is-active {
  background-color: #fef3c7;
  color: #d97706;
  border-color: #fcd34d;
  box-shadow: 0 4px 12px rgba(217, 119, 6, 0.16);
}
.tile-obras:hover,
.tile-obras.is-active {
  background-color: #d1fae5;
  color: #059669;
  border-color: #6ee7b7;
  box-shadow: 0 4px 12px rgba(16, 185, 129, 0.16);
}
.tile-ek9_ek10:hover,
.tile-ek9_ek10.is-active {
  background-color: #fce7f3;
  color: #be185d;
  border-color: #f9a8d4;
  box-shadow: 0 4px 12px rgba(219, 39, 119, 0.16);
}
.tile-orden_compra:hover,
.tile-orden_compra.is-active {
  background-color: #ffedd5;
  color: #c2410c;
  border-color: #fdba74;
  box-shadow: 0 4px 12px rgba(234, 88, 12, 0.16);
}
.tile-proyectos_gestion:hover,
.tile-proyectos_gestion.is-active {
  background-color: #e0e7ff;
  color: #4338ca;
  border-color: #a5b4fc;
  box-shadow: 0 4px 12px rgba(79, 70, 229, 0.16);
}
.tile-puffy {
  background-color: #f5f3ff;
  color: #7c3aed;
}
.tile-puffy:hover,
.tile-puffy.is-active {
  background-color: #ede9fe;
  color: #6d28d9;
  border-color: #c4b5fd;
  box-shadow: 0 4px 12px rgba(124, 58, 237, 0.16);
}
.tile-ppto_kontrol {
  background-color: #fff1f2;
  color: #e11d48;
}
.tile-ppto_kontrol:hover,
.tile-ppto_kontrol.is-active {
  background-color: #ffe4e6;
  color: #be123c;
  border-color: #fda4af;
  box-shadow: 0 4px 12px rgba(225, 29, 72, 0.16);
}
.tile-registro_oc {
  background-color: #ecfeff;
  color: #0891b2;
}
.tile-registro_oc:hover,
.tile-registro_oc.is-active {
  background-color: #cffafe;
  color: #0e7490;
  border-color: #67e8f9;
  box-shadow: 0 4px 12px rgba(8, 145, 178, 0.16);
}
</style>
