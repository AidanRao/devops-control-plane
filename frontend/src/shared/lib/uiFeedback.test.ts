import { describe, expect, it } from 'vitest'
import {
  confirm,
  dismissToast,
  notify,
  settleActiveConfirm,
  uiFeedbackState,
} from './uiFeedback'

describe('ui feedback service', () => {
  it('keeps only the three newest toasts', () => {
    for (const item of [...uiFeedbackState.toastItems]) dismissToast(item.id)

    notify.success('one')
    notify.info('two')
    notify.warning('three')
    notify.error('four')

    expect(uiFeedbackState.toastItems).toHaveLength(3)
    expect(uiFeedbackState.toastItems.map(item => item.message)).toEqual(['two', 'three', 'four'])
    expect(uiFeedbackState.toastItems.map(item => item.duration)).toEqual([4000, 6000, 6000])
  })

  it('resolves queued confirmations in order', async () => {
    const first = confirm({ title: 'First' })
    const second = confirm({ title: 'Second', tone: 'danger' })

    expect(uiFeedbackState.activeConfirm.value?.title).toBe('First')
    settleActiveConfirm(true)
    await expect(first).resolves.toBe(true)
    expect(uiFeedbackState.activeConfirm.value?.title).toBe('Second')
    settleActiveConfirm(false)
    await expect(second).resolves.toBe(false)
  })
})

