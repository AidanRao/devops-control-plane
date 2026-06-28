<script setup lang="ts">
import type { Deployment } from '@/entities/deployment'
import type { ContainerLogs, DockerService } from '@/entities/service'
import OverviewCards from '@/components/service-detail/OverviewCards.vue'
import ServiceLogs from '@/components/service-detail/ServiceLogs.vue'

defineProps<{
  service: DockerService | null
  deployments: Deployment[]
  containerLogs: ContainerLogs | null
  logsLoading: boolean
  runtimeStatusLabel: string
  runtimeStatusDesc: string
}>()

const emit = defineEmits<{
  viewLogs: []
  configureAccess: []
  refreshLogs: []
}>()
</script>

<template>
  <div class="overview-content">
    <OverviewCards
      :status="runtimeStatusLabel"
      :status-desc="runtimeStatusDesc"
      :image-name="service?.name || ''"
      :image-repository="service?.image_repository || ''"
      :image-tag="service?.build_enabled ? 'latest' : '-'"
      :last-deploy-time="deployments[0]?.finished_at || ''"
      :access-address="''"
      @view-logs="emit('viewLogs')"
      @configure-access="emit('configureAccess')"
    />
    <ServiceLogs
      :logs="containerLogs?.logs || ''"
      :loading="logsLoading"
      @refresh="emit('refreshLogs')"
    />
  </div>
</template>
