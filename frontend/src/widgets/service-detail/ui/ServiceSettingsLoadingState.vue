<script setup lang="ts">
import { ElButton } from 'element-plus'
import { ArrowLeft, ChevronRight, Layers3, Plus } from 'lucide-vue-next'
import SettingsCard from '@/features/services/config/ui/SettingsCard.vue'
import { UiSkeleton } from '@/shared/ui'

defineProps<{
  module: 'general' | 'environments' | 'network' | 'health-check' | 'build-and-deployment'
  environmentName: string
  environmentDetail: boolean
}>()

const generalFields = [
  { label: '服务名称', width: '112px' },
  { label: '镜像仓库', width: '72%' },
  { label: '基础容器名', width: '126px' },
]

const healthFields = [
  { label: '检查端口', width: '56px' },
  { label: '检查路径', width: '92px' },
  { label: '超时时间', width: '64px' },
  { label: '检查间隔', width: '64px' },
  { label: '重试次数', width: '48px' },
]
</script>

<template>
  <section v-if="module === 'general'" class="settings-loading-state">
    <header class="settings-loading-heading">
      <div><h3>General</h3><p>服务名称、镜像仓库与基础容器名</p></div>
    </header>
    <SettingsCard
      title="基本信息"
      description="用于识别服务、指定镜像仓库并设置当前环境容器基础名。"
      footer-text="服务基础信息"
      :editable="false"
    >
      <div class="settings-loading-fields settings-loading-fields--three">
        <div v-for="field in generalFields" :key="field.label" class="settings-loading-field">
          <span>{{ field.label }}</span>
          <div><UiSkeleton :width="field.width" /></div>
        </div>
      </div>
    </SettingsCard>
  </section>

  <section v-else-if="module === 'environments'" class="settings-loading-state">
    <template v-if="!environmentDetail">
      <header class="settings-loading-heading">
        <div><h3>Environments</h3><p>环境用于隔离服务在不同部署阶段的运行配置。</p></div>
        <ElButton disabled><Plus :size="15" />Create Environment</ElButton>
      </header>
      <div class="settings-loading-environments">
        <div class="settings-loading-environment-row settings-loading-environment-head">
          <span>Name</span><span>Running Machine</span><span>Container</span><span />
        </div>
        <div v-for="row in 3" :key="row" class="settings-loading-environment-row">
          <UiSkeleton :width="row === 1 ? '92px' : '76px'" height="24px" />
          <UiSkeleton :width="row === 1 ? '148px' : '116px'" />
          <UiSkeleton :width="row === 1 ? '172px' : '142px'" />
          <ChevronRight :size="17" />
        </div>
      </div>
    </template>
    <template v-else>
      <div class="settings-loading-toolbar">
        <span><ArrowLeft :size="16" />All Environments</span><span>/</span>
        <UiSkeleton width="148px" height="32px" />
      </div>
      <header class="settings-loading-heading">
        <div>
          <h3 v-if="environmentName">{{ environmentName }}</h3>
          <UiSkeleton v-else width="128px" height="24px" />
          <p>当前服务在该环境中的运行配置。</p>
        </div>
      </header>
      <SettingsCard
        title="Machine"
        description="配置服务在当前环境运行的目标机器与资源限制。"
        footer-text="仅影响当前选中的服务环境"
        :editable="false"
      >
        <div class="settings-loading-fields settings-loading-fields--two">
          <div class="settings-loading-field settings-loading-field--wide"><span>运行机器</span><div><UiSkeleton width="160px" /></div></div>
          <div class="settings-loading-field"><span>最大内存（MB）</span><div><UiSkeleton width="72px" /></div></div>
          <div class="settings-loading-field"><span>最大 CPU</span><div><UiSkeleton width="56px" /></div></div>
          <div class="settings-loading-field"><span>重启策略</span><div><UiSkeleton width="112px" /></div></div>
        </div>
      </SettingsCard>
      <SettingsCard
        title="Branch Tracking"
        description="Configure which Git branches automatically deploy to this environment."
        footer-text="GitHub branch push events trigger an image build and deployment"
        :editable="false"
      >
        <div class="settings-loading-rule"><UiSkeleton width="112px" /><UiSkeleton width="180px" /></div>
      </SettingsCard>
    </template>
  </section>

  <section v-else-if="module === 'network'" class="settings-loading-state">
    <header class="settings-loading-heading">
      <div><h3>Network</h3><p>选择服务需要加入的逻辑网络。配置一次后，会自动应用到当前及未来的所有环境。</p></div>
      <UiSkeleton width="76px" height="28px" />
    </header>
    <div class="settings-loading-scope">
      <span><Layers3 :size="17" /></span>
      <div><strong>所有环境</strong><small>production、dev 以及之后创建的环境都会自动加入对应的网络实例。</small></div>
    </div>
    <SettingsCard
      title="服务网络"
      description="选择服务需要加入的项目逻辑网络。系统会在部署时自动使用当前环境对应的 Docker 网络。"
      footer-text="保存后自动应用到服务的所有环境，并在下次部署时生效"
      :editable="false"
    >
      <div class="settings-loading-network-list">
        <div v-for="row in 2" :key="row"><span /><div><UiSkeleton :width="row === 1 ? '128px' : '96px'" /><small>逻辑网络 · 所有环境自动生效</small></div><UiSkeleton width="62px" height="22px" /></div>
      </div>
    </SettingsCard>
  </section>

  <section v-else-if="module === 'health-check'" class="settings-loading-state">
    <header class="settings-loading-heading">
      <div><h3>Health Check</h3><p>配置服务级容器可用性检测</p></div>
    </header>
    <SettingsCard
      title="健康检查"
      description="定期检查服务是否可用；检查失败时，发布流程会等待或报告异常。"
      footer-text="设置容器内的 HTTP 健康检查"
      :editable="false"
    >
      <div class="settings-loading-fields settings-loading-fields--three">
        <div v-for="field in healthFields" :key="field.label" class="settings-loading-field">
          <span>{{ field.label }}</span><div><UiSkeleton :width="field.width" /></div>
        </div>
      </div>
    </SettingsCard>
  </section>

  <section v-else class="settings-loading-state">
    <header class="settings-loading-heading">
      <div><h3>Build and Deployment</h3><p>构建和部署相关设置</p></div>
    </header>
    <SettingsCard
      title="镜像构建"
      description="启用后，服务可以通过 Git 仓库自动构建镜像。"
      footer-text="构建配置可以在启用前预先完成"
      :editable="false"
    >
      <div class="settings-loading-toggle"><span>构建状态</span><UiSkeleton width="72px" height="24px" /></div>
    </SettingsCard>
  </section>
</template>

<style scoped>
.settings-loading-state { display: flex; flex-direction: column; gap: 20px; }
.settings-loading-heading { display: flex; align-items: center; justify-content: space-between; gap: 16px; padding: 2px 0 4px; }
.settings-loading-heading h3 { margin: 0; color: #18181b; font-size: 20px; font-weight: 600; letter-spacing: -.02em; }
.settings-loading-heading p { margin: 6px 0 0; color: #71717a; font-size: 13px; line-height: 1.5; }
.settings-loading-fields { display: grid; gap: 16px; }
.settings-loading-fields--three { grid-template-columns: repeat(3, minmax(0, 1fr)); }
.settings-loading-fields--two { grid-template-columns: repeat(2, minmax(0, 1fr)); }
.settings-loading-field { display: flex; min-width: 0; flex-direction: column; gap: 6px; }
.settings-loading-field--wide { grid-column: 1 / -1; }
.settings-loading-field > span { color: #52525b; font-size: 12px; font-weight: 500; }
.settings-loading-field > div { display: flex; min-height: 38px; align-items: center; box-sizing: border-box; padding: 9px 11px; background: #fff; border: 1px solid #e4e4e7; border-radius: 8px; }
.settings-loading-environments { overflow: hidden; background: #fff; border: 1px solid #e4e4e7; border-radius: 10px; }
.settings-loading-environment-row { display: grid; min-height: 62px; grid-template-columns: minmax(170px, 1fr) minmax(160px, .8fr) minmax(190px, 1fr) 20px; gap: 18px; align-items: center; padding: 0 18px; border-bottom: 1px solid #eeeeef; }
.settings-loading-environment-row:last-child { border-bottom: 0; }
.settings-loading-environment-head { min-height: 38px; color: #71717a; font-size: 12px; font-weight: 500; background: #fafafa; }
.settings-loading-environment-row svg { color: #a1a1aa; }
.settings-loading-toolbar { display: flex; min-height: 36px; align-items: center; gap: 10px; color: #52525b; font-size: 13px; }
.settings-loading-toolbar > span:first-child { display: inline-flex; align-items: center; gap: 6px; }
.settings-loading-rule { display: flex; min-height: 48px; align-items: center; gap: 12px; padding: 0 14px; border: 1px solid #e4e4e7; border-radius: 8px; }
.settings-loading-scope { display: flex; align-items: center; gap: 12px; padding: 13px 15px; color: #1e3a8a; background: linear-gradient(135deg, #eff6ff, #f8fbff); border: 1px solid #dbeafe; border-radius: 10px; }
.settings-loading-scope > span { display: grid; width: 36px; height: 36px; color: #2563eb; background: #fff; border: 1px solid #bfdbfe; border-radius: 9px; place-items: center; }
.settings-loading-scope > div { display: flex; flex-direction: column; gap: 3px; }
.settings-loading-scope strong { font-size: 13px; }
.settings-loading-scope small { color: #64748b; font-size: 11px; }
.settings-loading-network-list { overflow: hidden; border: 1px solid #e4e4e7; border-radius: 10px; }
.settings-loading-network-list > div { display: grid; min-height: 66px; grid-template-columns: 36px minmax(0, 1fr) auto; gap: 12px; align-items: center; padding: 0 14px; }
.settings-loading-network-list > div + div { border-top: 1px solid #eeeeef; }
.settings-loading-network-list > div > span { width: 36px; height: 36px; background: #eff6ff; border: 1px solid #dbeafe; border-radius: 9px; }
.settings-loading-network-list > div > div { display: grid; gap: 5px; }
.settings-loading-network-list small { color: #a1a1aa; font-size: 10px; }
.settings-loading-toggle { display: flex; min-height: 38px; align-items: center; gap: 14px; color: #52525b; font-size: 12px; }
@media (max-width: 720px) {
  .settings-loading-fields--three,
  .settings-loading-fields--two { grid-template-columns: 1fr; }
  .settings-loading-environment-head { display: none; }
  .settings-loading-environment-row { grid-template-columns: minmax(0, 1fr) 20px; }
  .settings-loading-environment-row > :nth-child(2),
  .settings-loading-environment-row > :nth-child(3) { display: none; }
  .settings-loading-heading { align-items: stretch; flex-direction: column; }
}
</style>
