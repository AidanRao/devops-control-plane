<script setup lang="ts">
withDefaults(defineProps<{
  label: string
  value?: string | number | null
  mono?: boolean
  wide?: boolean
}>(), {
  value: '-',
  mono: false,
  wide: false,
})
</script>

<template>
  <div class="settings-field" :class="{ 'settings-field--wide': wide }">
    <span class="settings-field__label">{{ label }}</span>
    <span class="settings-field__value" :class="{ 'is-mono': mono }">{{ value || '-' }}</span>
  </div>
</template>

<style scoped>
.settings-field {
  display: flex;
  min-width: 0;
  flex-direction: column;
  gap: 6px;
}

.settings-field--wide {
  grid-column: 1 / -1;
}

.settings-field__label {
  font-size: 12px;
  font-weight: 500;
  color: #52525b;
}

.settings-field__value {
  overflow: hidden;
  min-height: 38px;
  box-sizing: border-box;
  padding: 9px 11px;
  font-size: 13px;
  line-height: 18px;
  color: #27272a;
  text-overflow: ellipsis;
  white-space: nowrap;
  background: #fff;
  border: 1px solid #e4e4e7;
  border-radius: 8px;
  box-shadow: 0 1px 2px rgb(0 0 0 / 2%);
}

.settings-field__value.is-mono {
  font-family: "Geist Mono", ui-monospace, SFMono-Regular, Menlo, monospace;
  font-size: 12px;
}
</style>
