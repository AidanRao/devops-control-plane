<script setup lang="ts">
import { Info } from 'lucide-vue-next'

withDefaults(defineProps<{
  content: string
  placement?: 'top' | 'top-start' | 'top-end' | 'bottom' | 'bottom-start' | 'bottom-end' | 'left' | 'left-start' | 'left-end' | 'right' | 'right-start' | 'right-end'
}>(), {
  placement: 'top',
})
</script>

<template>
  <el-tooltip
    :content="content"
    :placement="placement"
    :show-arrow="false"
    :offset="10"
    popper-class="ui-remark-tooltip-popper"
  >
    <span class="ui-remark-tooltip" role="img" aria-label="查看备注">
      <Info :size="17" :stroke-width="1.5" />
    </span>
  </el-tooltip>
</template>

<style scoped>
.ui-remark-tooltip {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  color: var(--ui-text-tertiary);
  cursor: help;
  line-height: 1;
  transition: color var(--ui-duration-fast) var(--ui-ease);
}

.ui-remark-tooltip:hover { color: var(--ui-text-secondary); }
</style>
