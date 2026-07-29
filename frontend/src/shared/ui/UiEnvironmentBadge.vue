<script setup lang="ts">
import { CircleArrowUp, Layers3 } from 'lucide-vue-next'

withDefaults(defineProps<{
  name: string
  current?: boolean
}>(), {
  current: false,
})
</script>

<template>
  <span
    class="ui-environment-badge"
    :class="{
      'ui-environment-badge--production': name === 'production',
      'ui-environment-badge--current': current,
    }"
    :aria-label="current ? `${name}, current deployment` : undefined"
    :data-current-deployment="current || undefined"
    :title="current ? `Currently running in ${name}` : undefined"
  >
    <CircleArrowUp v-if="name === 'production'" :size="18" aria-hidden="true" />
    <Layers3 v-else :size="16" aria-hidden="true" />
    <span>{{ name }}</span>
  </span>
</template>

<style scoped>
.ui-environment-badge {
  display: inline-flex;
  min-width: 0;
  min-height: 32px;
  box-sizing: border-box;
  align-items: center;
  gap: 7px;
  padding: 5px 11px 5px 8px;
  font-size: 14px;
  font-weight: 600;
  line-height: 20px;
  color: #52525b;
  white-space: nowrap;
  border: 1px solid #e4e4e7;
  border-radius: 999px;
}

.ui-environment-badge--production {
  color: #18181b;
  border-color: #d4d4d8;
}

.ui-environment-badge--current {
  color: #fff;
  background: #0070f3;
  border-color: #0070f3;
  box-shadow: 0 1px 2px rgb(0 112 243 / 24%);
}

.ui-environment-badge > svg {
  flex: 0 0 auto;
}

.ui-environment-badge > span {
  overflow: hidden;
  text-overflow: ellipsis;
}
</style>
