<script setup lang="ts">
import { computed } from 'vue'
import { useRoute } from 'vue-router'

const props = defineProps<{
  projectId: string
  serviceId: string
}>()

const route = useRoute()

const items = computed(() => [
  { label: 'Overview', name: 'service-overview' },
  { label: 'Delivery', name: 'service-delivery' },
  { label: 'Builds', name: 'service-builds' },
  { label: 'Runtime', name: 'service-runtime' },
  { label: 'Settings', name: 'service-settings', query: { tab: 'general' } },
])

function isActive(name: string) {
  return route.name === name
}
</script>

<template>
  <nav class="service-page-nav" aria-label="Service pages">
    <router-link
      v-for="item in items"
      :key="item.name"
      :to="{
        name: item.name,
        params: { projectId: props.projectId, serviceId: props.serviceId },
        query: item.query,
      }"
      class="service-page-nav-link"
      :class="{ 'is-active': isActive(item.name) }"
    >
      {{ item.label }}
    </router-link>
  </nav>
</template>

<style scoped>
.service-page-nav {
  display: flex;
  min-height: 50px;
  align-items: flex-end;
  gap: 26px;
  box-sizing: border-box;
  padding: 0 20px;
  overflow-x: auto;
  flex: 0 0 auto;
  background: #fff;
  border-bottom: 1px solid #e2e8f0;
  scrollbar-width: none;
}

.service-page-nav::-webkit-scrollbar {
  display: none;
}

.service-page-nav-link {
  position: relative;
  display: inline-flex;
  height: 50px;
  align-items: center;
  flex: 0 0 auto;
  color: #52525b;
  font-size: 14px;
  font-weight: 500;
  text-decoration: none;
}

.service-page-nav-link::after {
  position: absolute;
  right: 0;
  bottom: -1px;
  left: 0;
  height: 2px;
  background: #18181b;
  content: '';
  opacity: 0;
}

.service-page-nav-link:hover,
.service-page-nav-link.is-active {
  color: #18181b;
}

.service-page-nav-link.is-active::after {
  opacity: 1;
}
</style>
