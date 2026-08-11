<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRoute } from 'vue-router'
import {
  PieChartOutlined,
  AppstoreOutlined,
  RobotOutlined,
  MenuFoldOutlined,
  MenuUnfoldOutlined,
} from '@ant-design/icons-vue'
import { Activity, BookOpen, Layers, LogOut, Settings } from 'lucide-vue-next'
import {
  clearCurrentUserSession,
  fetchCurrentUser,
  fetchSsoLogoutConfiguration,
  type CurrentUser,
} from '@/entities/user'
import { UiPopover } from '@/shared/ui'
import logoUrl from '/logo.png?url'

const route = useRoute()
const collapsed = ref(false)
const currentUser = ref<CurrentUser | null>(null)
const accountPopoverOpen = ref(false)
const logoutPending = ref(false)

const emit = defineEmits<{
  (e: 'toggle', value: boolean): void
}>()

const handleToggle = () => {
  collapsed.value = !collapsed.value
  emit('toggle', collapsed.value)
}

onMounted(async () => {
  try {
    currentUser.value = await fetchCurrentUser()
  } catch {
    currentUser.value = null
  }
})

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

const userDisplayName = computed(() => {
  const user = currentUser.value
  return user?.username || user?.email || user?.sso_user_id || ''
})

const userInitial = computed(() => userDisplayName.value.trim().slice(0, 1).toUpperCase() || '?')

function withQuery(url: string, params: Record<string, string>) {
  const parsed = new URL(url, window.location.href)
  Object.entries(params).forEach(([key, value]) => parsed.searchParams.set(key, value))
  return parsed.toString()
}

async function handleLogout() {
  if (logoutPending.value) return

  logoutPending.value = true
  accountPopoverOpen.value = false

  try {
    await clearCurrentUserSession()
    const configuration = await fetchSsoLogoutConfiguration()

    if (!configuration.logout_url) {
      window.location.assign('/')
      return
    }

    const form = document.createElement('form')
    form.method = 'POST'
    form.action = withQuery(
      configuration.logout_url,
      configuration.redirect_url ? { redirect: configuration.redirect_url } : {},
    )
    form.style.display = 'none'
    document.body.appendChild(form)
    form.submit()
  } catch {
    window.location.assign('/')
  } finally {
    logoutPending.value = false
  }
}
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

    <div class="sidebar-footer">
      <UiPopover
        v-if="currentUser"
        v-model:open="accountPopoverOpen"
        content-class="sidebar-account-popover"
        side="top"
        align="start"
        :side-offset="10"
        :collision-padding="12"
        :show-arrow="false"
      >
        <template #trigger>
          <button
            type="button"
            class="sidebar-user"
            :aria-label="`打开 ${userDisplayName} 的账户菜单`"
          >
            <span class="sidebar-user-avatar">
              <span
                v-if="!currentUser.avatar_url"
                class="sidebar-user-avatar-fallback"
                aria-hidden="true"
              >
                {{ userInitial }}
              </span>
              <img v-else :src="currentUser.avatar_url" :alt="`${userDisplayName}的头像`" />
            </span>
            <span v-if="!collapsed" class="sidebar-user-details">
              <strong>{{ userDisplayName }}</strong>
              <small>{{ currentUser.email || '未提供邮箱' }}</small>
            </span>
          </button>
        </template>

        <div class="sidebar-account-popover__header">
          <div class="sidebar-account-popover__identity">
            <strong :title="userDisplayName">{{ userDisplayName }}</strong>
            <small :title="currentUser.email || '未提供邮箱'">
              {{ currentUser.email || '未提供邮箱' }}
            </small>
          </div>
          <button
            type="button"
            class="sidebar-account-popover__settings"
            aria-label="用户信息设置暂未开放"
            title="用户信息设置暂未开放"
            disabled
          >
            <Settings :size="19" />
          </button>
        </div>

        <div class="sidebar-account-popover__actions">
          <a href="/docs/" class="sidebar-account-popover__action" @click="accountPopoverOpen = false">
            <span>文档</span>
            <BookOpen :size="18" />
          </a>
          <button
            type="button"
            class="sidebar-account-popover__action"
            :disabled="logoutPending"
            @click="handleLogout"
          >
            <span>{{ logoutPending ? '正在退出…' : '退出登录' }}</span>
            <LogOut :size="18" />
          </button>
        </div>
      </UiPopover>

      <button
        type="button"
        class="sidebar-toggle"
        :aria-label="collapsed ? '展开侧边栏' : '收起侧边栏'"
        @click="handleToggle"
      >
        <component :is="collapsed ? MenuUnfoldOutlined : MenuFoldOutlined" />
      </button>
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
  background: #eef2f7;
  color: #0f172a;
}

.sidebar-nav-item-active .sidebar-nav-item-icon {
  color: #2563eb;
}

.sidebar-nav-item-active .sidebar-nav-item-label {
  font-weight: 700;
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

.sidebar-footer {
  flex-shrink: 0;
  border-top: 1px solid #e2e8f0;
}

.sidebar-user {
  width: 100%;
  min-width: 0;
  padding: 12px 12px 8px;
  display: flex;
  align-items: center;
  gap: 10px;
  color: inherit;
  text-align: left;
  border: 0;
  background: transparent;
  cursor: pointer;
  transition:
    padding 0.2s ease,
    gap 0.2s ease,
    background 0.2s ease;
}

.sidebar-user:hover,
.sidebar-user[data-state='open'] {
  background: #f8fafc;
}

.sidebar-user:focus-visible {
  outline: 2px solid #93c5fd;
  outline-offset: -2px;
}

.sidebar-collapsed .sidebar-user {
  padding: 12px 0 8px;
  justify-content: center;
  gap: 0;
}

.sidebar-user-avatar,
.sidebar-user-avatar img,
.sidebar-user-avatar-fallback {
  width: 36px;
  height: 36px;
  border-radius: 50%;
}

.sidebar-user-avatar {
  position: relative;
  flex: 0 0 36px;
  overflow: hidden;
  background: #e2e8f0;
}

.sidebar-user-avatar img {
  display: block;
  object-fit: cover;
}

.sidebar-user-avatar-fallback {
  display: grid;
  place-items: center;
  color: #475569;
  font-size: 13px;
  font-weight: 600;
}

.sidebar-user-details {
  min-width: 0;
  max-width: 128px;
  display: flex;
  flex: 1;
  flex-direction: column;
  gap: 3px;
  overflow: hidden;
  opacity: 1;
  transition:
    max-width 0.2s ease,
    opacity 0.15s ease;
}

.sidebar-user-details strong,
.sidebar-user-details small {
  display: block;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.sidebar-user-details strong {
  color: #1e293b;
  font-size: 13px;
  font-weight: 600;
}

.sidebar-user-details small {
  color: #94a3b8;
  font-size: 11px;
}

.sidebar-collapsed .sidebar-user-details {
  max-width: 0;
  opacity: 0;
}

.sidebar-toggle {
  width: 100%;
  height: 48px;
  box-sizing: border-box;
  padding: 12px;

  display: flex;
  align-items: center;
  justify-content: center;

  cursor: pointer;
  color: #64748b;
  border: 0;
  border-top: 1px solid #f1f5f9;
  background: transparent;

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
  .sidebar-nav-item-label,
  .sidebar-user-details {
    max-width: 0;
    opacity: 0;
    margin-left: 0;
  }

  .sidebar-nav-item {
    justify-content: center;
    padding: 0 8px;
  }

  .sidebar-user {
    padding: 12px 0 8px;
    justify-content: center;
    gap: 0;
  }

  .sidebar-toggle {
    display: none;
  }
}
</style>

<style>
.sidebar-account-popover.ui-popover-content {
  width: 272px;
  padding: 0;
  overflow: hidden;
  border-radius: 12px;
}

.sidebar-account-popover__header {
  min-width: 0;
  padding: 16px;
  display: flex;
  align-items: center;
  gap: 12px;
}

.sidebar-account-popover__identity {
  min-width: 0;
  flex: 1;
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.sidebar-account-popover__identity strong,
.sidebar-account-popover__identity small {
  display: block;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.sidebar-account-popover__identity strong {
  color: #18181b;
  font-size: 15px;
  line-height: 20px;
  font-weight: 600;
}

.sidebar-account-popover__identity small {
  color: #71717a;
  font-size: 13px;
  line-height: 18px;
}

.sidebar-account-popover__settings {
  width: 32px;
  height: 32px;
  padding: 0;
  display: inline-flex;
  flex: 0 0 32px;
  align-items: center;
  justify-content: center;
  color: #a1a1aa;
  border: 0;
  border-radius: 7px;
  background: transparent;
  cursor: not-allowed;
}

.sidebar-account-popover__actions {
  padding: 6px;
  border-top: 1px solid #e4e4e7;
}

.sidebar-account-popover__action {
  width: 100%;
  height: 40px;
  box-sizing: border-box;
  padding: 0 10px;
  display: flex;
  align-items: center;
  justify-content: space-between;
  color: #3f3f46;
  font: inherit;
  font-size: 14px;
  line-height: 20px;
  text-decoration: none;
  border: 0;
  border-radius: 7px;
  background: transparent;
  cursor: pointer;
  transition:
    color 0.15s ease,
    background 0.15s ease;
}

.sidebar-account-popover__action:hover {
  color: #18181b;
  background: #f4f4f5;
}

.sidebar-account-popover__action:focus-visible {
  outline: 2px solid #93c5fd;
  outline-offset: -2px;
}

.sidebar-account-popover__action:disabled {
  color: #a1a1aa;
  cursor: wait;
}
</style>
