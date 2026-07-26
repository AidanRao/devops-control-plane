<script setup lang="ts">
import { ElInput, ElInputNumber, ElSwitch } from 'element-plus'
import type { ServiceCreateForm } from '@/features/services/config/model/serviceConfigForm'

defineProps<{
  form: ServiceCreateForm
  disabled: boolean
}>()
</script>

<template>
  <section class="service-create-section">
    <div class="service-create-section__heading">
      <div>
        <p>STEP 4</p>
        <h2>健康检查</h2>
      </div>
      <span>服务级 HTTP 健康检查，不区分环境</span>
    </div>

    <div class="service-build-toggle">
      <div>
        <strong>启用健康检查</strong>
        <p>开启后部署流程会在容器启动后检查指定端口和路径</p>
      </div>
      <ElSwitch v-model="form.healthCheckEnabled" :disabled="disabled" />
    </div>

    <div v-if="form.healthCheckEnabled" class="service-health-grid service-health-grid--standalone">
      <label class="service-create-field">
        <span>容器端口 <em>*</em></span>
        <ElInputNumber v-model="form.healthCheckPort" :min="1" :disabled="disabled" controls-position="right" />
      </label>
      <label class="service-create-field service-create-field--wide">
        <span>检查路径 <em>*</em></span>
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

    <div v-else class="service-build-disabled">
      <strong>健康检查已关闭</strong>
      <span>创建服务时会跳过 HTTP 健康检查。</span>
    </div>
  </section>
</template>
