<script setup lang="ts">
import { computed, nextTick, ref, watch } from 'vue'
import { Check, ChevronsUpDown, X } from 'lucide-vue-next'
import { UiPopover, UiSkeleton } from '@/shared/ui'

export interface ImageRegistryContextItem {
  id: string
  name: string
  description?: string
}

export interface ImageRegistryContextAction {
  id: string
  label: string
  disabled?: boolean
}

const props = withDefaults(defineProps<{
  label: string
  currentId: string
  items: ImageRegistryContextItem[]
  placeholder: string
  searchPlaceholder: string
  emptyText: string
  loading?: boolean
  error?: string
  disabled?: boolean
  align?: 'start' | 'center' | 'end'
  richTrigger?: boolean
  searchable?: boolean
  clearableCurrent?: boolean
  actions?: ImageRegistryContextAction[]
}>(), {
  loading: false,
  error: '',
  disabled: false,
  align: 'start',
  richTrigger: false,
  searchable: true,
  clearableCurrent: false,
  actions: () => [],
})

const emit = defineEmits<{
  select: [id: string]
  clear: []
  action: [id: string]
}>()

const open = ref(false)
const query = ref('')
const searchInput = ref<HTMLInputElement | null>(null)

const currentItem = computed(() =>
  props.items.find(item => item.id === props.currentId),
)

const filteredItems = computed(() => {
  if (!props.searchable) return props.items
  const normalized = query.value.trim().toLocaleLowerCase()
  if (!normalized) return props.items
  return props.items.filter((item) =>
    `${item.name} ${item.description ?? ''}`.toLocaleLowerCase().includes(normalized),
  )
})

watch(open, async (value) => {
  if (!value) {
    query.value = ''
    return
  }
  if (props.searchable) {
    await nextTick()
    searchInput.value?.focus()
  }
})

function choose(item: ImageRegistryContextItem) {
  open.value = false
  if (item.id === props.currentId) {
    if (props.clearableCurrent) emit('select', item.id)
    return
  }
  emit('select', item.id)
}

function clearCurrent() {
  open.value = false
  emit('clear')
}

function runAction(action: ImageRegistryContextAction) {
  if (action.disabled) return
  open.value = false
  emit('action', action.id)
}
</script>

<template>
  <UiPopover
    v-model:open="open"
    :align="align"
    :side-offset="8"
    :show-arrow="false"
    content-class="image-registry-context-popover"
  >
    <template #trigger>
      <button
        type="button"
        class="image-registry-context-trigger"
        :class="{ 'is-open': open, 'is-rich': richTrigger }"
        :aria-label="label"
        :aria-expanded="open"
        :disabled="disabled"
      >
        <span class="image-registry-context-trigger-copy">
          <strong>{{ currentItem?.name || placeholder }}</strong>
          <small v-if="richTrigger && currentItem?.description">
            {{ currentItem.description }}
          </small>
        </span>
        <ChevronsUpDown class="image-registry-context-trigger-icon" :size="16" />
      </button>
    </template>

    <div class="image-registry-context-menu" @keydown.esc.stop="open = false">
      <div v-if="searchable" class="image-registry-context-search">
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

      <div class="image-registry-context-list" role="listbox">
        <div v-if="loading" class="image-registry-context-skeleton" aria-hidden="true">
          <div v-for="row in 4" :key="row">
            <span>
              <UiSkeleton :width="row % 2 ? '68%' : '82%'" />
              <UiSkeleton v-if="richTrigger" width="54%" />
            </span>
          </div>
        </div>
        <div v-else-if="error" class="image-registry-context-state is-error">
          {{ error }}
        </div>
        <div v-else-if="!filteredItems.length" class="image-registry-context-state">
          {{ emptyText }}
        </div>
        <template v-else>
          <div
            v-for="item in filteredItems"
            :key="item.id"
            role="option"
            class="image-registry-context-option"
            :class="{
              'is-selected': item.id === currentId,
              'is-clearable': clearableCurrent && item.id === currentId,
            }"
            :aria-selected="item.id === currentId"
          >
            <button
              type="button"
              class="image-registry-context-option-target"
              @click="choose(item)"
            >
              <span class="image-registry-context-option-copy">
                <strong>{{ item.name }}</strong>
                <small v-if="item.description">{{ item.description }}</small>
              </span>
            </button>
            <button
              v-if="item.id === currentId && clearableCurrent"
              type="button"
              class="image-registry-context-option-clear"
              aria-label="返回上一级"
              title="返回上一级"
              @click.stop="clearCurrent"
            >
              <Check class="selected-check" :size="18" aria-hidden="true" />
              <X class="selected-remove" :size="16" aria-hidden="true" />
            </button>
            <Check
              v-else-if="item.id === currentId"
              class="image-registry-context-option-check"
              :size="18"
              aria-hidden="true"
            />
          </div>
        </template>
      </div>

      <div v-if="actions.length" class="image-registry-context-actions">
        <button
          v-for="action in actions"
          :key="action.id"
          type="button"
          class="image-registry-context-action"
          :disabled="action.disabled"
          @click.stop="runAction(action)"
        >
          {{ action.label }}
        </button>
      </div>
    </div>
  </UiPopover>
</template>

<style>
.image-registry-context-popover {
  overflow: hidden;
  width: min(380px, calc(100vw - 24px));
  border-radius: 14px;
}
</style>

<style scoped>
.image-registry-context-trigger {
  display: inline-flex;
  overflow: hidden;
  max-width: min(280px, 24vw);
  height: 40px;
  align-items: center;
  gap: 7px;
  box-sizing: border-box;
  padding: 0 10px;
  color: #18181b;
  background: transparent;
  border: 0;
  border-radius: 8px;
  font: inherit;
  font-size: 15px;
  font-weight: 550;
  cursor: pointer;
  transition: background var(--ui-duration-fast) var(--ui-ease);
}

.image-registry-context-trigger.is-rich {
  max-width: min(360px, 30vw);
  height: 52px;
  padding-inline: 12px;
}

.image-registry-context-trigger:hover:not(:disabled),
.image-registry-context-trigger:focus-visible:not(:disabled),
.image-registry-context-trigger.is-open {
  background: #f1f1f1;
  outline: none;
}

.image-registry-context-trigger:disabled {
  color: var(--ui-text-disabled);
  cursor: not-allowed;
}

.image-registry-context-trigger-copy,
.image-registry-context-option-copy {
  display: grid;
  min-width: 0;
  text-align: left;
}

.image-registry-context-trigger-copy strong,
.image-registry-context-trigger-copy small,
.image-registry-context-option-copy strong,
.image-registry-context-option-copy small {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.image-registry-context-trigger-copy strong {
  font-size: inherit;
  font-weight: inherit;
}

.image-registry-context-trigger-copy small {
  margin-top: 2px;
  color: var(--ui-text-secondary);
  font-family: var(--app-font-mono);
  font-size: 10px;
  font-weight: 400;
}

.image-registry-context-trigger-icon {
  flex: 0 0 auto;
}

.image-registry-context-menu {
  display: flex;
  flex-direction: column;
  background: #fff;
}

.image-registry-context-search {
  display: flex;
  height: 58px;
  align-items: center;
  gap: 12px;
  box-sizing: border-box;
  padding: 0 16px;
  border-bottom: 1px solid var(--ui-border);
}

.image-registry-context-search input {
  min-width: 0;
  flex: 1;
  padding: 0;
  color: var(--ui-text);
  background: transparent;
  border: 0;
  outline: none;
  font: inherit;
  font-size: 15px;
}

.image-registry-context-search input::placeholder {
  color: var(--ui-text-tertiary);
}

.image-registry-context-search input::-webkit-search-cancel-button {
  display: none;
}

.image-registry-context-search kbd {
  padding: 4px 7px;
  color: var(--ui-text-secondary);
  background: #fff;
  border: 1px solid var(--ui-border);
  border-radius: 6px;
  box-shadow: var(--ui-shadow-control);
  font-family: var(--app-font-sans);
  font-size: 11px;
}

.image-registry-context-list {
  overflow-y: auto;
  max-height: min(360px, calc(100vh - 220px));
  padding: 6px;
}

.image-registry-context-option {
  display: flex;
  width: 100%;
  min-height: 38px;
  align-items: center;
  justify-content: space-between;
  gap: 4px;
  box-sizing: border-box;
  padding: 0 5px 0 10px;
  color: var(--ui-text);
  background: transparent;
  border-radius: 7px;
}

.image-registry-context-option:hover,
.image-registry-context-option:focus-within {
  background: #f1f1f1;
  outline: none;
}

.image-registry-context-option-target {
  display: flex;
  min-width: 0;
  min-height: 38px;
  flex: 1;
  align-items: center;
  padding: 6px 0;
  color: inherit;
  background: transparent;
  border: 0;
  font: inherit;
  text-align: left;
  cursor: pointer;
}

.image-registry-context-option-copy strong {
  font-size: 14px;
  font-weight: 550;
}

.image-registry-context-option-copy small {
  margin-top: 3px;
  color: var(--ui-text-secondary);
  font-family: var(--app-font-mono);
  font-size: 11px;
  font-weight: 400;
}

.image-registry-context-option-clear {
  position: relative;
  display: grid;
  width: 28px;
  height: 28px;
  flex: 0 0 28px;
  padding: 0;
  color: #71717a;
  background: transparent;
  border: 0;
  border-radius: 6px;
  cursor: pointer;
  place-items: center;
}

.image-registry-context-option-clear > svg {
  position: absolute;
  transition: opacity var(--ui-duration-fast) var(--ui-ease);
}

.image-registry-context-option-clear .selected-remove {
  opacity: 0;
}

.image-registry-context-option.is-clearable:hover .selected-check,
.image-registry-context-option.is-clearable:focus-within .selected-check {
  opacity: 0;
}

.image-registry-context-option.is-clearable:hover .selected-remove,
.image-registry-context-option.is-clearable:focus-within .selected-remove {
  opacity: 1;
}

.image-registry-context-option-clear:hover,
.image-registry-context-option-clear:focus-visible {
  color: #18181b;
  background: #e4e4e7;
  outline: none;
}

.image-registry-context-option-check {
  flex: 0 0 18px;
  margin-right: 5px;
}

.image-registry-context-actions {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 0;
  padding: 6px;
  border-top: 1px solid var(--ui-border);
}

.image-registry-context-action {
  min-width: 0;
  height: 36px;
  overflow: hidden;
  padding: 0 10px;
  color: var(--ui-text);
  background: transparent;
  border: 0;
  border-radius: 7px;
  font: inherit;
  font-size: 13px;
  font-weight: 500;
  text-overflow: ellipsis;
  white-space: nowrap;
  cursor: pointer;
}

.image-registry-context-action + .image-registry-context-action {
  border-left: 1px solid var(--ui-border);
  border-radius: 0 7px 7px 0;
}

.image-registry-context-action:first-child {
  border-radius: 7px 0 0 7px;
}

.image-registry-context-action:hover:not(:disabled),
.image-registry-context-action:focus-visible:not(:disabled) {
  background: var(--ui-bg-hover);
  outline: none;
}

.image-registry-context-action:disabled {
  color: var(--ui-text-disabled);
  cursor: not-allowed;
}

.image-registry-context-state {
  display: grid;
  min-height: 96px;
  padding: 12px;
  color: var(--ui-text-secondary);
  font-size: 13px;
  text-align: center;
  place-items: center;
}

.image-registry-context-state.is-error {
  color: var(--ui-danger);
}

.image-registry-context-skeleton {
  display: grid;
  gap: 4px;
}

.image-registry-context-skeleton > div {
  display: flex;
  min-height: 38px;
  align-items: center;
  padding: 0 10px;
}

.image-registry-context-skeleton > div > span {
  display: grid;
  width: 100%;
  gap: 5px;
}

@media (max-width: 760px) {
  .image-registry-context-trigger,
  .image-registry-context-trigger.is-rich {
    max-width: 28vw;
    padding-inline: 7px;
    font-size: 13px;
  }

  .image-registry-context-trigger.is-rich small {
    display: none;
  }
}
</style>
