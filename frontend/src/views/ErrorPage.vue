<script setup lang="ts">
import { computed } from 'vue'
import { useRoute } from 'vue-router'
import { ElButton, ElIcon } from 'element-plus'
import { HomeFilled, RefreshRight, SwitchButton, WarningFilled } from '@element-plus/icons-vue'

type ErrorCode =
  | 'sso_access_denied'
  | 'sso_invalid_state'
  | 'sso_missing_code'
  | 'sso_exchange_failed'
  | 'sso_config_error'

interface ErrorDefinition {
  status: string
  title: string
  description: string
  primaryAction: 'switch-account' | 'retry-login'
}

const route = useRoute()

const errorCatalog: Record<ErrorCode, ErrorDefinition> = {
  sso_access_denied: {
    status: '403',
    title: '当前账号没有访问权限',
    description: '你已经通过 SSO 登录，但该账号尚未被允许访问 DevOps Control Plane。',
    primaryAction: 'switch-account',
  },
  sso_invalid_state: {
    status: '400',
    title: '登录状态已失效',
    description: '本次 SSO 登录校验未通过，请重新发起登录。',
    primaryAction: 'retry-login',
  },
  sso_missing_code: {
    status: '400',
    title: '登录回调不完整',
    description: 'SSO 回调缺少授权码，请重新登录。',
    primaryAction: 'retry-login',
  },
  sso_exchange_failed: {
    status: '502',
    title: '登录信息获取失败',
    description: '无法从 SSO 获取有效登录信息，请稍后重试。',
    primaryAction: 'retry-login',
  },
  sso_config_error: {
    status: '503',
    title: '登录服务暂不可用',
    description: '当前登录服务配置不可用，请稍后重试。',
    primaryAction: 'retry-login',
  },
}

const code = computed(() => {
  const raw = String(route.query.code || '')
  return raw in errorCatalog ? (raw as ErrorCode) : null
})

const error = computed<ErrorDefinition>(() => {
  if (code.value) {
    return errorCatalog[code.value]
  }
  return {
    status: String(route.query.status || '500'),
    title: '发生未知错误',
    description: '当前请求没有可识别的错误码，请重新尝试。',
    primaryAction: 'retry-login',
  }
})

const accountName = computed(() => {
  return stringQuery('username') || stringQuery('email') || stringQuery('user_id')
})

const details = computed(() => {
  return [
    { label: '错误码', value: code.value || 'unknown' },
    { label: '用户 ID', value: stringQuery('user_id') },
    { label: '邮箱', value: stringQuery('email') },
  ].filter((item) => item.value)
})

function stringQuery(key: string) {
  const value = route.query[key]
  return typeof value === 'string' ? value : ''
}

async function submitSsoLogout() {
  let logoutUrl = ''
  let redirectUrl = ''

  try {
    await fetch('/auth/sso/logout', {
      method: 'POST',
      credentials: 'same-origin',
    })

    const response = await fetch('/api/auth/sso-logout', {
      credentials: 'same-origin',
    })
    const data = await response.json()
    logoutUrl = data?.logout_url || ''
    redirectUrl = data?.redirect_url || ''
  } catch {
    logoutUrl = ''
    redirectUrl = ''
  }

  if (!logoutUrl) {
    window.location.assign('/ui/')
    return
  }

  const form = document.createElement('form')
  form.method = 'POST'
  form.action = withQuery(logoutUrl, redirectUrl ? { redirect: redirectUrl } : {})
  form.style.display = 'none'

  document.body.appendChild(form)
  form.submit()
}

function withQuery(url: string, params: Record<string, string>) {
  const parsed = new URL(url, window.location.href)
  Object.entries(params).forEach(([key, value]) => {
    parsed.searchParams.set(key, value)
  })
  return parsed.toString()
}

function retryLogin() {
  window.location.assign('/auth/sso/login?next=/ui/')
}

function runPrimaryAction() {
  if (error.value.primaryAction === 'switch-account') {
    submitSsoLogout()
    return
  }
  retryLogin()
}
</script>

<template>
  <main class="error-page">
    <section class="panel" aria-labelledby="error-title">
      <div class="status-badge">
        <el-icon :size="16">
          <WarningFilled />
        </el-icon>
        <span>{{ error.status }} ERROR</span>
      </div>

      <h1 id="error-title">{{ error.title }}</h1>
      <p>{{ error.description }}</p>

      <div v-if="accountName || details.length" class="context-panel">
        <div v-if="accountName" class="account-row">
          <div class="avatar" aria-hidden="true">
            {{ accountName.slice(0, 1).toUpperCase() }}
          </div>
          <div class="account-copy">
            <div class="summary-label">当前登录账号</div>
            <div class="summary-name">{{ accountName }}</div>
          </div>
        </div>

        <dl v-if="details.length" class="details">
          <template v-for="item in details" :key="item.label">
            <dt>{{ item.label }}</dt>
            <dd>{{ item.value }}</dd>
          </template>
        </dl>
      </div>

      <div class="actions">
        <el-button
          type="primary"
          :icon="error.primaryAction === 'switch-account' ? SwitchButton : RefreshRight"
          @click="runPrimaryAction"
        >
          {{ error.primaryAction === 'switch-account' ? '切换账号登录' : '重新登录' }}
        </el-button>
        <RouterLink to="/" class="home-link">
          <el-button :icon="HomeFilled">返回控制台</el-button>
        </RouterLink>
      </div>
    </section>
  </main>
</template>

<style scoped>
.error-page {
  min-height: 100%;
  display: grid;
  place-items: center;
  padding: 32px 18px;
  box-sizing: border-box;
}

.panel {
  width: min(100%, 560px);
  padding: 34px;
  border: 1px solid #d9e2ef;
  border-radius: 8px;
  background: #ffffff;
  box-shadow: 0 18px 48px rgba(15, 23, 42, 0.08);
}

.status-badge {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  min-height: 32px;
  padding: 6px 10px;
  border-radius: 999px;
  background: #fff1f0;
  color: #b42318;
  font-size: 13px;
  font-weight: 700;
  letter-spacing: 0;
}

h1 {
  margin: 22px 0 10px;
  color: #162033;
  font-size: 32px;
  line-height: 1.18;
  letter-spacing: 0;
}

p {
  margin: 0;
  color: #64748b;
  font-size: 15px;
  line-height: 1.7;
}

.context-panel {
  margin: 24px 0;
  padding: 18px;
  border: 1px solid #d9e2ef;
  border-radius: 8px;
  background: #fbfdff;
}

.account-row {
  display: flex;
  align-items: center;
  gap: 14px;
}

.avatar {
  width: 44px;
  height: 44px;
  flex: 0 0 44px;
  display: grid;
  place-items: center;
  border-radius: 50%;
  background: #e8eef8;
  color: #1d4ed8;
  font-size: 18px;
  font-weight: 700;
}

.account-copy {
  min-width: 0;
}

.summary-label {
  margin-bottom: 4px;
  color: #64748b;
  font-size: 13px;
}

.summary-name {
  color: #162033;
  font-size: 17px;
  font-weight: 650;
  word-break: break-word;
}

.details {
  margin: 16px 0 0;
  display: grid;
  grid-template-columns: 72px minmax(0, 1fr);
  gap: 8px 16px;
  padding-top: 16px;
  border-top: 1px solid #e5edf6;
}

.account-row + .details {
  margin-top: 16px;
}

dt {
  color: #64748b;
  font-size: 13px;
}

dd {
  margin: 0;
  min-width: 0;
  color: #334155;
  font-size: 14px;
  word-break: break-word;
}

.actions {
  display: flex;
  flex-wrap: wrap;
  gap: 12px;
  align-items: center;
}

.home-link {
  text-decoration: none;
}

@media (max-width: 520px) {
  .panel {
    padding: 26px 22px;
  }

  h1 {
    font-size: 27px;
  }

  .context-panel {
    padding: 16px;
  }

  .account-row {
    align-items: flex-start;
  }

  .details {
    grid-template-columns: 1fr;
    gap: 6px;
  }

  dd + dt {
    margin-top: 8px;
  }

  .actions,
  .actions :deep(.el-button),
  .home-link {
    width: 100%;
  }
}
</style>
