<script setup lang="ts">
import { Check } from '@element-plus/icons-vue'
import { SERVICE_CREATE_STEPS } from '../model/serviceCreateWizard'

const props = defineProps<{ active: number }>()
const emit = defineEmits<{ select: [step: number] }>()

function selectStep(step: number) {
  if (step < props.active) emit('select', step)
}
</script>

<template>
  <nav class="service-create-steps" aria-label="新建服务步骤">
    <template v-for="(label, index) in SERVICE_CREATE_STEPS" :key="label">
      <button
        type="button"
        class="service-create-step"
        :class="{
          'is-active': index === active,
          'is-complete': index < active,
        }"
        :disabled="index >= active"
        @click="selectStep(index)"
      >
        <span class="service-create-step__number">
          <Check v-if="index < active" />
          <span v-else>{{ index + 1 }}</span>
        </span>
        <span>{{ label }}</span>
      </button>
      <span v-if="index < SERVICE_CREATE_STEPS.length - 1" class="service-create-step__line" />
    </template>
  </nav>
</template>
