<script setup lang="ts">
import type { ContainerLogs } from '@/api/deployments'
import ServiceLogs from '@/components/service-detail/ServiceLogs.vue'

defineProps<{
  containerLogs: ContainerLogs | null
  logsLoading: boolean
}>()

const emit = defineEmits<{
  refresh: []
}>()
</script>

<template>
  <div class="logs-content">
    <ServiceLogs
      :logs="containerLogs?.logs || ''"
      :loading="logsLoading"
      @refresh="emit('refresh')"
    />
  </div>
</template>
