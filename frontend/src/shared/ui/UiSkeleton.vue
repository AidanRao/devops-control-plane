<script setup lang="ts">
withDefaults(defineProps<{
  variant?: 'text' | 'rect' | 'circle'
  width?: string
  height?: string
  lines?: number
}>(), {
  variant: 'text',
  width: '100%',
  height: '',
  lines: 1,
})
</script>

<template>
  <div class="ui-skeleton-group" aria-hidden="true">
    <span
      v-for="line in lines"
      :key="line"
      class="ui-skeleton"
      :class="`ui-skeleton--${variant}`"
      :style="{ width: line === lines && lines > 1 ? '72%' : width, height: height || undefined }"
    />
  </div>
</template>

<style scoped>
.ui-skeleton-group { display: grid; gap: 9px; width: 100%; }
.ui-skeleton {
  display: block;
  height: 14px;
  overflow: hidden;
  background: linear-gradient(90deg, var(--ui-bg-active) 25%, var(--ui-bg-hover) 37%, var(--ui-bg-active) 63%);
  background-size: 400% 100%;
  border-radius: 5px;
  animation: ui-skeleton-pulse 1.4s ease infinite;
}
.ui-skeleton--rect { height: 96px; border-radius: var(--ui-radius-md); }
.ui-skeleton--circle { width: 40px; height: 40px; border-radius: 50%; }
@keyframes ui-skeleton-pulse { 0% { background-position: 100% 50%; } 100% { background-position: 0 50%; } }
@media (prefers-reduced-motion: reduce) { .ui-skeleton { animation: none; } }
</style>

