<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElButton, ElDescriptions, ElDescriptionsItem, ElTable, ElTableColumn, ElTag } from 'element-plus'
import { fetchDeliveryRun, type DeliveryRun } from '@/entities/delivery'

const props = defineProps<{ deliveryRunId: string }>()
const router = useRouter()
const run = ref<DeliveryRun | null>(null)
const loading = ref(false)
let timer: number | undefined
const active = (status: string) => ['Queued', 'Running'].includes(status)
const type = (status: string) => status === 'Succeeded' ? 'success' : status === 'Failed' ? 'danger' : status === 'PartiallyFailed' ? 'warning' : 'info'

async function load() {
  if (loading.value) return
  loading.value = true
  try {
    run.value = await fetchDeliveryRun(props.deliveryRunId)
    if (!active(run.value.status) && timer !== undefined) { clearInterval(timer); timer = undefined }
  } finally { loading.value = false }
}
function back() {
  if (!run.value) return router.push({ name: 'projects' })
  return router.push({ name: 'service-detail', params: { projectId: run.value.project_id, serviceId: run.value.service_id } })
}
onMounted(() => { void load(); timer = window.setInterval(load, 2000) })
onBeforeUnmount(() => { if (timer !== undefined) clearInterval(timer) })
</script>

<template>
  <div class="delivery-detail">
    <header><ElButton @click="back">返回服务</ElButton><div><h1>Delivery Run</h1><p>{{ run?.git_branch }} · {{ run?.commit_sha.slice(0, 7) }}</p></div><ElButton :loading="loading" @click="load">刷新</ElButton></header>
    <section v-if="run" class="panel">
      <ElTag :type="type(run.status)" effect="dark">{{ run.status }}</ElTag>
      <ElDescriptions :column="2" border class="summary">
        <ElDescriptionsItem label="分支">{{ run.git_branch }}</ElDescriptionsItem>
        <ElDescriptionsItem label="Commit"><span class="mono">{{ run.commit_sha }}</span></ElDescriptionsItem>
        <ElDescriptionsItem label="构建">
          <ElButton v-if="run.image_build_id" link type="primary" @click="router.push({ name: 'image-build-detail', params: { buildId: run.image_build_id } })">{{ run.image_build_id }}</ElButton><span v-else>-</span>
        </ElDescriptionsItem>
        <ElDescriptionsItem label="GitHub Delivery"><span class="mono">{{ run.github_delivery_id }}</span></ElDescriptionsItem>
        <ElDescriptionsItem label="开始">{{ run.started_at || '-' }}</ElDescriptionsItem>
        <ElDescriptionsItem label="结束">{{ run.finished_at || '-' }}</ElDescriptionsItem>
        <ElDescriptionsItem v-if="run.error_message" label="结果" :span="2">{{ run.error_message }}</ElDescriptionsItem>
      </ElDescriptions>
    </section>
    <section v-if="run" class="panel"><h2>目标环境</h2>
      <ElTable :data="run.targets">
        <ElTableColumn prop="environment_name" label="环境" min-width="160" />
        <ElTableColumn label="状态" width="150"><template #default="{ row }"><ElTag :type="type(row.status)">{{ row.status }}</ElTag></template></ElTableColumn>
        <ElTableColumn label="部署" min-width="220"><template #default="{ row }"><ElButton v-if="row.deployment_id" link type="primary" @click="router.push({ name: 'deployment-detail', params: { deploymentId: row.deployment_id } })">{{ row.deployment_id }}</ElButton><span v-else>-</span></template></ElTableColumn>
        <ElTableColumn prop="error_message" label="结果" min-width="260" />
      </ElTable>
    </section>
  </div>
</template>

<style scoped>
.delivery-detail { min-height: 100%; box-sizing: border-box; padding: 24px; background: #f8fafc; }
header { display: grid; grid-template-columns: auto 1fr auto; align-items: center; gap: 16px; margin-bottom: 18px; }
h1 { margin: 0; font-size: 22px; } header p { margin: 4px 0 0; color: #64748b; }
.panel { margin-bottom: 18px; padding: 20px; background: #fff; border: 1px solid #e5e7eb; border-radius: 12px; }
.summary { margin-top: 16px; } h2 { margin: 0 0 16px; font-size: 16px; }.mono { font-family: "Geist Mono", monospace; }
</style>
