// @vitest-environment jsdom

import { mount } from '@vue/test-utils'
import { nextTick, ref } from 'vue'
import { afterEach, describe, expect, it } from 'vitest'
import UiMultiSelect from './UiMultiSelect.vue'

const options = [
  { value: 'Ready', label: 'Ready', color: '#2dd4bf' },
  { value: 'Error', label: 'Error', color: '#f43f5e' },
  { value: 'Running', label: 'Running', color: '#3b82f6' },
]

function checkboxItems() {
  return [...document.body.querySelectorAll<HTMLElement>('[role="menuitemcheckbox"]')]
}

function optionButtons() {
  return [...document.body.querySelectorAll<HTMLButtonElement>('.ui-multi-select-option')]
}

function optionActionLabels() {
  return [...document.body.querySelectorAll<HTMLElement>('.ui-multi-select-option-action')]
    .map(action => action.textContent?.trim())
}

async function mountSelect(initial: string[] = ['Ready', 'Error']) {
  const value = ref(initial)
  const wrapper = mount({
    components: { UiMultiSelect },
    setup: () => ({ options, value }),
    template: `
      <UiMultiSelect
        v-model="value"
        :options="options"
        label="Status"
        aria-label="Filter by status"
      />
    `,
  }, { attachTo: document.body })
  await wrapper.get('button.ui-multi-select-trigger').trigger('click')
  await nextTick()
  return { value, wrapper }
}

afterEach(() => {
  document.body.innerHTML = ''
})

describe('UiMultiSelect', () => {
  it('shows only real options with their checked states and colors', async () => {
    const { wrapper } = await mountSelect()
    const items = checkboxItems()

    expect(items.map(item => item.getAttribute('aria-label'))).toEqual([
      'Ready',
      'Error',
      'Running',
    ])
    expect(items[0].getAttribute('aria-checked')).toBe('true')
    expect(items[1].getAttribute('aria-checked')).toBe('true')
    expect(items[2].getAttribute('aria-checked')).toBe('false')
    expect(document.body.querySelectorAll('.ui-multi-select-check')).toHaveLength(3)
    expect(wrapper.get('.ui-multi-select-summary').text()).toBe('2/3')
    expect(wrapper.findAll('.ui-multi-select-color')).toHaveLength(2)
    wrapper.unmount()
  })

  it('keeps the menu open while adding an option and updates the count', async () => {
    const { value, wrapper } = await mountSelect(['Ready'])
    checkboxItems()[1].click()
    await nextTick()

    expect(value.value).toEqual(['Ready', 'Error'])
    expect(checkboxItems()).toHaveLength(3)
    expect(checkboxItems()[0].getAttribute('aria-checked')).toBe('true')
    expect(checkboxItems()[1].getAttribute('aria-checked')).toBe('true')
    expect(wrapper.get('.ui-multi-select-summary').text()).toBe('2/3')
    wrapper.unmount()
  })

  it('supports removing options without rendering an All row', async () => {
    const { value, wrapper } = await mountSelect(['Ready', 'Error'])
    checkboxItems()[0].click()
    await nextTick()

    expect(value.value).toEqual(['Error'])
    expect(checkboxItems()).toHaveLength(3)
    expect(checkboxItems()[0].getAttribute('aria-checked')).toBe('false')
    expect(wrapper.get('.ui-multi-select-summary').text()).toBe('1/3')
    wrapper.unmount()
  })

  it('shows checkbox actions that only describe toggling the current option', async () => {
    const { wrapper } = await mountSelect(['Ready', 'Error'])
    const actions = [...document.body.querySelectorAll<HTMLElement>(
      '.ui-multi-select-checkbox-action',
    )]

    expect(actions.map(action => action.textContent?.trim())).toEqual([
      'Uncheck',
      'Uncheck',
      'Check',
    ])
    wrapper.unmount()
  })

  it('checks all by clicking a selected option row while the selection is partial', async () => {
    const { value, wrapper } = await mountSelect(['Ready'])

    expect(optionActionLabels()).toEqual([
      'Check All',
      'Only',
      'Only',
    ])
    optionButtons()[0].click()
    await nextTick()

    expect(value.value).toEqual(['Ready', 'Error', 'Running'])
    expect(wrapper.get('.ui-multi-select-summary').text()).toBe('3/3')
    expect(optionActionLabels()).toEqual([
      'Only',
      'Only',
      'Only',
    ])
    wrapper.unmount()
  })

  it('keeps only an unselected option when its option row is clicked', async () => {
    const { value, wrapper } = await mountSelect(['Ready', 'Error'])

    expect(optionActionLabels()[2]).toBe('Only')
    optionButtons()[2].click()
    await nextTick()

    expect(value.value).toEqual(['Running'])
    expect(wrapper.get('.ui-multi-select-summary').text()).toBe('1/3')
    expect(checkboxItems()[0].getAttribute('aria-checked')).toBe('false')
    expect(checkboxItems()[2].getAttribute('aria-checked')).toBe('true')
    wrapper.unmount()
  })

  it('keeps only a selected option when all options are selected', async () => {
    const { value, wrapper } = await mountSelect(['Ready', 'Error', 'Running'])

    expect(optionActionLabels()).toEqual(['Only', 'Only', 'Only'])
    optionButtons()[1].click()
    await nextTick()

    expect(value.value).toEqual(['Error'])
    expect(wrapper.get('.ui-multi-select-summary').text()).toBe('1/3')
    wrapper.unmount()
  })

  it('supports keyboard selection', async () => {
    const { value, wrapper } = await mountSelect(['Ready'])
    const running = checkboxItems()[2]
    running.focus()
    running.dispatchEvent(new KeyboardEvent('keydown', {
      key: 'Enter',
      bubbles: true,
    }))
    await nextTick()

    expect(value.value).toEqual(['Ready', 'Running'])
    wrapper.unmount()
  })
})
