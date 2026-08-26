import { defineStore } from 'pinia'
import { ref } from 'vue'
import { fetchAgents, updateAgentRemark, type AgentInfo } from '@/entities/agent'

export const useAgentStore = defineStore('agents', () => {
  const agents = ref<AgentInfo[]>([])
  const loading = ref(false)

  async function refresh() {
    loading.value = true
    try {
      agents.value = await fetchAgents()
    } finally {
      loading.value = false
    }
  }

  async function updateRemark(id: string, remark: string) {
    const result = await updateAgentRemark(id, remark)
    agents.value = agents.value.map((item) =>
      item.device_id === id
        ? {
            ...item,
            remark: result.remark ?? null,
          }
        : item,
    )
  }

  return {
    agents,
    loading,
    refresh,
    updateRemark,
  }
})
