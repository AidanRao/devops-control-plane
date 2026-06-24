<script setup lang="ts">
import { ref, computed } from 'vue'
import { useRouter, useRoute } from 'vue-router'
import { PieChartOutlined, AppstoreOutlined, RobotOutlined, MenuFoldOutlined, MenuUnfoldOutlined, ContainerOutlined } from '@ant-design/icons-vue'
import logoUrl from '/logo.png?url'

const router = useRouter()
const route = useRoute()
const collapsed = ref(false)

const emit = defineEmits<{
  (e: 'toggle', value: boolean): void
}>()

const handleToggle = () => {
  collapsed.value = !collapsed.value
  emit('toggle', collapsed.value)
}

const menuItems = [
  { name: 'overview', label: '概览', path: '/', icon: PieChartOutlined },
  { name: 'services', label: '服务', path: '/projects', icon: AppstoreOutlined },
  { name: 'agents', label: 'Agent', path: '/agents', icon: RobotOutlined },
  { name: 'image-registries', label: '镜像仓库', path: '/image-registries', icon: ContainerOutlined },
]

const activeItem = computed(() => {
  const path = route.path
  if (path.startsWith('/projects')) return 'services'
  if (path.startsWith('/agents')) return 'agents'
  if (path.startsWith('/image-registries')) return 'image-registries'
  return 'overview'
})

const isActive = (name: string) => activeItem.value === name
</script>

<template>
  <aside :class="['sidebar', { 'sidebar-collapsed': collapsed }]">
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
        <component :is="item.icon" class="sidebar-nav-item-icon" />
        <span class="sidebar-nav-item-label">{{ item.label }}</span>
      </router-link>
    </nav>
    <div class="sidebar-toggle" @click="handleToggle">
      <component :is="collapsed ? MenuUnfoldOutlined : MenuFoldOutlined" />
    </div>
  </aside>
</template>

<style scoped>
.sidebar {
  width: 200px;
  height: 100%;
  background: #ffffff;
  color: #64748b;
  display: flex;
  flex-direction: column;
  position: fixed;
  left: 0;
  top: 0;
  z-index: 100;
  border-right: 1px solid #e2e8f0;
  transition: width 0.2s ease;
}
.sidebar-collapsed {
  width: 60px;
}
.sidebar-header {
  padding: 20px 16px;
  display: flex;
  align-items: center;
  gap: 10px;
  border-bottom: 1px solid #e2e8f0;
  transition: padding 0.2s ease;
}
.sidebar-collapsed .sidebar-header {
  padding: 20px 8px;
  justify-content: center;
}
.sidebar-logo {
  width: 32px;
  height: 32px;
  flex-shrink: 0;
}
.sidebar-title {
  font-size: 15px;
  font-weight: 600;
  color: #1e293b;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.sidebar-collapsed .sidebar-title {
  display: none;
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
  color: #64748b;
  font-size: 14px;
  transition: all 0.2s;
}
.sidebar-collapsed .sidebar-nav-item {
  justify-content: center;
  padding: 10px 8px;
}
.sidebar-nav-item:hover {
  background: #f1f5f9;
  color: #334155;
}
.sidebar-nav-item-active,
.sidebar-nav-item-active:hover {
  background: #3b82f6;
  color: #ffffff;
}
.sidebar-nav-item-icon {
  font-size: 16px;
  flex-shrink: 0;
}
.sidebar-nav-item-label {
  font-weight: 500;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.sidebar-collapsed .sidebar-nav-item-label {
  display: none;
}
.sidebar-toggle {
  padding: 12px;
  display: flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
  color: #64748b;
  border-top: 1px solid #e2e8f0;
  transition: color 0.2s;
}
.sidebar-toggle:hover {
  color: #334155;
  background: #f1f5f9;
}
@media (max-width: 640px) {
  .sidebar {
    width: 60px;
  }
  .sidebar-header {
    padding: 20px 8px;
    justify-content: center;
  }
  .sidebar-title,
  .sidebar-nav-item-label,
  .sidebar-toggle {
    display: none;
  }
  .sidebar-nav-item {
    justify-content: center;
    padding: 10px 8px;
  }
}
</style>
