<script setup lang="ts">
import type { ContainerLogs } from '@/entities/service'
import ServiceLogs from '@/widgets/service-detail/ui/ServiceLogs.vue'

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
      :fill="true"
      @refresh="emit('refresh')"
    />
  </div>
</template>
