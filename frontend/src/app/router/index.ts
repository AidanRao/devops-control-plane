import { createRouter, createWebHistory, type RouteRecordRaw } from 'vue-router'
import AgentDetailPage from '@/pages/agent-detail'
import AgentsPage from '@/pages/agents'
import DeploymentDetailPage from '@/pages/deployment-detail'
import DeliveryDetailPage from '@/pages/delivery-detail'
import ErrorPage from '@/pages/error'
import ImageBuildDetailPage from '@/pages/image-build-detail'
import ImageRegistriesPage from '@/pages/image-registries'
import ImageRepositoryDetailPage from '@/pages/image-repository-detail'
import ProjectDetailPage from '@/pages/project-detail'
import ProjectMembersPage from '@/pages/project-members'
import ProjectsPage from '@/pages/projects'
import ServiceCreatePage from '@/pages/service-create'
import ServiceDetailPage from '@/pages/service-detail'
import SystemMonitorPage from '@/pages/system-monitor'
import ServiceBuildsPage from '@/widgets/service-detail/ui/pages/ServiceBuildsPage.vue'
import ServiceDeliveryPage from '@/widgets/service-detail/ui/pages/ServiceDeliveryPage.vue'
import ServiceOverviewPage from '@/widgets/service-detail/ui/pages/ServiceOverviewPage.vue'
import ServiceRuntimePage from '@/widgets/service-detail/ui/pages/ServiceRuntimePage.vue'
import ServiceSettingsPage from '@/widgets/service-detail/ui/pages/ServiceSettingsPage.vue'

const routes: RouteRecordRaw[] = [
    {
      path: '/',
      name: 'overview',
      component: AgentsPage,
    },
    {
      path: '/agents',
      name: 'agents',
      component: AgentsPage,
    },
    {
      path: '/agents/:deviceId',
      name: 'agent-detail',
      component: AgentDetailPage,
      props: true,
    },
    {
      path: '/projects',
      name: 'projects',
      component: ProjectsPage,
    },
    {
      path: '/projects/:projectId',
      name: 'project-detail',
      component: ProjectDetailPage,
      props: true,
    },
    {
      path: '/projects/:projectId/services/new',
      name: 'service-create',
      component: ServiceCreatePage,
      props: true,
    },
    {
      path: '/projects/:projectId/settings/members',
      name: 'project-members',
      component: ProjectMembersPage,
      props: true,
    },
    {
      path: '/projects/:projectId/services/:serviceId',
      component: ServiceDetailPage,
      props: true,
      children: [
        {
          path: '',
          redirect: to => ({ name: 'service-overview', params: to.params }),
        },
        {
          path: 'overview',
          name: 'service-overview',
          component: ServiceOverviewPage,
        },
        {
          path: 'delivery',
          name: 'service-delivery',
          component: ServiceDeliveryPage,
        },
        {
          path: 'builds',
          name: 'service-builds',
          component: ServiceBuildsPage,
        },
        {
          path: 'runtime',
          name: 'service-runtime',
          component: ServiceRuntimePage,
        },
        {
          path: 'settings',
          name: 'service-settings',
          component: ServiceSettingsPage,
        },
      ],
    },
    {
      path: '/deployments/:deploymentId',
      name: 'deployment-detail',
      component: DeploymentDetailPage,
      props: true,
    },
    {
      path: '/delivery-records/:deliveryTargetId',
      name: 'delivery-detail',
      component: DeliveryDetailPage,
      props: true,
    },
    {
      path: '/image-builds/:buildId',
      name: 'image-build-detail',
      component: ImageBuildDetailPage,
      props: true,
    },
    {
      path: '/image-registries',
      name: 'image-registries',
      component: ImageRegistriesPage,
    },
    {
      path: '/image-registries/repositories/:repositoryId',
      name: 'image-repository-detail',
      component: ImageRepositoryDetailPage,
      props: true,
    },
    {
      path: '/system-monitor',
      name: 'system-monitor',
      component: SystemMonitorPage,
    },
    {
      path: '/error',
      name: 'error',
      component: ErrorPage,
    },
]

if (import.meta.env.DEV) {
  routes.push({
    path: '/dev/ui-kit',
    name: 'dev-ui-kit',
    component: () => import('@/pages/dev-ui-kit'),
  })
}

export const router = createRouter({
  history: createWebHistory('/'),
  routes,
})
