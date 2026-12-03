import type { RouteRecordRaw } from 'vue-router'

export const usuariosRoutes: RouteRecordRaw[] = [
  {
    path: '/usuarios',
    name: 'usuarios',
    component: () => import('./views/UsuariosView.vue'),
  },
]
