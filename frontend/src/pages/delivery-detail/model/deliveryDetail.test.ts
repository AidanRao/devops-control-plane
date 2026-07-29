import { describe, expect, it } from 'vitest'
import {
  imageAddress,
  machineDisplayName,
} from './deliveryDetail'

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
