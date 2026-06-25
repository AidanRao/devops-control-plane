import { createRouter, createWebHistory } from 'vue-router'
import AgentList from '@/views/AgentList.vue'
import AgentDetail from '@/views/AgentDetail.vue'
import ErrorPage from '@/views/ErrorPage.vue'
import ProjectList from '@/views/ProjectList.vue'
import ProjectDetail from '@/views/ProjectDetail.vue'
import ServiceCreate from '@/views/ServiceCreate.vue'
import ServiceDetail from '@/views/ServiceDetail.vue'
import DeploymentDetail from '@/views/DeploymentDetail.vue'
import ImageBuildDetail from '@/views/ImageBuildDetail.vue'
import ImageRegistryList from '@/views/ImageRegistryList.vue'
import ImageRepositoryDetail from '@/views/ImageRepositoryDetail.vue'

const router = createRouter({
  history: createWebHistory('/ui/'),
  routes: [
    {
      path: '/',
      name: 'overview',
      component: AgentList,
    },
    {
      path: '/agents',
      name: 'agents',
      component: AgentList,
    },
    {
      path: '/agents/:deviceId',
      name: 'agent-detail',
      component: AgentDetail,
      props: true,
    },
    {
      path: '/projects',
      name: 'projects',
      component: ProjectList,
    },
    {
      path: '/projects/:projectId',
      name: 'project-detail',
      component: ProjectDetail,
      props: true,
    },
    {
      path: '/projects/:projectId/services/new',
      name: 'service-create',
      component: ServiceCreate,
      props: true,
    },
    {
      path: '/projects/:projectId/services/:serviceId',
      name: 'service-detail',
      component: ServiceDetail,
      props: true,
    },
    {
      path: '/deployments/:deploymentId',
      name: 'deployment-detail',
      component: DeploymentDetail,
      props: true,
    },
    {
      path: '/image-builds/:buildId',
      name: 'image-build-detail',
      component: ImageBuildDetail,
      props: true,
    },
    {
      path: '/image-registries',
      name: 'image-registries',
      component: ImageRegistryList,
    },
    {
      path: '/image-registries/repositories/:repositoryId',
      name: 'image-repository-detail',
      component: ImageRepositoryDetail,
      props: true,
    },
    {
      path: '/error',
      name: 'error',
      component: ErrorPage,
    },
  ],
})

export default router
