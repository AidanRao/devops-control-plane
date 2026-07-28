<script setup lang="ts">
import {
  DropdownMenuContent,
  DropdownMenuPortal,
  DropdownMenuRoot,
  DropdownMenuTrigger,
} from 'reka-ui'

withDefaults(defineProps<{
  align?: 'start' | 'center' | 'end'
  side?: 'top' | 'right' | 'bottom' | 'left'
  sideOffset?: number
  triggerLabel?: string
}>(), {
  align: 'end',
  side: 'bottom',
  sideOffset: 6,
  triggerLabel: '更多操作',
})
</script>

<template>
  <DropdownMenuRoot>
    <DropdownMenuTrigger v-if="$slots.trigger" as-child>
      <slot name="trigger" />
    </DropdownMenuTrigger>
    <DropdownMenuTrigger v-else class="ui-menu-trigger" :aria-label="triggerLabel">
      <svg
        viewBox="0 0 16 16"
        width="16"
        height="16"
        fill="currentColor"
        aria-hidden="true"
      >
        <path
          fill-rule="evenodd"
          clip-rule="evenodd"
          d="M4 8a1.5 1.5 0 1 1-3 0 1.5 1.5 0 0 1 3 0m5.5 0a1.5 1.5 0 1 1-3 0 1.5 1.5 0 0 1 3 0m4 1.5a1.5 1.5 0 1 0 0-3 1.5 1.5 0 0 0 0 3"
        />
      </svg>
    </DropdownMenuTrigger>
    <DropdownMenuPortal>
      <DropdownMenuContent
        class="ui-menu-content"
        :align="align"
        :side="side"
        :side-offset="sideOffset"
      >
        <slot />
      </DropdownMenuContent>
    </DropdownMenuPortal>
  </DropdownMenuRoot>
</template>

<style scoped>
.ui-menu-trigger {
  width: 32px;
  height: 32px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  padding: 0;
  border: 0;
  border-radius: 6px;
  background: transparent;
  color: var(--ui-text);
  cursor: pointer;
  transition: background var(--ui-duration-fast) var(--ui-ease);
}

.ui-menu-trigger:hover {
  background: rgb(0 0 0 / 8%);
}

.ui-menu-trigger[data-state='open'] {
  background: rgb(0 0 0 / 4%);
}

.ui-menu-trigger:focus-visible {
  outline: none;
  box-shadow: var(--ui-focus-ring);
}
</style>

<!-- reka PopperContent 渲染为外层定位 wrapper + 内层 content 两层，
     scopeId 落在外层、class 落在内层，scoped 选择器匹配不到，
     因此菜单卡片样式必须非 scoped（与 overlay.css 同一思路）。 -->
<style>
.ui-menu-content {
  min-width: 180px;
  padding: 6px;
  border: 1px solid var(--ui-border);
  border-radius: 10px;
  background: var(--ui-bg);
  box-shadow: var(--ui-shadow-popup);
  z-index: var(--ui-z-element-popper);
  transform-origin: var(--reka-dropdown-menu-content-transform-origin);
}

.ui-menu-content[data-state='open'] {
  animation: ui-menu-in var(--ui-duration-fast) var(--ui-ease);
}

@keyframes ui-menu-in {
  from {
    opacity: 0;
    transform: scale(.96);
  }

  to {
    opacity: 1;
    transform: scale(1);
  }
}
</style>
