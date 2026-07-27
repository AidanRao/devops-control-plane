import { describe, expect, it } from 'vitest'
import { createServiceCreateForm } from '@/features/services/config/model/serviceConfigForm'
import {
  buildPrecheckSnapshot,
  canLeaveBuildStep,
  displayGroupStatus,
  isPrecheckCurrent,
} from './serviceBuildPrecheck'

function validForm() {
  const form = createServiceCreateForm()
  Object.assign(form, {
    buildEnabled: true,
    buildAgentId: 'agent-1',
    githubInstallationId: 10,
    githubRepositoryId: 20,
    githubRepositoryFullName: 'billing/api',
    branchMatchValues: ['main'],
    dockerfilePath: 'Dockerfile',
    buildContextDir: '.',
    multiPlatformBuildEnabled: true,
    buildPlatforms: ['linux/amd64'],
  })
  return form
}

describe('service build precheck state', () => {
  it('invalidates a successful check when checked inputs change', () => {
    const form = validForm()
    const snapshot = buildPrecheckSnapshot(form)
    expect(isPrecheckCurrent(form, snapshot)).toBe(true)
    form.githubRepositoryFullName = 'billing/worker'
    expect(isPrecheckCurrent(form, snapshot)).toBe(false)
  })

  it('does not invalidate when only timeout changes', () => {
    const form = validForm()
    const snapshot = buildPrecheckSnapshot(form)
    form.buildTimeoutMinutes = 60
    expect(isPrecheckCurrent(form, snapshot)).toBe(true)
  })

  it('allows disabled builds without a precheck', () => {
    const form = validForm()
    form.buildEnabled = false
    expect(canLeaveBuildStep(form, null, null)).toEqual({ allowed: true })
  })

  it.each(['Pending', 'Running', 'Failed'] as const)(
    'blocks status %s',
    (status) => {
      const form = validForm()
      expect(canLeaveBuildStep(form, status, buildPrecheckSnapshot(form)).allowed)
        .toBe(false)
    },
  )

  it('allows a current successful check', () => {
    const form = validForm()
    const snapshot = buildPrecheckSnapshot(form)
    expect(canLeaveBuildStep(form, 'Succeeded', snapshot))
      .toEqual({ allowed: true })
  })

  it('shows a group as running when any child item is running', () => {
    expect(displayGroupStatus({
      key: 'git',
      status: 'Pending',
      items: [
        { key: 'git_accessible', status: 'Succeeded', message: '' },
        { key: 'git_ref_exists', status: 'Succeeded', message: '' },
        { key: 'git_checkout', status: 'Running', message: '' },
      ],
    })).toBe('Running')
  })
})
