<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import {
  ElButton,
  ElEmpty,
  ElTable,
  ElTableColumn,
} from 'element-plus'
import { Plus, Refresh } from '@element-plus/icons-vue'
import { createProject, fetchProjects, type Project } from '@/entities/project'
import { UiFormField, UiInput, UiModal, UiSkeleton } from '@/shared/ui'
import { notify } from '@/shared/lib/uiFeedback'

const router = useRouter()
const projects = ref<Project[]>([])
const loading = ref(false)
const loaded = ref(false)
const dialogVisible = ref(false)
const saving = ref(false)
const form = reactive({ name: '', description: '' })
const formDirty = computed(() => Boolean(form.name || form.description))
const initialLoading = computed(() => !loaded.value)

async function loadProjects() {
  loading.value = true
  try {
    projects.value = await fetchProjects()
  } finally {
    loading.value = false
    loaded.value = true
  }
}

function openCreateDialog() {
  form.name = ''
  form.description = ''
  dialogVisible.value = true
}

async function submitProject() {
  if (!form.name.trim()) {
    notify.warning('项目名称不能为空')
    return
  }
  saving.value = true
  try {
    const project = await createProject({
      name: form.name.trim(),
      description: form.description.trim(),
    })
    dialogVisible.value = false
    await router.push({ name: 'project-detail', params: { projectId: project.id } })
  } catch (e: any) {
    notify.error(e?.response?.data?.detail || '创建项目失败')
  } finally {
    saving.value = false
  }
}

onMounted(loadProjects)
</script>

<template>
  <div class="projects">
    <header class="page-header">
      <div>
        <h1>项目</h1>
        <div class="subhead">服务发布与部署记录</div>
      </div>
      <div class="actions">
        <el-button :icon="Refresh" :loading="loading" @click="loadProjects">刷新</el-button>
        <el-button type="primary" :icon="Plus" @click="openCreateDialog">新建项目</el-button>
      </div>
    </header>

    <section class="panel">
      <el-table
        :data="projects"
        :aria-busy="initialLoading || undefined"
        size="small"
        stripe
        border
        empty-text=" "
      >
        <template #empty>
          <div v-if="initialLoading" class="project-table-skeleton" aria-hidden="true">
            <div v-for="row in 5" :key="row" class="project-table-skeleton__row">
              <UiSkeleton :width="row % 2 ? '68%' : '82%'" />
              <UiSkeleton :width="row % 2 ? '88%' : '74%'" />
              <UiSkeleton width="72%" />
            </div>
          </div>
          <el-empty v-else description="暂无项目" :image-size="72" />
        </template>
        <el-table-column prop="name" label="项目" min-width="180">
          <template #default="{ row }: { row: Project }">
            <router-link
              class="name-link"
              :to="{ name: 'project-detail', params: { projectId: row.id } }"
            >
              {{ row.name }}
            </router-link>
          </template>
        </el-table-column>
        <el-table-column prop="description" label="描述" min-width="260" show-overflow-tooltip />
        <el-table-column prop="created_at" label="创建时间" width="210" />
      </el-table>
    </section>

    <UiModal
      v-model:open="dialogVisible"
      title="新建项目"
      description="创建一个用于组织服务、环境和部署的项目。"
      :busy="saving"
      :dirty="formDirty"
      confirm-text="创建项目"
      @confirm="submitProject"
    >
      <div class="form-stack">
        <UiFormField label="项目名称" required>
          <UiInput v-model="form.name" maxlength="100" placeholder="例如：支付平台" />
        </UiFormField>
        <UiFormField label="描述">
          <UiInput v-model="form.description" type="textarea" :rows="3" maxlength="1000" placeholder="说明项目用途" />
        </UiFormField>
      </div>
    </UiModal>
  </div>
</template>

<style scoped>
.projects {
  min-height: 100%;
  padding: 24px;
  box-sizing: border-box;
}
.page-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  margin-bottom: 18px;
}
h1 {
  margin: 0;
  font-size: 22px;
  color: #0f172a;
}
.subhead {
  margin-top: 4px;
  font-size: 13px;
  color: #64748b;
}
.actions {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
  justify-content: flex-end;
}
.panel {
  background: #ffffff;
  border: 1px solid #e5e7eb;
  border-radius: 8px;
  padding: 14px;
}
.project-table-skeleton { width: 100%; }
.panel :deep(.el-table__empty-text) { width: 100%; }
.project-table-skeleton__row {
  display: grid;
  grid-template-columns: minmax(180px, 1fr) minmax(260px, 1.45fr) 210px;
  gap: 24px;
  align-items: center;
  min-height: 44px;
  padding: 0 12px;
  box-sizing: border-box;
  border-bottom: 1px solid #ebeef5;
}
.project-table-skeleton__row:last-child { border-bottom: 0; }
.name-link {
  color: #2563eb;
  font-weight: 600;
  text-decoration: none;
}
.name-link:hover {
  text-decoration: underline;
}
.form-stack {
  display: flex;
  flex-direction: column;
  gap: 12px;
}
@media (max-width: 720px) {
  .page-header {
    align-items: flex-start;
    flex-direction: column;
  }
  .actions {
    justify-content: flex-start;
  }
  .project-table-skeleton__row { grid-template-columns: minmax(140px, 1fr) minmax(180px, 1.2fr) 160px; }
}
</style>
