<script setup lang="ts">
import { onMounted, reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import {
  ElButton,
  ElDialog,
  ElEmpty,
  ElInput,
  ElMessage,
  ElTable,
  ElTableColumn,
} from 'element-plus'
import { Plus, Refresh } from '@element-plus/icons-vue'
import { createProject, fetchProjects, type Project } from '@/entities/project'

const router = useRouter()
const projects = ref<Project[]>([])
const loading = ref(false)
const dialogVisible = ref(false)
const saving = ref(false)
const form = reactive({ name: '', description: '' })

async function loadProjects() {
  loading.value = true
  try {
    projects.value = await fetchProjects()
  } finally {
    loading.value = false
  }
}

function openCreateDialog() {
  form.name = ''
  form.description = ''
  dialogVisible.value = true
}

async function submitProject() {
  if (!form.name.trim()) {
    ElMessage.warning('项目名称不能为空')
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
    ElMessage.error(e?.response?.data?.detail || '创建项目失败')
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
      <el-table :data="projects" v-loading="loading" size="small" stripe border empty-text=" ">
        <template #empty>
          <el-empty description="暂无项目" :image-size="72" />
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

    <el-dialog v-model="dialogVisible" title="新建项目" width="520px" destroy-on-close>
      <div class="form-stack">
        <el-input v-model="form.name" maxlength="100" placeholder="项目名称" />
        <el-input
          v-model="form.description"
          type="textarea"
          :rows="3"
          maxlength="1000"
          placeholder="描述"
        />
      </div>
      <template #footer>
        <div class="dialog-actions">
          <el-button @click="dialogVisible = false">取消</el-button>
          <el-button type="primary" :loading="saving" @click="submitProject">创建</el-button>
        </div>
      </template>
    </el-dialog>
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
.dialog-actions {
  display: flex;
  justify-content: flex-end;
  gap: 8px;
}
@media (max-width: 720px) {
  .page-header {
    align-items: flex-start;
    flex-direction: column;
  }
  .actions {
    justify-content: flex-start;
  }
}
</style>
