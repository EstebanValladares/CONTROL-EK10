import { createRouter, createWebHistory } from 'vue-router'
import { loginRoutes } from '@/modules/login/routes'
import { useAuthStore } from '@/modules/login/store'
import { usuariosRoutes } from '@/modules/usuarios/routes'

const router = createRouter({
  history: createWebHistory(),
  routes: [
    ...loginRoutes,
    ...usuariosRoutes,
    {
      path: '/',
      redirect: { name: 'usuarios' },
    },
    {
      path: '/proyectos',
      name: 'proyectos',
      meta: { title: 'Reporte de Insumos', folder: 'proyectos' },
      component: () => import('@/modules/proyectos/views/ReporteInsumosView.vue'),
    },
    {
      path: '/gestion-proyectos',
      name: 'proyectos_gestion',
      meta: { title: 'Proyectos', folder: 'proyectos_gestion' },
      component: () => import('@/modules/proyectos_gestion/views/ProyectosView.vue'),
    },
    {
      path: '/proveedores',
      name: 'proveedores',
      meta: { title: 'Proveedores', folder: 'proveedores' },
      component: () => import('@/modules/proveedores/views/ProveedoresView.vue'),
    },
    {
      path: '/obras',
      name: 'obras',
      meta: { title: 'Obras', folder: 'obras' },
      component: () => import('@/views/ModulePlaceholderView.vue'),
    },
    {
      path: '/ek9-ek10',
      name: 'ek9_ek10',
      meta: { title: 'EK9 - EK10', folder: 'ek9_ek10' },
      component: () => import('@/modules/ek9_ek10/views/Ek9Ek10View.vue'),
    },
    {
      path: '/orden-compra',
      name: 'orden_compra',
      meta: { title: 'Órdenes de Compra', folder: 'orden_compra' },
      component: () => import('@/modules/orden_compra/views/OrdenCompraView.vue'),
    },
    {
      path: '/puffy',
      name: 'puffy',
      meta: { title: 'Puffy Asistente', folder: 'puffy' },
      component: () => import('@/modules/puffy/views/PuffyView.vue'),
    },
    {
      path: '/ppto-kontrol',
      name: 'ppto_kontrol',
      meta: { title: 'Auditoría PptoKontrol', folder: 'ppto_kontrol' },
      component: () => import('@/modules/ppto_kontrol/views/PptoKontrolView.vue'),
    },
    {
      path: '/registro-oc',
      name: 'registro_oc',
      meta: { title: 'Registro OC', folder: 'registro_oc' },
      component: () => import('@/modules/registro_oc/views/RegistroOcView.vue'),
    },
    {
      path: '/dashboard',
      name: 'dashboard',
      component: () => import('@/views/DashboardView.vue'),
    },
  ],
})

router.beforeEach(async (to) => {
  const auth = useAuthStore()
  await auth.restoreSession()

  if (to.meta.public) {
    if (to.name === 'login' && auth.isAuthenticated) {
      return { name: 'usuarios' }
    }
    return true
  }

  if (!auth.isAuthenticated) {
    return { name: 'login' }
  }

  return true
})

export default router
