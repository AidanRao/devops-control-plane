import { describe, expect, it, vi } from 'vitest'
import {
  formatAbsoluteTime,
  formatChartTime,
  formatRelative,
  parseServerTime,
} from './time'

describe('shared time helpers', () => {
  it('parses timezone-less backend timestamps as UTC', () => {
    expect(parseServerTime('2026-06-28T12:00:00')).toBe(
      new Date('2026-06-28T12:00:00Z').getTime(),
    )
  })

  it('keeps timestamps with explicit timezone unchanged', () => {
    expect(parseServerTime('2026-06-28T12:00:00+08:00')).toBe(
      new Date('2026-06-28T12:00:00+08:00').getTime(),
    )
  })

  it('returns an empty display marker for invalid values', () => {
    expect(formatAbsoluteTime(null)).toBe('-')
    expect(formatChartTime('')).toBe('-')
  })

  it('formats relative time against the current clock', () => {
    vi.useFakeTimers()
    vi.setSystemTime(new Date('2026-06-28T12:01:30Z'))

    expect(formatRelative('2026-06-28T12:00:00')).toBe('1m 前')

    vi.useRealTimers()
  })
})
