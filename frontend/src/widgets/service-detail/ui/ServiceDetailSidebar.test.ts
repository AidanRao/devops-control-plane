import { describe, expect, it } from 'vitest'
import { readFileSync } from 'node:fs'
import { dirname, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'

const currentDir = dirname(fileURLToPath(import.meta.url))
const componentSource = readFileSync(resolve(currentDir, 'ServiceDetailSidebar.vue'), 'utf8')

describe('ServiceDetailSidebar layout contract', () => {
  it('binds the copy button to the actual Element Plus copy icon', () => {
    expect(componentSource).toContain('import { DocumentCopy')
    expect(componentSource).toContain(':icon="DocumentCopy"')
    expect(componentSource).not.toContain('icon="Copy"')
  })

  it('allows repository addresses to wrap instead of truncating them', () => {
    expect(componentSource).toContain('class="info-value mono wrap-anywhere"')
    expect(componentSource).not.toContain('info-value mono truncate')
  })

  it('keeps runtime configuration rows compact and single-line', () => {
    expect(componentSource).toContain('class="sidebar-config-list"')
    expect(componentSource).toContain('class="sidebar-config-row"')
    expect(componentSource).not.toContain('class="config-item"')
    expect(componentSource).not.toContain('class="config-label"')
    expect(componentSource).not.toContain('class="config-value"')
    expect(componentSource).toContain('grid-template-columns: 88px minmax(0, 1fr) 16px')
    expect(componentSource).toContain('min-height: 28px')
    expect(componentSource).toContain('text-align: right')
  })

  it('aligns basic information labels with their values', () => {
    expect(componentSource).toContain('grid-template-columns: 64px minmax(0, 1fr)')
    expect(componentSource).toContain('align-items: baseline')
    expect(componentSource).not.toContain('padding-top: 2px')
  })

  it('lets the overview tab own scrolling for the preview column', () => {
    expect(componentSource).toContain('width: 100%')
    expect(componentSource).toContain('min-height: 0')
    expect(componentSource).not.toContain('height: 100%')
    expect(componentSource).not.toContain('overflow-y: auto')
    expect(componentSource).not.toContain('overscroll-behavior: contain')
  })
})
