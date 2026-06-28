<script setup lang="ts">
import { onMounted, reactive, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import {
  ElButton,
  ElDialog,
  ElEmpty,
  ElForm,
  ElFormItem,
  ElInput,
  ElMessage,
  ElTag,
} from 'element-plus'
import { ArrowLeft, Delete, Edit, Plus, Refresh } from '@element-plus/icons-vue'
import {
  createProjectNetwork,
  deleteProjectNetwork,
  fetchProjectNetworks,
  type ProjectNetwork,
  updateProjectNetwork,
} from '@/entities/project-network'
import { fetchProject, type Project } from '@/entities/project'
import { fetchServices, type DockerService } from '@/entities/service'

const props = defineProps<{ projectId: string }>()
const router = useRouter()
const project = ref<Project | null>(null)
const services = ref<DockerService[]>([])
const networks = ref<ProjectNetwork[]>([])
const loading = ref(false)
const networkDialogVisible = ref(false)
const editingNetwork = ref<ProjectNetwork | null>(null)
const savingNetwork = ref(false)
const networkForm = reactive({
  name: '',
  docker_name: '',
})

async function load() {
  loading.value = true
  try {
    const [projectData, serviceData, networkData] = await Promise.all([
      fetchProject(props.projectId),
      fetchServices(props.projectId),
      fetchProjectNetworks(props.projectId),
    ])
    project.value = projectData
    services.value = serviceData
    networks.value = networkData
  } finally {
    loading.value = false
  }
}

function openCreatePage() {
  router.push({ name: 'service-create', params: { projectId: props.projectId } })
}

function goBack() {
  router.push({ name: 'projects' })
}

function serviceLink(service: DockerService) {
  return {
    name: 'service-detail',
    params: { projectId: props.projectId, serviceId: service.id },
  }
}

function formatPorts(ports: string[]) {
  return ports.length ? ports.join(', ') : '-'
}

function openCreateNetwork() {
  editingNetwork.value = null
  networkForm.name = ''
  networkForm.docker_name = ''
  networkDialogVisible.value = true
}

function openEditNetwork(network: ProjectNetwork) {
  editingNetwork.value = network
  networkForm.name = network.name
  networkForm.docker_name = network.docker_name
  networkDialogVisible.value = true
}

async function submitNetwork() {
  if (!networkForm.name.trim() || !networkForm.docker_name.trim()) {
    ElMessage.warning('请填写网络名称和 Docker 名称')
    return
  }
  savingNetwork.value = true
  try {
    if (editingNetwork.value) {
      await updateProjectNetwork(props.projectId, editingNetwork.value.id, {
        name: networkForm.name.trim(),
        docker_name: networkForm.docker_name.trim(),
      })
    } else {
      await createProjectNetwork(props.projectId, {
        name: networkForm.name.trim(),
        docker_name: networkForm.docker_name.trim(),
      })
    }
    networkDialogVisible.value = false
    await load()
    ElMessage.success('网络配置已保存')
  } catch (error: any) {
    ElMessage.error(error?.response?.data?.detail || '保存网络配置失败')
  } finally {
    savingNetwork.value = false
  }
}

async function removeNetwork(network: ProjectNetwork) {
  savingNetwork.value = true
  try {
    await deleteProjectNetwork(props.projectId, network.id)
    await load()
    ElMessage.success('网络已删除')
  } catch (error: any) {
    ElMessage.error(error?.response?.data?.detail || '删除网络失败')
  } finally {
    savingNetwork.value = false
  }
}

onMounted(load)
watch(() => props.projectId, load)
</script>

<template>
  <div class="project-detail">
    <header class="page-header">
      <button class="back-btn" @click="goBack">
        <ArrowLeft class="back-icon" />
        <span>返回</span>
      </button>
      <div class="title-block">
        <h1>{{ project?.name || '项目' }}</h1>
        <div class="subhead">{{ project?.description || '服务配置与发布' }}</div>
      </div>
      <div class="actions">
        <el-button :icon="Refresh" :loading="loading" @click="load">刷新</el-button>
        <el-button type="primary" :icon="Plus" @click="openCreatePage">新建服务</el-button>
      </div>
    </header>

    <section v-loading="loading" class="panel networks-panel">
      <div class="panel-head">
        <div>
          <h2>项目网络</h2>
          <p>Docker bridge 网络，同一网络内服务部署在同一 Agent</p>
        </div>
        <el-button type="primary" plain :icon="Plus" @click="openCreateNetwork">新建网络</el-button>
      </div>
      <div v-if="networks.length" class="network-list">
        <div v-for="network in networks" :key="network.id" class="network-row">
          <div class="network-main">
            <strong>{{ network.name }}</strong>
            <span>{{ network.docker_name }}</span>
          </div>
          <div class="network-actions">
            <el-button :icon="Edit" circle @click="openEditNetwork(network)" />
            <el-button
              :icon="Delete"
              circle
              type="danger"
              plain
              :loading="savingNetwork"
              @click="removeNetwork(network)"
            />
          </div>
        </div>
      </div>
      <el-empty v-else description="暂无项目网络" :image-size="60" />
    </section>

    <section v-loading="loading" class="panel services-panel">
      <div class="panel-head">
        <div>
          <h2>服务</h2>
          <p>当前项目的容器服务配置</p>
        </div>
      </div>
      <div v-if="services.length" class="service-grid">
        <router-link
          v-for="service in services"
          :key="service.id"
          class="service-card"
          :to="serviceLink(service)"
        >
          <div class="service-card-head">
            <div class="service-title-block">
              <h2>{{ service.name }}</h2>
              <div class="container-name">{{ service.container_name }}</div>
            </div>
            <el-tag size="small" :type="service.health_check_port > 0 ? 'success' : 'info'">
              {{ service.health_check_port > 0 ? `HTTP :${service.health_check_port}` : '跳过' }}
            </el-tag>
          </div>

          <div class="service-meta">
            <div class="meta-item">
              <span class="meta-label">默认 Agent</span>
              <span class="meta-value">{{ service.default_agent_id || '-' }}</span>
            </div>
            <div class="meta-item">
              <span class="meta-label">端口</span>
              <span class="meta-value">{{ formatPorts(service.ports) }}</span>
            </div>
          </div>
        </router-link>
      </div>
      <el-empty v-else description="暂无服务" :image-size="72" />
    </section>

    <el-dialog
      v-model="networkDialogVisible"
      :title="editingNetwork ? '编辑网络' : '新建网络'"
      width="460px"
      destroy-on-close
    >
      <el-form label-position="top" @submit.prevent>
        <el-form-item label="网络名称">
          <el-input v-model="networkForm.name" placeholder="backend" />
        </el-form-item>
        <el-form-item label="Docker 名称">
          <el-input v-model="networkForm.docker_name" placeholder="joinup_backend" />
        </el-form-item>
      </el-form>
      <template #footer>
        <div class="dialog-actions">
          <el-button :disabled="savingNetwork" @click="networkDialogVisible = false">取消</el-button>
          <el-button type="primary" :loading="savingNetwork" @click="submitNetwork">保存</el-button>
        </div>
      </template>
    </el-dialog>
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
.networks-panel {
  min-height: 128px;
}
.network-list {
  display: flex;
  flex-direction: column;
  gap: 10px;
}
.network-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 12px;
  border: 1px solid #e5e7eb;
  border-radius: 8px;
}
.network-main {
  display: flex;
  flex-direction: column;
  min-width: 0;
  gap: 4px;
}
.network-main strong,
.network-main span {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.network-main strong {
  font-size: 14px;
  color: #0f172a;
}
.network-main span {
  font-size: 12px;
  color: #64748b;
}
.network-actions {
  display: flex;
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
