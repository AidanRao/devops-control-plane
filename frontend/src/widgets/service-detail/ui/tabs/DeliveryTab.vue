<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElButton, ElTable, ElTableColumn, ElTag } from 'element-plus'
import { fetchDeliveryRuns, type DeliveryRun } from '@/entities/delivery'

const props = defineProps<{ projectId: string; serviceId: string }>()
const router = useRouter()
const runs = ref<DeliveryRun[]>([])
const loading = ref(false)
let timer: number | undefined

function tagType(status: string) {
  if (status === 'Succeeded') return 'success'
  if (status === 'Failed') return 'danger'
  if (status === 'PartiallyFailed') return 'warning'
  return 'info'
}

async function load() {
  if (loading.value) return
  loading.value = true
  try { runs.value = await fetchDeliveryRuns(props.projectId, props.serviceId) } finally { loading.value = false }
}

function open(run: DeliveryRun) {
  router.push({ name: 'delivery-detail', params: { deliveryRunId: run.id } })
}

onMounted(() => { void load(); timer = window.setInterval(load, 5000) })
onBeforeUnmount(() => { if (timer !== undefined) window.clearInterval(timer) })
</script>

<template>
  <section class="delivery-tab">
    <header>
      <div><h3>Delivery Runs</h3><p>由 GitHub branch push 触发的自动构建与环境部署流程。</p></div>
      <ElButton :loading="loading" @click="load">刷新</ElButton>
    </header>
    <ElTable :data="runs" v-loading="loading" empty-text="暂无自动交付记录" @row-click="open">
      <ElTableColumn label="状态" width="150"><template #default="{ row }"><ElTag :type="tagType(row.status)">{{ row.status }}</ElTag></template></ElTableColumn>
      <ElTableColumn prop="git_branch" label="分支" min-width="150" />
      <ElTableColumn label="Commit" width="110"><template #default="{ row }"><span class="mono">{{ row.commit_sha.slice(0, 7) }}</span></template></ElTableColumn>
      <ElTableColumn label="环境" min-width="180"><template #default="{ row }">{{ row.targets.map((item: any) => item.environment_name).join(', ') }}</template></ElTableColumn>
      <ElTableColumn prop="created_at" label="触发时间" min-width="190" />
    </ElTable>
  </section>
</template>

<style scoped>
.delivery-tab { display: grid; gap: 18px; padding: 6px 0; }
header { display: flex; align-items: flex-start; justify-content: space-between; gap: 20px; }
h3 { margin: 0; font-size: 18px; color: #18181b; }
p { margin: 6px 0 0; font-size: 13px; color: #71717a; }
.mono { font-family: "Geist Mono", monospace; }
:deep(.el-table__row) { cursor: pointer; }
</style>
