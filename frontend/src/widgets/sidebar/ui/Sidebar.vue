<script setup lang="ts">
import { ref, computed } from 'vue'
import { useRoute } from 'vue-router'
import {
  PieChartOutlined,
  AppstoreOutlined,
  RobotOutlined,
  MenuFoldOutlined,
  MenuUnfoldOutlined,
} from '@ant-design/icons-vue'
import { Activity, BookOpen, Layers } from 'lucide-vue-next'
import logoUrl from '/logo.png?url'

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
  { name: 'agents', label: 'Machines', path: '/agents', icon: RobotOutlined },
  { name: 'image-registries', label: '镜像仓库', path: '/image-registries', icon: Layers },
  { name: 'system-monitor', label: '系统监控', path: '/system-monitor', icon: Activity },
]

const activeItem = computed(() => {
  const path = route.path

  if (path.startsWith('/projects')) return 'services'
  if (path.startsWith('/agents')) return 'agents'
  if (path.startsWith('/image-registries')) return 'image-registries'
  if (path.startsWith('/system-monitor')) return 'system-monitor'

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

      <a href="/docs/" class="sidebar-nav-item" aria-label="文档">
        <BookOpen class="sidebar-nav-item-icon" />
        <span class="sidebar-nav-item-label">文档</span>
      </a>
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
  overflow-x: hidden;

  transition: width 0.2s ease;
}

.sidebar-collapsed {
  width: 60px;
}

.sidebar-header {
  height: var(--app-shell-header-height);
  box-sizing: border-box;
  padding: 20px 16px;

  display: flex;
  align-items: center;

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
  display: block;
}

.sidebar-title {
  margin-left: 10px;

  font-size: 15px;
  font-weight: 600;
  color: #1e293b;

  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;

  max-width: 130px;
  opacity: 1;

  transition:
    max-width 0.2s ease,
    opacity 0.15s ease,
    margin-left 0.2s ease;
}

.sidebar-collapsed .sidebar-title {
  max-width: 0;
  opacity: 0;
  margin-left: 0;
}

.sidebar-nav {
  flex: 1;
  padding: 12px 8px;
}

.sidebar-nav-item {
  height: 40px;
  box-sizing: border-box;

  display: flex;
  align-items: center;

  padding: 0 12px;
  margin-bottom: 4px;
  border-radius: 8px;

  text-decoration: none;
  color: #64748b;
  font-size: 14px;
  line-height: 1;

  transition:
    background 0.2s,
    color 0.2s,
    padding 0.2s ease;
}

.sidebar-collapsed .sidebar-nav-item {
  justify-content: center;
  padding: 0 8px;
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
  width: 18px;
  height: 18px;
  min-width: 18px;

  display: inline-flex;
  align-items: center;
  justify-content: center;

  font-size: 16px;
  line-height: 1;
  flex-shrink: 0;
}

.sidebar-nav-item-label {
  margin-left: 10px;

  font-weight: 500;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;

  max-width: 120px;
  opacity: 1;

  transition:
    max-width 0.2s ease,
    opacity 0.15s ease,
    margin-left 0.2s ease;
}

.sidebar-collapsed .sidebar-nav-item-label {
  max-width: 0;
  opacity: 0;
  margin-left: 0;
}

.sidebar-toggle {
  height: 48px;
  box-sizing: border-box;
  padding: 12px;

  display: flex;
  align-items: center;
  justify-content: center;

  cursor: pointer;
  color: #64748b;
  border-top: 1px solid #e2e8f0;

  transition:
    color 0.2s,
    background 0.2s;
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
  .sidebar-nav-item-label {
    max-width: 0;
    opacity: 0;
    margin-left: 0;
  }

  .sidebar-nav-item {
    justify-content: center;
    padding: 0 8px;
  }

  .sidebar-toggle {
    display: none;
  }
}
</style>
