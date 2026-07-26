<script setup lang="ts">
import { watch } from 'vue'
import { ElCheckbox, ElCheckboxGroup, ElInput, ElInputNumber, ElOption, ElSelect, ElSwitch } from 'element-plus'
import type { AgentInfo } from '@/entities/agent'
import type { BuildPrecheck } from '@/features/services/create/api/serviceBuildPrecheckApi'
import type { ServiceCreateForm } from '@/features/services/config/model/serviceConfigForm'
import { BUILD_PLATFORM_OPTIONS } from '../model/serviceCreateWizard'
import ServiceBuildPrecheck from './ServiceBuildPrecheck.vue'
import { GitHubRepositoryPicker } from '@/features/github-app'

const props = defineProps<{
  form: ServiceCreateForm
  agents: AgentInfo[]
  disabled: boolean
  precheck: BuildPrecheck | null
  precheckState: 'idle' | 'running' | 'passed' | 'failed' | 'stale'
}>()

const emit = defineEmits<{ check: [] }>()

watch(
  () => props.form.multiPlatformBuildEnabled,
  (enabled) => {
    if (enabled && props.form.buildPlatforms.length === 0) {
      props.form.buildPlatforms = [...BUILD_PLATFORM_OPTIONS]
    }
    if (!enabled) props.form.branchTrackingEnabled = false
  },
)
</script>

<template>
  <section class="service-create-section">
    <div class="service-create-section__heading">
      <div>
        <p>STEP 2</p>
        <h2>镜像构建</h2>
      </div>
      <span>选择直接使用镜像，或从 Git 构建并推送</span>
    </div>

    <div class="service-build-toggle">
      <div>
        <strong>从 Git 仓库构建镜像</strong>
        <p>关闭后将直接使用镜像仓库中已有的镜像版本。</p>
      </div>
      <ElSwitch v-model="form.buildEnabled" :disabled="disabled" />
    </div>

    <div v-if="form.buildEnabled" class="service-create-field-grid service-create-field-grid--build">
      <label class="service-create-field">
        <span>构建 Agent <em>*</em></span>
        <ElSelect v-model="form.buildAgentId" filterable :disabled="disabled" placeholder="选择构建 Agent">
          <ElOption
            v-for="agent in agents"
            :key="agent.device_id"
            :label="agent.remark || agent.device_id"
            :value="agent.device_id"
          />
        </ElSelect>
      </label>
      <label class="service-create-field service-create-field--wide">
        <span>GitHub 仓库 <em>*</em></span>
        <GitHubRepositoryPicker
          v-model:installation-id="form.githubInstallationId"
          v-model:repository-id="form.githubRepositoryId"
          v-model:repository-full-name="form.githubRepositoryFullName"
          :disabled="disabled"
          @repository-selected="form.defaultGitBranch = $event.default_branch"
        />
      </label>
      <label class="service-create-field">
        <span>默认分支 / Tag <em>*</em></span>
        <ElInput v-model="form.defaultGitBranch" :disabled="disabled" placeholder="main" />
        <small>后续手动构建时默认带出。</small>
      </label>
      <label class="service-create-field">
        <span>Dockerfile 路径 <em>*</em></span>
        <ElInput v-model="form.dockerfilePath" :disabled="disabled" placeholder="Dockerfile" />
        <small>相对于 Git 仓库根目录。</small>
      </label>
      <label class="service-create-field">
        <span>构建上下文 <em>*</em></span>
        <ElInput v-model="form.buildContextDir" :disabled="disabled" placeholder="." />
        <small>相对于 Git 仓库根目录。</small>
      </label>
    </div>

    <div v-if="form.buildEnabled" class="service-build-settings">
      <div class="service-runtime-group__head">
        <div>
          <strong>构建设置</strong>
          <span>可选配置，不填写时使用默认值。</span>
        </div>
      </div>
      <div class="service-create-field-grid service-build-settings__grid">
        <label class="service-create-field service-build-settings__multi">
          <span>多平台构建</span>
          <ElSwitch v-model="form.multiPlatformBuildEnabled" :disabled="disabled" />
        </label>
        <label v-if="form.multiPlatformBuildEnabled" class="service-create-field service-build-settings__platforms">
          <span>构建平台 <em>*</em></span>
          <ElCheckboxGroup v-model="form.buildPlatforms" :disabled="disabled">
            <ElCheckbox value="linux/amd64">linux/amd64</ElCheckbox>
            <ElCheckbox value="linux/arm64">linux/arm64</ElCheckbox>
          </ElCheckboxGroup>
        </label>
        <label class="service-create-field service-build-settings__timeout">
          <span>最长构建时间</span>
          <ElInputNumber
            v-model="form.buildTimeoutMinutes"
            :min="1"
            :max="60"
            :step="1"
            :disabled="disabled"
          />
          <small>单位：分钟，范围 1-60。</small>
        </label>
      </div>
    </div>

    <ServiceBuildPrecheck
      v-if="form.buildEnabled"
      :precheck="precheck"
      :state="precheckState"
      :disabled="disabled"
      @check="emit('check')"
    />

    <div v-if="form.buildEnabled" class="service-build-settings">
      <div class="service-runtime-group__head">
        <div>
          <strong>production 自动部署</strong>
          <span>GitHub branch push 后自动构建并部署到 production。</span>
        </div>
        <ElSwitch v-model="form.branchTrackingEnabled" :disabled="disabled" />
      </div>
      <div v-if="form.branchTrackingEnabled" class="service-create-field-grid">
        <label class="service-create-field">
          <span>匹配方式</span>
          <ElSelect v-model="form.branchMatchOperator" :disabled="disabled">
            <ElOption label="is" value="is" />
            <ElOption label="is not" value="is_not" />
            <ElOption label="in" value="in" />
            <ElOption label="not in" value="not_in" />
          </ElSelect>
        </label>
        <label class="service-create-field">
          <span>分支 <em>*</em></span>
          <ElSelect
            v-model="form.branchMatchValues"
            multiple
            filterable
            allow-create
            default-first-option
            :multiple-limit="['is', 'is_not'].includes(form.branchMatchOperator) ? 1 : 0"
            :disabled="disabled"
            placeholder="输入分支名，例如 main"
          />
        </label>
      </div>
    </div>

    <div v-else class="service-build-disabled">
      <strong>直接使用仓库镜像</strong>
      <span>{{ form.imageRepositoryName || '请先在基础信息中选择镜像仓库' }}</span>
    </div>
  </section>
</template>
