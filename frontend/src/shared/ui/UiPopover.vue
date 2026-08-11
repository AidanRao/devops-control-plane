<script setup lang="ts">
import { computed, ref } from 'vue'
import {
  PopoverArrow,
  PopoverContent,
  PopoverPortal,
  PopoverRoot,
  PopoverTrigger,
} from 'reka-ui'

const props = withDefaults(defineProps<{
  open?: boolean
  align?: 'start' | 'center' | 'end'
  side?: 'top' | 'right' | 'bottom' | 'left'
  sideOffset?: number
  collisionPadding?: number
  contentClass?: string
  showArrow?: boolean
}>(), {
  open: undefined,
  align: 'center',
  side: 'bottom',
  sideOffset: 8,
  collisionPadding: 12,
  contentClass: '',
  showArrow: true,
})

const emit = defineEmits<{
  'update:open': [value: boolean]
}>()

const uncontrolledOpen = ref(false)
const resolvedOpen = computed(() => props.open ?? uncontrolledOpen.value)

function updateOpen(value: boolean) {
  if (props.open === undefined) uncontrolledOpen.value = value
  emit('update:open', value)
}
</script>

<template>
  <PopoverRoot :open="resolvedOpen" @update:open="updateOpen">
    <PopoverTrigger as-child>
      <slot name="trigger" />
    </PopoverTrigger>
    <PopoverPortal>
      <PopoverContent
        class="ui-popover-content"
        :class="contentClass"
        :align="align"
        :side="side"
        :side-offset="sideOffset"
        :collision-padding="collisionPadding"
      >
        <slot />
        <PopoverArrow v-if="showArrow" class="ui-popover-arrow" :width="12" :height="6" />
      </PopoverContent>
    </PopoverPortal>
  </PopoverRoot>
</template>

<style>
.ui-popover-content {
  box-sizing: border-box;
  border: 1px solid var(--ui-border);
  border-radius: 12px;
  background: var(--ui-bg);
  box-shadow: var(--ui-shadow-popup);
  z-index: var(--ui-z-element-popper);
  transform-origin: var(--reka-popover-content-transform-origin);
}

.ui-popover-content[data-state='open'] {
  animation: ui-popover-in var(--ui-duration-fast) var(--ui-ease);
}

.ui-popover-arrow {
  fill: var(--ui-bg);
  stroke: var(--ui-border);
}

@keyframes ui-popover-in {
  from {
    opacity: 0;
    transform: translateY(-2px) scale(.98);
  }

  to {
    opacity: 1;
    transform: translateY(0) scale(1);
  }
}
</style>
