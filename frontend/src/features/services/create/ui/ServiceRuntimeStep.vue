<script setup lang="ts">
import { Delete, Plus } from '@element-plus/icons-vue'
import {
  ElButton,
  ElInput,
  ElInputNumber,
  ElOption,
  ElSelect,
} from 'element-plus'
import type { ProjectNetwork } from '@/entities/project-network'
import type { ProjectEnvironment } from '@/entities/project'
import type { ServiceConfigForm } from '@/features/services/config/model/serviceConfigForm'

defineProps<{
  form: ServiceConfigForm
  networks: ProjectNetwork[]
  projectEnvironments: ProjectEnvironment[]
  disabled: boolean
}>()
const emit = defineEmits<{
  addPort: []
  removePort: [id: number]
  addEnv: []
  removeEnv: [id: number]
  addVolume: []
  removeVolume: [id: number]
}>()
</script>

<template>
  <section class="service-create-section">
    <div class="service-create-section__heading">
      <div>
        <p>STEP 3</p>
        <h2>运行配置</h2>
      </div>
      <span>配置容器网络、数据和健康检查</span>
    </div>

    <div class="service-runtime-group">
      <div class="service-runtime-group__head">
        <div><strong>服务环境</strong><span>选择这个服务要启用的项目环境</span></div>
      </div>
      <div class="service-create-field-grid">
        <label class="service-create-field service-create-field--wide">
          <span>启用环境</span>
          <ElSelect
            v-model="form.enabledEnvironmentNames"
            multiple
            collapse-tags
            collapse-tags-tooltip
            :disabled="disabled"
            placeholder="选择服务使用的环境"
          >
            <ElOption
              v-for="environment in projectEnvironments"
              :key="environment.name"
              :label="environment.is_default ? `${environment.name}（默认）` : environment.name"
              :value="environment.name"
            />
          </ElSelect>
          <small>未启用的环境不会出现在服务概览、发布和运行环境选择中</small>
        </label>
      </div>
    </div>

    <div class="service-runtime-group">
      <div class="service-runtime-group__head">
        <div><strong>端口映射</strong><span>主机端口映射到容器端口</span></div>
        <ElButton :icon="Plus" size="small" :disabled="disabled" @click="emit('addPort')">添加</ElButton>
      </div>
      <div class="service-entry-table">
        <div class="service-entry-header service-entry-grid--ports">
          <span>主机端口</span><span>容器端口</span><span />
        </div>
        <div v-for="row in form.ports" :key="row.id" class="service-entry-row service-entry-grid--ports">
          <ElInput v-model="row.host" :disabled="disabled" placeholder="8080" />
          <ElInput v-model="row.container" :disabled="disabled" placeholder="80" />
          <ElButton
            :icon="Delete"
            circle
            text
            :disabled="disabled"
            aria-label="删除端口"
            @click="emit('removePort', row.id)"
          />
        </div>
        <div v-if="!form.ports.length" class="service-entry-empty">未配置端口映射</div>
      </div>
    </div>

    <div class="service-runtime-group">
      <div class="service-runtime-group__head">
        <div><strong>环境变量</strong><span>注入容器运行环境</span></div>
        <ElButton :icon="Plus" size="small" :disabled="disabled" @click="emit('addEnv')">添加</ElButton>
      </div>
      <div class="service-entry-table">
        <div class="service-entry-header service-entry-grid--env">
          <span>名称</span><span>值</span><span />
        </div>
        <div v-for="row in form.env" :key="row.id" class="service-entry-row service-entry-grid--env">
          <ElInput v-model="row.key" :disabled="disabled" placeholder="APP_ENV" />
          <ElInput v-model="row.value" :disabled="disabled" placeholder="prod" />
          <ElButton
            :icon="Delete"
            circle
            text
            :disabled="disabled"
            aria-label="删除环境变量"
            @click="emit('removeEnv', row.id)"
          />
        </div>
        <div v-if="!form.env.length" class="service-entry-empty">未配置环境变量</div>
      </div>
    </div>

    <div class="service-runtime-group">
      <div class="service-runtime-group__head">
        <div><strong>卷挂载</strong><span>持久化或共享容器数据</span></div>
        <ElButton :icon="Plus" size="small" :disabled="disabled" @click="emit('addVolume')">添加</ElButton>
      </div>
      <div class="service-entry-table">
        <div class="service-entry-header service-entry-grid--volumes">
          <span>来源路径</span><span>容器路径</span><span>模式</span><span />
        </div>
        <div v-for="row in form.volumes" :key="row.id" class="service-entry-row service-entry-grid--volumes">
          <ElInput v-model="row.source" :disabled="disabled" placeholder="/data/app" />
          <ElInput v-model="row.target" :disabled="disabled" placeholder="/app/data" />
          <ElSelect v-model="row.mode" clearable :disabled="disabled" placeholder="读写">
            <ElOption label="读写" value="" />
            <ElOption label="只读" value="ro" />
          </ElSelect>
          <ElButton
            :icon="Delete"
            circle
            text
            :disabled="disabled"
            aria-label="删除卷挂载"
            @click="emit('removeVolume', row.id)"
          />
        </div>
        <div v-if="!form.volumes.length" class="service-entry-empty">未配置卷挂载</div>
      </div>
    </div>

    <div class="service-runtime-group">
      <div class="service-runtime-group__head">
        <div><strong>网络与策略</strong><span>设置容器网络和重启行为</span></div>
      </div>
      <div class="service-create-field-grid">
        <label class="service-create-field">
          <span>Docker Network</span>
          <ElSelect
            v-model="form.networkIds"
            multiple
            clearable
            collapse-tags
            collapse-tags-tooltip
            :disabled="disabled"
            placeholder="不使用项目网络"
          >
            <ElOption
              v-for="network in networks"
              :key="network.id"
              :label="`${network.name} / ${network.docker_name}`"
              :value="network.id"
            />
          </ElSelect>
          <small>仅支持同一 Agent 内的 Docker bridge 网络互通</small>
        </label>
      </div>
    </div>

    <div class="service-runtime-group">
      <div class="service-runtime-group__head">
        <div><strong>资源与策略</strong><span>0 表示不限制</span></div>
      </div>
      <div class="service-create-field-grid">
        <label class="service-create-field">
          <span>最大内存（MB）</span>
          <ElInputNumber v-model="form.memoryLimitMb" :min="1" :disabled="disabled" controls-position="right" />
        </label>
        <label class="service-create-field">
          <span>最大 CPU</span>
          <ElInputNumber v-model="form.cpuLimit" :min="0.1" :step="0.1" :disabled="disabled" controls-position="right" />
        </label>
        <label class="service-create-field">
          <span>重启策略</span>
          <ElSelect v-model="form.restartPolicy" :disabled="disabled">
            <ElOption label="unless-stopped" value="unless-stopped" />
            <ElOption label="always" value="always" />
            <ElOption label="on-failure" value="on-failure" />
            <ElOption label="no" value="no" />
          </ElSelect>
        </label>
      </div>
    </div>

    <div class="service-runtime-group">
      <div class="service-runtime-group__head">
        <div><strong>健康检查</strong><span>端口为 0 时跳过 HTTP 健康检查</span></div>
      </div>
      <div class="service-health-grid">
        <label class="service-create-field">
          <span>容器端口</span>
          <ElInputNumber v-model="form.healthCheckPort" :min="0" :disabled="disabled" controls-position="right" />
        </label>
        <label class="service-create-field service-create-field--wide">
          <span>检查路径</span>
          <ElInput v-model="form.healthCheckPath" :disabled="disabled" placeholder="/health" />
        </label>
        <label class="service-create-field">
          <span>超时（秒）</span>
          <ElInputNumber
            v-model="form.healthCheckTimeoutSeconds"
            :min="1"
            :disabled="disabled"
            controls-position="right"
          />
        </label>
        <label class="service-create-field">
          <span>间隔（秒）</span>
          <ElInputNumber
            v-model="form.healthCheckIntervalSeconds"
            :min="0"
            :disabled="disabled"
            controls-position="right"
          />
        </label>
        <label class="service-create-field">
          <span>重试次数</span>
          <ElInputNumber
            v-model="form.healthCheckRetries"
            :min="1"
            :disabled="disabled"
            controls-position="right"
          />
        </label>
      </div>
    </div>
  </section>
</template>
