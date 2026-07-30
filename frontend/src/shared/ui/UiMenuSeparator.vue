<script setup lang="ts">
import { DropdownMenuSeparator } from 'reka-ui'
</script>

<template>
  <DropdownMenuSeparator class="ui-menu-separator" />
</template>

<style scoped>
.ui-menu-separator {
  height: 0;
  margin: 6px 4px;
  border: 0;
  border-top: 1px dashed var(--ui-border);
}
</style>
