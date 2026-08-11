<script setup lang="ts">
import type { Project } from '@/entities/project'
import type { DockerService } from '@/entities/service'
import ServiceContextSwitcher from './ServiceContextSwitcher.vue'
import { UiSkeleton } from '@/shared/ui'

withDefaults(defineProps<{
  project: Project | null
  service: DockerService | null
  projects: Project[]
  services: DockerService[]
  locationLabel: string
  loading?: boolean
  initialLoading?: boolean
  projectSwitcherError?: string
  serviceSwitcherError?: string
  canWrite?: boolean
}>(), {
  loading: false,
  initialLoading: false,
  projectSwitcherError: '',
  serviceSwitcherError: '',
  canWrite: false,
})

const emit = defineEmits<{
  selectProject: [id: string]
  clearProject: []
  selectService: [id: string]
  clearService: []
  createService: []
}>()
</script>

<template>
  <header class="service-top-bar">
    <div class="service-top-bar-context">
      <template v-if="initialLoading">
        <UiSkeleton variant="rect" width="112px" height="32px" />
        <span class="service-top-bar-separator">/</span>
        <UiSkeleton variant="rect" width="132px" height="32px" />
      </template>
      <template v-else>
      <ServiceContextSwitcher
        :label="project?.name || 'Project'"
        :current-id="project?.id || ''"
        :items="projects"
        search-placeholder="Find Project..."
        empty-text="No projects found"
        :loading="loading"
        :error="projectSwitcherError"
        @select="emit('selectProject', $event)"
        @clear="emit('clearProject')"
      />
      <span class="service-top-bar-separator">/</span>
      <ServiceContextSwitcher
        :label="service?.name || 'Service'"
        :current-id="service?.id || ''"
        :items="services"
        search-placeholder="Find Service..."
        empty-text="No services found"
        :loading="loading"
        :error="serviceSwitcherError"
        footer-label="Create Service"
        :footer-disabled="!canWrite"
        @select="emit('selectService', $event)"
        @clear="emit('clearService')"
        @footer="emit('createService')"
      />
      </template>
    </div>

    <div class="service-top-bar-location" aria-current="page">{{ locationLabel }}</div>
    <div class="service-top-bar-spacer" aria-hidden="true"></div>
  </header>
</template>

<style scoped>
.service-top-bar {
  position: relative;
  z-index: 90;
  display: grid;
  height: var(--app-shell-header-height);
  min-height: var(--app-shell-header-height);
  grid-template-columns: minmax(0, 1fr) auto minmax(0, 1fr);
  align-items: center;
  box-sizing: border-box;
  padding: 0 20px;
  background: #fff;
  border-bottom: 1px solid #e2e8f0;
}

.service-top-bar-context {
  display: flex;
  overflow: hidden;
  min-width: 0;
  align-items: center;
  justify-self: start;
}

.service-top-bar-separator {
  flex: 0 0 auto;
  padding: 0 2px;
  color: #a1a1aa;
  font-size: 18px;
  font-weight: 300;
}

.service-top-bar-location {
  max-width: 42vw;
  overflow: hidden;
  color: #18181b;
  font-size: 14px;
  font-weight: 600;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.service-top-bar-spacer {
  min-width: 0;
}

@media (max-width: 760px) {
  .service-top-bar {
    grid-template-columns: minmax(0, 1fr) auto;
    padding: 0 10px;
  }

  .service-top-bar-location {
    max-width: 32vw;
    font-size: 12px;
  }

  .service-top-bar-spacer {
    display: none;
  }
}
</style>
