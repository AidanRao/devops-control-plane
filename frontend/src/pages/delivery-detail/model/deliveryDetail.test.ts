import { describe, expect, it } from 'vitest'
import {
  imageAddress,
  machineDisplayName,
  orderWorkflowNodes,
  workflowStepLabel,
} from './deliveryDetail'
import type { WorkflowNodeRun } from '@/entities/workflow'

function node(
  key: string,
  dependencies: string[] = [],
  startedAt: string | null = null,
): WorkflowNodeRun {
  return {
    id: key,
    key,
    kind: 'activity',
    status: startedAt ? 'Succeeded' : 'Blocked',
    input: {},
    output: {},
    dependencies,
    started_at: startedAt,
    finished_at: startedAt,
    attempts: [],
  }
}

describe('delivery detail image presentation', () => {
  it('splits a tag without confusing a registry port for the tag separator', () => {
    expect(imageAddress(
      'registry.example.com:5000/acme/api:release-42',
      'release-42',
    )).toBe('registry.example.com:5000/acme/api')
  })

  it('leaves digest and unmatched references intact', () => {
    expect(imageAddress('registry.example.com/acme/api@sha256:abc', 'release-42'))
      .toBe('registry.example.com/acme/api@sha256:abc')
    expect(imageAddress(null, null)).toBe('Waiting for image build')
  })

  it('shows the machine remark without exposing the raw id as its label', () => {
    const machines = [
      { device_id: 'machine-1', remark: 'Shanghai Builder' },
      { device_id: 'machine-2', remark: '  ' },
    ]
    expect(machineDisplayName('machine-1', machines)).toBe('Shanghai Builder')
    expect(machineDisplayName('machine-2', machines)).toBe('Unnamed machine')
    expect(machineDisplayName(null, machines)).toBe('—')
  })
})

describe('delivery workflow step presentation', () => {
  it('orders nodes by dependencies instead of the API key order', () => {
    const nodes = [
      node('complete', ['build_image']),
      node('build_image', ['checkout_source']),
      node('checkout_source', ['validate_input']),
      node('validate_input'),
    ]

    expect(orderWorkflowNodes(nodes).map(item => item.key)).toEqual([
      'validate_input',
      'checkout_source',
      'build_image',
      'complete',
    ])
  })

  it('uses actual start time for parallel nodes and humanizes their labels', () => {
    const nodes = [
      node('deploy:staging', [], '2026-08-09T04:00:02Z'),
      node('deploy:production', [], '2026-08-09T04:00:01Z'),
    ]

    expect(orderWorkflowNodes(nodes).map(item => item.key)).toEqual([
      'deploy:production',
      'deploy:staging',
    ])
    expect(workflowStepLabel('resolve_image_digest')).toBe('Resolve image digest')
    expect(workflowStepLabel('deploy:production')).toBe('Deploy · production')
  })
})
