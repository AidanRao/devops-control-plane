<script setup lang="ts">
import { ref } from 'vue'
import { RouterView } from 'vue-router'
import Sidebar from '@/widgets/sidebar/ui/Sidebar.vue'
import { UiProvider } from '@/shared/ui'

const sidebarCollapsed = ref(false)

const handleSidebarToggle = (value: boolean) => {
  sidebarCollapsed.value = value
}
</script>

<template>
  <UiProvider>
    <div class="app-container">
      <Sidebar @toggle="handleSidebarToggle" />
      <main :class="['main-content', { 'main-content-collapsed': sidebarCollapsed }]">
        <RouterView />
      </main>
    </div>
  </UiProvider>
</template>

<style>
html, body, #app {
  height: 100%;
  margin: 0;
  overflow: hidden;
  font-family: var(--app-font-sans);
  background: #f5f7fa;
  color: #1f2937;
}
.app-container {
  display: flex;
  height: 100%;
  overflow: hidden;
}
.main-content {
  flex: 1;
  margin-left: 200px;
  height: 100%;
  overflow-x: hidden;
  overflow-y: auto;
  display: flex;
  flex-direction: column;
  transition: margin-left 0.2s ease;
}
.main-content-collapsed {
  margin-left: 60px;
}
@media (max-width: 640px) {
  .main-content,
  .main-content-collapsed {
    margin-left: 60px;
  }
}
</style>
