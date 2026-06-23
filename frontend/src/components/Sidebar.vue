<script setup lang="ts">
import { computed } from 'vue'
import { useRouter, useRoute } from 'vue-router'
import logoUrl from '/logo.png?url'

const router = useRouter()
const route = useRoute()

const menuItems = [
  { name: 'overview', label: '概览', path: '/' },
  { name: 'services', label: '服务', path: '/projects' },
  { name: 'agents', label: 'Agent', path: '/agents' },
]

const activeItem = computed(() => {
  const path = route.path
  if (path.startsWith('/projects')) return 'services'
  if (path.startsWith('/agents')) return 'agents'
  return 'overview'
})

const isActive = (name: string) => activeItem.value === name
</script>

<template>
  <aside class="sidebar">
    <div class="sidebar-header">
      <img :src="logoUrl" alt="logo" class="sidebar-logo" />
      <span class="sidebar-title">DevOps 控制台</span>
    </div>
    <nav class="sidebar-nav">
      <router-link
        v-for="item in menuItems"
        :key="item.name"
        :to="item.path"
        :class="['sidebar-nav-item', { 'sidebar-nav-item-active': isActive(item.name) }]"
      >
        <span class="sidebar-nav-item-icon">{{ item.name === 'overview' ? '📊' : item.name === 'services' ? '⚙️' : '🤖' }}</span>
        <span class="sidebar-nav-item-label">{{ item.label }}</span>
      </router-link>
    </nav>
  </aside>
</template>

<style scoped>
.sidebar {
  width: 200px;
  height: 100%;
  background: #1e293b;
  color: #94a3b8;
  display: flex;
  flex-direction: column;
  position: fixed;
  left: 0;
  top: 0;
  z-index: 100;
}
.sidebar-header {
  padding: 20px 16px;
  display: flex;
  align-items: center;
  gap: 10px;
  border-bottom: 1px solid #334155;
}
.sidebar-logo {
  width: 32px;
  height: 32px;
}
.sidebar-title {
  font-size: 15px;
  font-weight: 600;
  color: #f1f5f9;
}
.sidebar-nav {
  flex: 1;
  padding: 12px 8px;
}
.sidebar-nav-item {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 10px 12px;
  border-radius: 8px;
  text-decoration: none;
  color: #94a3b8;
  font-size: 14px;
  transition: all 0.2s;
}
.sidebar-nav-item:hover {
  background: #334155;
  color: #f1f5f9;
}
.sidebar-nav-item-active {
  background: #3b82f6;
  color: #ffffff;
}
.sidebar-nav-item-icon {
  font-size: 16px;
}
.sidebar-nav-item-label {
  font-weight: 500;
}
</style>
