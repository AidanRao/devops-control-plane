<script setup lang="ts">
import { onMounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import {
  ElButton,
  ElEmpty,
  ElMessage,
  ElTag,
} from 'element-plus'
import { ArrowLeft, Plus, Refresh } from '@element-plus/icons-vue'
import { fetchAgents, type AgentInfo } from '@/api/agents'
import ServiceConfigDialog from '@/components/ServiceConfigDialog.vue'
import {
  createService,
  fetchProject,
  fetchServices,
  parseComposeServiceConfig,
  type DockerService,
  type Project,
  type ServicePayload,
} from '@/api/deployments'

const props = defineProps<{ projectId: string }>()
const router = useRouter()
const project = ref<Project | null>(null)
const services = ref<DockerService[]>([])
const agents = ref<AgentInfo[]>([])
const loading = ref(false)
const dialogVisible = ref(false)
const saving = ref(false)

async function load() {
  loading.value = true
  try {
    const [projectData, serviceData, agentData] = await Promise.all([
      fetchProject(props.projectId),
      fetchServices(props.projectId),
      fetchAgents(),
    ])
    project.value = projectData
    services.value = serviceData
    agents.value = agentData
  } finally {
    loading.value = false
  }
}

function openCreateDialog() {
  dialogVisible.value = true
}

async function submitService(payload: ServicePayload) {
  saving.value = true
  try {
    const service = await createService(props.projectId, payload)
    dialogVisible.value = false
    await router.push({
      name: 'service-detail',
      params: { projectId: props.projectId, serviceId: service.id },
    })
  } catch (e: any) {
    ElMessage.error(e?.response?.data?.detail || '创建服务失败')
  } finally {
    saving.value = false
  }
}

async function parseComposeFile(content: string) {
  return await parseComposeServiceConfig(props.projectId, content)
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
        <el-button type="primary" :icon="Plus" @click="openCreateDialog">新建服务</el-button>
      </div>
    </header>

    <section v-loading="loading" class="panel services-panel">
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

    <ServiceConfigDialog
      v-model:visible="dialogVisible"
      title="新建服务"
      submit-text="创建"
      :saving="saving"
      :agents="agents"
      allow-compose-import
      :parse-compose="parseComposeFile"
      @submit="submitService"
    />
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
