<script setup lang="ts">
withDefaults(defineProps<{
  label?: string
}>(), {
  label: '',
})
</script>

<template>
  <div class="ui-resource-list" role="list" :aria-label="label || undefined">
    <slot />
  </div>
</template>

<style scoped>
.ui-resource-list {
  overflow: hidden;
  background: var(--ui-bg);
  border: 1px solid var(--ui-border);
  border-radius: var(--ui-radius-md);
  box-shadow: var(--ui-shadow-control);
}

.ui-resource-list :deep(> [role='listitem'] + [role='listitem']) {
  border-top: 1px solid var(--ui-border);
}
</style>
