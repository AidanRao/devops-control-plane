<script setup lang="ts">
import { computed, nextTick, ref, watch } from 'vue'
import { Check, ChevronsUpDown, Plus, X } from 'lucide-vue-next'
import { UiPopover, UiSkeleton } from '@/shared/ui'

export interface ServiceContextSwitcherItem {
  id: string
  name: string
}

const props = withDefaults(defineProps<{
  label: string
  currentId: string
  items: ServiceContextSwitcherItem[]
  searchPlaceholder: string
  emptyText: string
  loading?: boolean
  error?: string
  footerLabel?: string
  footerDisabled?: boolean
}>(), {
  loading: false,
  error: '',
  footerLabel: '',
  footerDisabled: false,
})

const emit = defineEmits<{
  select: [id: string]
  clear: []
  footer: []
}>()

const open = ref(false)
const query = ref('')
const searchInput = ref<HTMLInputElement | null>(null)

const filteredItems = computed(() => {
  const normalized = query.value.trim().toLocaleLowerCase()
  if (!normalized) return props.items
  return props.items.filter(item => item.name.toLocaleLowerCase().includes(normalized))
})

watch(open, async (value) => {
  if (!value) {
    query.value = ''
    return
  }
  await nextTick()
  searchInput.value?.focus()
})

function choose(item: ServiceContextSwitcherItem) {
  open.value = false
  if (item.id === props.currentId) {
    emit('clear')
    return
  }
  emit('select', item.id)
}

function openFooter() {
  if (props.footerDisabled) return
  open.value = false
  emit('footer')
}
</script>

<template>
  <UiPopover
    v-model:open="open"
    align="start"
    :side-offset="8"
    content-class="service-context-switcher-popover"
  >
    <template #trigger>
      <button
        type="button"
        class="service-context-trigger"
        :class="{ 'is-open': open }"
        :aria-label="`切换${label}`"
        :aria-expanded="open"
      >
        <span>{{ label }}</span>
        <ChevronsUpDown class="service-context-trigger-icon" :size="16" />
      </button>
    </template>

    <div class="service-context-menu">
      <div class="service-context-search">
        <input
          ref="searchInput"
          v-model="query"
          type="search"
          :placeholder="searchPlaceholder"
          :aria-label="searchPlaceholder"
          @keydown.esc.stop="open = false"
        />
        <kbd>Esc</kbd>
      </div>

      <div class="service-context-list" role="listbox">
        <div v-if="loading" class="service-context-options-skeleton" aria-hidden="true">
          <div v-for="row in 4" :key="row"><UiSkeleton :width="row % 2 ? '68%' : '82%'" /><UiSkeleton v-if="row === 1" variant="circle" width="18px" height="18px" /></div>
        </div>
        <div v-else-if="error" class="service-context-state is-error">{{ error }}</div>
        <div v-else-if="!filteredItems.length" class="service-context-state">{{ emptyText }}</div>
        <template v-else>
          <button
            v-for="item in filteredItems"
            :key="item.id"
            type="button"
            role="option"
            class="service-context-option"
            :class="{ 'is-selected': item.id === currentId }"
            :aria-selected="item.id === currentId"
            @click="choose(item)"
          >
            <span class="service-context-option-name">{{ item.name }}</span>
            <span v-if="item.id === currentId" class="service-context-option-state" aria-hidden="true">
              <Check class="selected-check" :size="18" />
              <X class="selected-remove" :size="18" />
            </span>
          </button>
        </template>
      </div>

      <button
        v-if="footerLabel"
        type="button"
        class="service-context-footer"
        :disabled="footerDisabled"
        @click="openFooter"
      >
        <Plus :size="18" />
        <span>{{ footerLabel }}</span>
      </button>
    </div>
  </UiPopover>
</template>

<style>
.service-context-switcher-popover {
  overflow: hidden;
  width: min(380px, calc(100vw - 24px));
  border-radius: 14px;
}

.service-context-switcher-popover .ui-popover-arrow {
  display: none;
}
.service-context-options-skeleton { display: grid; gap: 4px; padding: 6px; }
.service-context-options-skeleton > div { display: flex; align-items: center; justify-content: space-between; min-height: 38px; padding: 0 10px; }
</style>

<style scoped>
.service-context-trigger {
  display: inline-flex;
  overflow: hidden;
  max-width: min(280px, 24vw);
  height: 40px;
  align-items: center;
  gap: 7px;
  box-sizing: border-box;
  padding: 0 10px;
  font: inherit;
  font-size: 15px;
  font-weight: 550;
  color: #18181b;
  cursor: pointer;
  background: transparent;
  border: 0;
  border-radius: 8px;
  transition: background var(--ui-duration-fast) var(--ui-ease);
}

.service-context-trigger:hover,
.service-context-trigger:focus-visible,
.service-context-trigger.is-open {
  background: #f1f1f1;
  outline: none;
}

.service-context-trigger span {
  overflow: hidden;
  min-width: 0;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.service-context-trigger-icon {
  flex: 0 0 auto;
  opacity: 1;
}

.service-context-menu {
  display: flex;
  flex-direction: column;
  background: #fff;
}

.service-context-search {
  display: flex;
  height: 58px;
  align-items: center;
  gap: 12px;
  box-sizing: border-box;
  padding: 0 16px;
  border-bottom: 1px solid var(--ui-border);
}

.service-context-search input {
  min-width: 0;
  flex: 1;
  padding: 0;
  font: inherit;
  font-size: 15px;
  color: var(--ui-text);
  background: transparent;
  border: 0;
  outline: none;
}

.service-context-search input::placeholder {
  color: var(--ui-text-tertiary);
}

.service-context-search input::-webkit-search-cancel-button {
  display: none;
}

.service-context-search kbd {
  padding: 4px 7px;
  color: var(--ui-text-secondary);
  font-family: var(--app-font-sans);
  font-size: 11px;
  background: #fff;
  border: 1px solid var(--ui-border);
  border-radius: 6px;
  box-shadow: var(--ui-shadow-control);
}

.service-context-list {
  overflow-y: auto;
  max-height: min(360px, calc(100vh - 220px));
  padding: 6px;
}

.service-context-option {
  display: flex;
  width: 100%;
  min-height: 38px;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  box-sizing: border-box;
  padding: 6px 10px;
  font: inherit;
  font-size: 14px;
  color: var(--ui-text);
  text-align: left;
  cursor: pointer;
  background: transparent;
  border: 0;
  border-radius: 7px;
}

.service-context-option:hover,
.service-context-option:focus-visible {
  background: #f1f1f1;
  outline: none;
}

.service-context-option-name {
  overflow: hidden;
  min-width: 0;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.service-context-option-state {
  position: relative;
  display: grid;
  width: 18px;
  height: 18px;
  flex: 0 0 18px;
  place-items: center;
}

.service-context-option-state > svg {
  position: absolute;
}

.selected-remove {
  opacity: 0;
}

.service-context-option.is-selected:hover .selected-check,
.service-context-option.is-selected:focus-visible .selected-check {
  opacity: 0;
}

.service-context-option.is-selected:hover .selected-remove,
.service-context-option.is-selected:focus-visible .selected-remove {
  opacity: 1;
}

.service-context-state {
  display: grid;
  min-height: 96px;
  padding: 12px;
  color: var(--ui-text-secondary);
  font-size: 13px;
  text-align: center;
  place-items: center;
}

.service-context-state.is-error {
  color: var(--ui-danger);
}

.service-context-footer {
  display: flex;
  min-height: 54px;
  align-items: center;
  gap: 10px;
  padding: 0 20px;
  font: inherit;
  font-size: 14px;
  font-weight: 500;
  color: var(--ui-text);
  cursor: pointer;
  background: #fff;
  border: 0;
  border-top: 1px solid var(--ui-border);
}

.service-context-footer:hover:not(:disabled),
.service-context-footer:focus-visible:not(:disabled) {
  background: var(--ui-bg-hover);
  outline: none;
}

.service-context-footer:disabled {
  color: var(--ui-text-disabled);
  cursor: not-allowed;
}

@media (max-width: 760px) {
  .service-context-trigger {
    max-width: 26vw;
    padding-inline: 7px;
    font-size: 13px;
  }
}
</style>
