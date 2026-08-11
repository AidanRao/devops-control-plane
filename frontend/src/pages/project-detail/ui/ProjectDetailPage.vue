<script setup lang="ts">
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import {
  ElButton,
  ElEmpty,
  ElTag,
} from 'element-plus'
import { ArrowLeft, Delete, Plus, Refresh, Setting } from '@element-plus/icons-vue'
import { CircleArrowUp, Layers3 } from 'lucide-vue-next'
import {
  createProjectNetwork,
  deleteProjectNetwork,
  fetchProjectNetworks,
  type ProjectNetwork,
} from '@/entities/project-network'
import {
  createProjectEnvironment,
  deleteProject,
  deleteProjectEnvironment,
  fetchProject,
  fetchProjectEnvironments,
  hasProjectPermission,
  type Project,
  type ProjectEnvironment,
} from '@/entities/project'
import { fetchServices, type DockerService } from '@/entities/service'
import ProjectNetworkTopology from '@/widgets/project-network/ui/ProjectNetworkTopology.vue'
import { UiEnvironmentBadge, UiFormField, UiInput, UiModal, UiSkeleton } from '@/shared/ui'
import { confirm, notify } from '@/shared/lib/uiFeedback'

const props = defineProps<{ projectId: string }>()
const router = useRouter()
const project = ref<Project | null>(null)
const environments = ref<ProjectEnvironment[]>([])
const services = ref<DockerService[]>([])
const networks = ref<ProjectNetwork[]>([])
const projectLoading = ref(false)
const projectLoaded = ref(false)
const environmentsLoading = ref(false)
const environmentsLoaded = ref(false)
const servicesLoading = ref(false)
const servicesLoaded = ref(false)
const networksLoading = ref(false)
const networksLoaded = ref(false)
const loading = computed(() => projectLoading.value
  || environmentsLoading.value
  || servicesLoading.value
  || networksLoading.value)
const projectInitialLoading = computed(() => !projectLoaded.value)
const environmentsInitialLoading = computed(() => !environmentsLoaded.value)
const servicesInitialLoading = computed(() => !servicesLoaded.value)
const networksInitialLoading = computed(() => (
  !networksLoaded.value || !servicesLoaded.value
))
const networkDialogVisible = ref(false)
const environmentDialogVisible = ref(false)
const savingNetwork = ref(false)
const savingEnvironment = ref(false)
const networkForm = reactive({
  name: '',
})
const environmentForm = reactive({
  name: '',
})
const canWrite = computed(() => hasProjectPermission(project.value, 'project.write'))
const canDelete = computed(() => hasProjectPermission(project.value, 'project.delete'))

function openSettings() {
  router.push({ name: 'project-members', params: { projectId: props.projectId } })
}

const networkGroups = computed(() => {
  const groups = new Map<string, ProjectNetwork[]>()
  for (const network of networks.value) {
    const items = groups.get(network.name) ?? []
    items.push(network)
    groups.set(network.name, items)
  }
  return [...groups.entries()].map(([name, items]) => ({
    name,
    items: items.sort((a, b) => a.environment_name.localeCompare(b.environment_name)),
  }))
})

async function loadProjectData() {
  projectLoading.value = true
  try {
    project.value = await fetchProject(props.projectId)
  } finally {
    projectLoading.value = false
    projectLoaded.value = true
  }
}

async function loadEnvironments() {
  environmentsLoading.value = true
  try {
    environments.value = await fetchProjectEnvironments(props.projectId)
  } finally {
    environmentsLoading.value = false
    environmentsLoaded.value = true
  }
}

async function loadServices() {
  servicesLoading.value = true
  try {
    services.value = await fetchServices(props.projectId)
  } finally {
    servicesLoading.value = false
    servicesLoaded.value = true
  }
}

async function loadNetworks() {
  networksLoading.value = true
  try {
    networks.value = await fetchProjectNetworks(props.projectId)
  } finally {
    networksLoading.value = false
    networksLoaded.value = true
  }
}

async function load() {
  await Promise.all([
    loadProjectData(),
    loadEnvironments(),
    loadServices(),
    loadNetworks(),
  ])
}

function resetLoadedProject() {
  project.value = null
  environments.value = []
  services.value = []
  networks.value = []
  projectLoaded.value = false
  environmentsLoaded.value = false
  servicesLoaded.value = false
  networksLoaded.value = false
}

function openCreatePage() {
  router.push({ name: 'service-create', params: { projectId: props.projectId } })
}

function goBack() {
  router.push({ name: 'projects' })
}

async function removeProject() {
  const accepted = await confirm({
    title: `删除项目“${project.value?.name || ''}”？`,
    description: '项目、服务、部署历史和项目权限将被永久删除。',
    confirmText: '删除项目',
    tone: 'danger',
  })
  if (!accepted) return
  try {
    await deleteProject(props.projectId)
    notify.success('项目已删除')
    await router.replace({ name: 'projects' })
  } catch (error: any) {
    notify.error(error?.response?.data?.detail || '删除项目失败')
  }
}

function serviceLink(service: DockerService) {
  return {
    name: 'service-overview',
    params: { projectId: props.projectId, serviceId: service.id },
  }
}

function productionEnvironment(service: DockerService) {
  return service.environments.find((environment) => environment.environment_name === 'production')
}

function formatPorts(ports: NonNullable<ReturnType<typeof productionEnvironment>>['ports'] = []) {
  return ports.length ? ports.map((port) => `${port.host_port}:${port.container_port}`).join(', ') : '-'
}

function openCreateNetwork() {
  networkForm.name = ''
  networkDialogVisible.value = true
}

async function submitNetwork() {
  if (!networkForm.name.trim()) {
    notify.warning('请填写网络名称')
    return
  }
  savingNetwork.value = true
  try {
    await createProjectNetwork(props.projectId, {
      name: networkForm.name.trim(),
    })
    networkDialogVisible.value = false
    await load()
    notify.success('网络配置已保存')
  } catch (error: any) {
    notify.error(error?.response?.data?.detail || '保存网络配置失败')
  } finally {
    savingNetwork.value = false
  }
}

function openCreateEnvironment() {
  environmentForm.name = ''
  environmentDialogVisible.value = true
}

async function submitEnvironment() {
  if (!environmentForm.name.trim()) {
    notify.warning('请填写环境名称')
    return
  }
  savingEnvironment.value = true
  try {
    await createProjectEnvironment(props.projectId, { name: environmentForm.name.trim() })
    environmentDialogVisible.value = false
    await load()
    notify.success('环境已创建')
  } catch (error: any) {
    notify.error(error?.response?.data?.detail || '创建环境失败')
  } finally {
    savingEnvironment.value = false
  }
}

async function removeEnvironment(environment: ProjectEnvironment) {
  const confirmed = await confirm({
    title: `删除环境“${environment.name}”？`,
    description: '删除后将无法继续为该环境配置服务。',
    confirmText: '删除环境',
    tone: 'danger',
  })
  if (!confirmed) return
  savingEnvironment.value = true
  try {
    await deleteProjectEnvironment(props.projectId, environment.name)
    await load()
    notify.success('环境已删除')
  } catch (error: any) {
    notify.error(error?.response?.data?.detail || '删除环境失败')
  } finally {
    savingEnvironment.value = false
  }
}

async function removeNetworkGroup(items: ProjectNetwork[]) {
  const confirmed = await confirm({
    title: `删除网络“${items[0]?.name || ''}”？`,
    description: '删除后，使用该逻辑网络的服务将无法通过它通信。',
    confirmText: '删除网络',
    tone: 'danger',
  })
  if (!confirmed) return
  savingNetwork.value = true
  try {
    await Promise.all(items.map((network) => deleteProjectNetwork(props.projectId, network.id)))
    await load()
    notify.success('网络已删除')
  } catch (error: any) {
    notify.error(error?.response?.data?.detail || '删除网络失败')
  } finally {
    savingNetwork.value = false
  }
}

onMounted(load)
watch(() => props.projectId, () => {
  resetLoadedProject()
  void load()
})
</script>

<template>
  <div class="project-detail">
    <header class="page-header">
      <button class="back-btn" @click="goBack">
        <ArrowLeft class="back-icon" />
        <span>返回</span>
      </button>
      <div class="title-block">
        <template v-if="projectInitialLoading">
          <UiSkeleton width="180px" height="26px" />
          <UiSkeleton width="260px" />
        </template>
        <template v-else>
          <h1>{{ project?.name || '项目' }}</h1>
          <div class="subhead">{{ project?.description || '服务配置与发布' }}</div>
        </template>
      </div>
      <div class="actions">
        <el-button :icon="Refresh" :loading="loading" @click="load">刷新</el-button>
        <el-button :icon="Setting" @click="openSettings">Settings</el-button>
        <el-button v-if="canDelete" type="danger" plain :icon="Delete" @click="removeProject">删除项目</el-button>
        <el-button v-if="canWrite" type="primary" :icon="Plus" @click="openCreatePage">新建服务</el-button>
      </div>
    </header>

    <section class="panel environments-panel" :aria-busy="environmentsInitialLoading || undefined">
      <div class="panel-head">
        <div>
          <h2>项目环境</h2>
          <p>服务只能选择项目中已有环境，默认环境会自动分配给所有服务</p>
        </div>
        <el-button v-if="canWrite" type="primary" plain :icon="Plus" @click="openCreateEnvironment">新建环境</el-button>
      </div>
      <div v-if="environmentsInitialLoading" class="environment-list" aria-hidden="true">
        <div v-for="row in 3" :key="row" class="environment-row environment-row--skeleton">
          <div class="environment-main">
            <UiSkeleton variant="rect" :width="row === 1 ? '92px' : '76px'" height="24px" />
            <UiSkeleton v-if="row === 1" variant="rect" width="48px" height="24px" />
          </div>
          <UiSkeleton variant="circle" width="32px" height="32px" />
        </div>
      </div>
      <div v-else-if="environments.length" class="environment-list">
        <div v-for="environment in environments" :key="environment.id" class="environment-row">
          <div class="environment-main">
            <UiEnvironmentBadge :name="environment.name" />
            <el-tag v-if="environment.is_default" size="small" type="success">默认</el-tag>
          </div>
          <div class="environment-actions">
            <el-button
              v-if="canWrite && environment.name !== 'production'"
              :icon="Delete"
              circle
              type="danger"
              plain
              :loading="savingEnvironment"
              @click="removeEnvironment(environment)"
            />
          </div>
        </div>
      </div>
      <el-empty v-else description="暂无项目环境" :image-size="60" />
    </section>

    <section class="panel networks-panel" :aria-busy="networksInitialLoading || undefined">
      <div class="panel-head">
        <div>
          <h2>网络</h2>
          <p>管理项目内服务通信；每个逻辑网络都会为各环境生成一套隔离的 Docker 网络</p>
        </div>
        <el-button v-if="canWrite" type="primary" plain :icon="Plus" @click="openCreateNetwork">新建网络</el-button>
      </div>

      <div v-if="networksInitialLoading" class="network-topology-skeleton" aria-hidden="true">
        <UiSkeleton variant="rect" height="220px" />
      </div>
      <ProjectNetworkTopology
        v-else
        :services="services"
        :networks="networks"
      />

      <div class="logical-network-head">
        <div>
          <h3>逻辑网络</h3>
          <p>服务选择逻辑名称，部署时自动映射到所在环境的实际 Docker 网络。</p>
        </div>
        <span>{{ networkGroups.length }} 个网络</span>
      </div>
      <div v-if="networksInitialLoading" class="network-list" aria-hidden="true">
        <div v-for="row in 3" :key="row" class="network-row network-row--skeleton">
          <div class="network-main"><UiSkeleton variant="circle" width="32px" height="32px" /><div><UiSkeleton width="112px" /><UiSkeleton width="190px" /></div></div>
          <UiSkeleton variant="rect" width="82px" height="24px" />
          <UiSkeleton variant="circle" width="32px" height="32px" />
        </div>
      </div>
      <div v-else-if="networkGroups.length" class="network-list">
        <div v-for="group in networkGroups" :key="group.name" class="network-row">
          <div class="network-main">
            <span class="logical-network-icon"><Layers3 :size="16" /></span>
            <div>
              <strong>{{ group.name }}</strong>
              <span>所有环境自动生效 · bridge</span>
            </div>
          </div>
          <span class="network-global-badge"><CircleArrowUp :size="13" /> 全环境</span>
          <div class="network-actions">
            <el-button
              v-if="canWrite"
              :icon="Delete"
              circle
              type="danger"
              plain
              :loading="savingNetwork"
              @click="removeNetworkGroup(group.items)"
            />
          </div>
        </div>
      </div>
      <el-empty v-else description="暂无项目网络" :image-size="60" />
    </section>

    <section class="panel services-panel" :aria-busy="servicesInitialLoading || undefined">
      <div class="panel-head">
        <div>
          <h2>服务</h2>
          <p>当前项目的容器服务配置</p>
        </div>
      </div>
      <div v-if="servicesInitialLoading" class="service-grid" aria-hidden="true">
        <article v-for="card in 3" :key="card" class="service-card service-card--skeleton">
          <div class="service-card-head">
            <div class="service-title-block"><UiSkeleton width="128px" height="22px" /><UiSkeleton width="164px" /></div>
            <UiSkeleton variant="rect" width="64px" height="24px" />
          </div>
          <div class="service-meta">
            <div v-for="item in 2" :key="item" class="meta-item"><UiSkeleton width="96px" /><UiSkeleton :width="item === 1 ? '72%' : '54%'" /></div>
          </div>
        </article>
      </div>
      <div v-else-if="services.length" class="service-grid">
        <router-link
          v-for="service in services"
          :key="service.id"
          class="service-card"
          :to="serviceLink(service)"
        >
          <div class="service-card-head">
            <div class="service-title-block">
              <h2>{{ service.name }}</h2>
              <div class="container-name">{{ productionEnvironment(service)?.container_name || '-' }}</div>
            </div>
            <el-tag size="small" :type="service.health_check.enabled ? 'success' : 'info'">
              {{ service.health_check.enabled ? `HTTP :${service.health_check.port}` : '跳过' }}
            </el-tag>
          </div>

          <div class="service-meta">
            <div class="meta-item">
              <span class="meta-label">默认运行机器</span>
              <span class="meta-value">{{ productionEnvironment(service)?.agent_id || '-' }}</span>
            </div>
            <div class="meta-item">
              <span class="meta-label">端口</span>
              <span class="meta-value">{{ formatPorts(productionEnvironment(service)?.ports) }}</span>
            </div>
          </div>
        </router-link>
      </div>
      <el-empty v-else description="暂无服务" :image-size="72" />
    </section>

    <UiModal
      v-model:open="environmentDialogVisible"
      title="新建环境"
      size="sm"
      description="环境用于隔离服务配置和运行实例。"
      :busy="savingEnvironment"
      :dirty="Boolean(environmentForm.name)"
      confirm-text="创建环境"
      @confirm="submitEnvironment"
    >
      <UiFormField label="环境名称" required>
        <UiInput v-model="environmentForm.name" placeholder="staging" />
      </UiFormField>
    </UiModal>

    <UiModal
      v-model:open="networkDialogVisible"
      title="新建网络"
      size="sm"
      description="逻辑网络会为项目中的每个环境创建隔离网络。"
      :busy="savingNetwork"
      :dirty="Boolean(networkForm.name)"
      confirm-text="创建网络"
      @confirm="submitNetwork"
    >
      <UiFormField label="网络名称" required>
        <UiInput v-model="networkForm.name" placeholder="backend" />
      </UiFormField>
    </UiModal>
  </div>
</template>

<style scoped>
.project-detail {
  min-height: 100%;
  padding: 24px;
  box-sizing: border-box;
}
.page-header {
  display: grid;
  grid-template-columns: auto 1fr auto;
  align-items: center;
  gap: 16px;
  margin-bottom: 18px;
}
.back-btn {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 7px 12px 7px 9px;
  background: #ffffff;
  border: 1px solid #e5e7eb;
  border-radius: 999px;
  color: #334155;
  cursor: pointer;
}
.back-icon {
  width: 16px;
  height: 16px;
}
.title-block {
  min-width: 0;
}
h1 {
  margin: 0;
  font-size: 22px;
  color: #0f172a;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.subhead {
  margin-top: 4px;
  font-size: 13px;
  color: #64748b;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.actions {
  display: flex;
  gap: 8px;
  justify-content: flex-end;
}
.panel {
  background: #ffffff;
  border: 1px solid #e5e7eb;
  border-radius: 8px;
  padding: 14px;
}
.panel + .panel {
  margin-top: 14px;
}
.panel-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 14px;
}
.panel-head h2 {
  margin: 0;
  font-size: 16px;
  line-height: 1.35;
  color: #0f172a;
}
.panel-head p {
  margin: 4px 0 0;
  font-size: 12px;
  line-height: 1.45;
  color: #64748b;
}
.environments-panel,
.networks-panel {
  min-height: 128px;
}
.environment-list,
.network-list {
  display: flex;
  flex-direction: column;
  gap: 10px;
}
.environment-row,
.network-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 12px;
  border: 1px solid #e5e7eb;
  border-radius: 8px;
}
.environment-main {
  display: flex;
  align-items: center;
  min-width: 0;
  gap: 8px;
}
.environment-row--skeleton,
.network-row--skeleton { pointer-events: none; }
.network-topology-skeleton { margin-bottom: 2px; }
.network-main {
  display: flex;
  align-items: center;
  min-width: 0;
  gap: 10px;
}
.network-main > div {
  display: flex;
  min-width: 0;
  flex-direction: column;
  gap: 4px;
}
.network-main strong,
.network-main > div > span {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.network-main strong {
  font-size: 14px;
  color: #0f172a;
}
.network-main > div > span {
  font-size: 12px;
  color: #64748b;
}
.logical-network-icon {
  display: grid;
  flex: 0 0 auto;
  width: 34px;
  height: 34px;
  color: #2563eb;
  background: #eff6ff;
  border: 1px solid #dbeafe;
  border-radius: 9px;
  place-items: center;
}
.logical-network-head {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: 16px;
  margin: 22px 0 10px;
}
.logical-network-head h3 {
  margin: 0;
  color: #0f172a;
  font-size: 14px;
}
.logical-network-head p {
  margin: 4px 0 0;
  color: #64748b;
  font-size: 11px;
}
.logical-network-head > span {
  flex: 0 0 auto;
  padding: 4px 8px;
  color: #475569;
  font-size: 10px;
  background: #f8fafc;
  border: 1px solid #e2e8f0;
  border-radius: 999px;
}
.network-global-badge {
  display: inline-flex;
  flex: 0 0 auto;
  align-items: center;
  gap: 5px;
  padding: 5px 9px;
  color: #166534;
  font-size: 10px;
  font-weight: 700;
  background: #f0fdf4;
  border: 1px solid #dcfce7;
  border-radius: 999px;
}
.network-actions {
  display: flex;
  gap: 8px;
  flex: 0 0 auto;
}
.environment-actions {
  display: flex;
  align-items: center;
  gap: 8px;
  flex: 0 0 auto;
}
.services-panel {
  min-height: 168px;
}
.service-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(280px, 1fr));
  gap: 14px;
}
.service-card {
  display: flex;
  flex-direction: column;
  gap: 16px;
  min-height: 128px;
  padding: 16px;
  color: inherit;
  background: #ffffff;
  border: 1px solid #e5e7eb;
  border-radius: 8px;
  box-sizing: border-box;
  text-decoration: none;
  transition:
    border-color 0.16s ease,
    box-shadow 0.16s ease,
    transform 0.16s ease;
}
.service-card:hover {
  border-color: #bfdbfe;
  box-shadow: 0 10px 24px rgba(15, 23, 42, 0.08);
  transform: translateY(-1px);
}
.service-card-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 12px;
}
.service-title-block {
  min-width: 0;
}
.service-card--skeleton { pointer-events: none; }
.service-card--skeleton .service-title-block,
.service-card--skeleton .meta-item { display: grid; gap: 7px; }
h2 {
  margin: 0;
  font-size: 16px;
  line-height: 1.35;
  color: #0f172a;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.container-name {
  margin-top: 5px;
  font-size: 12px;
  line-height: 1.4;
  color: #64748b;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.service-meta {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(0, 1fr);
  gap: 12px;
  margin-top: auto;
}
.meta-item {
  min-width: 0;
}
.meta-label,
.meta-value {
  display: block;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.meta-label {
  margin-bottom: 5px;
  font-size: 12px;
  color: #94a3b8;
}
.meta-value {
  font-size: 13px;
  font-weight: 600;
  color: #334155;
}
@media (max-width: 760px) {
  .page-header {
    grid-template-columns: 1fr;
    align-items: flex-start;
  }
  .actions {
    justify-content: flex-start;
  }
  .panel-head {
    flex-direction: column;
  }
  .network-row {
    align-items: flex-start;
    flex-wrap: wrap;
  }
}
@media (max-width: 520px) {
  .project-detail {
    padding: 16px;
  }
  .service-grid {
    grid-template-columns: 1fr;
  }
  .service-meta {
    grid-template-columns: 1fr;
  }
}
</style>
