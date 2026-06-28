const EMPTY_TIME = '-'

export function parseServerTime(iso?: string | null): number {
  if (!iso) return Number.NaN

  const value = iso.trim()
  if (!value) return Number.NaN

  const hasTimezone = /(?:Z|[+-]\d{2}:\d{2})$/i.test(value)
  const normalized = hasTimezone ? value : `${value}Z`
  return new Date(normalized).getTime()
}

export function formatRelative(iso?: string | null): string {
  if (!iso) return '—'
  const t = parseServerTime(iso)
  if (Number.isNaN(t)) return '—'
  const diffMs = Date.now() - t
  if (diffMs < 0) return '刚刚'
  const s = Math.floor(diffMs / 1000)
  if (s < 5) return '刚刚'
  if (s < 60) return `${s}s 前`
  const m = Math.floor(s / 60)
  if (m < 60) return `${m}m 前`
  const h = Math.floor(m / 60)
  if (h < 24) return `${h}h 前`
  const d = Math.floor(h / 24)
  return `${d}d 前`
}

export function heartbeatLevel(iso?: string | null): 'green' | 'yellow' | 'red' {
  if (!iso) return 'red'
  const t = parseServerTime(iso)
  if (Number.isNaN(t)) return 'red'
  const diffMs = Date.now() - t
  if (diffMs < 30_000) return 'green'
  if (diffMs < 120_000) return 'yellow'
  return 'red'
}

export function formatAbsoluteTime(value?: string | null): string {
  const t = parseServerTime(value)
  if (Number.isNaN(t)) return EMPTY_TIME
  return new Date(t).toLocaleString()
}

export function formatDateTime(value?: string | null): string {
  const t = parseServerTime(value)
  if (Number.isNaN(t)) return EMPTY_TIME
  return new Date(t).toLocaleString('zh-CN', {
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
    second: '2-digit',
  })
}

export function formatChartTime(value?: string | null): string {
  const t = parseServerTime(value)
  if (Number.isNaN(t)) return EMPTY_TIME
  return new Date(t).toLocaleTimeString('zh-CN', {
    hour: '2-digit',
    minute: '2-digit',
    second: '2-digit',
  })
}
