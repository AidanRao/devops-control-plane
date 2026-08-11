import { describe, expect, it } from 'vitest'
import { readFileSync } from 'node:fs'
import { dirname, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'

const currentDir = dirname(fileURLToPath(import.meta.url))
const componentSource = readFileSync(resolve(currentDir, 'ServiceOverviewPage.vue'), 'utf8')
const stylesSource = readFileSync(resolve(currentDir, '../../styles/serviceDetail.css'), 'utf8')

describe('ServiceOverviewPage environment source metadata', () => {
  it('keeps the real overview layout visible and skeletonizes only loading data', () => {
    expect(componentSource).toContain(':aria-busy="initialLoading"')
    expect(componentSource).toContain('v-for="environment in overviewEnvironments"')
    expect(componentSource).toContain('CPU 使用率')
    expect(componentSource).toContain('最近发布')
    expect(componentSource).toContain('v-if="initialLoading" class="compact-table"')
    expect(componentSource).toContain('!initialLoading && !environments.length')
  })

  it('renders image build source after the port cell when container metadata exists', () => {
    expect(componentSource).toContain('imageBuildInfo(environment)')
    expect(componentSource).toContain('environment-port-cell')
    expect(componentSource).toContain('environment-source-cell')
    expect(componentSource).toContain('构建来源')
    expect(componentSource).toContain('sourceBranchLabel')
    expect(componentSource).toContain('sourceCommitMessage')
    expect(componentSource).not.toContain('sourceCommitLabel')
    expect(componentSource).not.toContain('<span>分支</span>')
    expect(componentSource).toContain('GitCommitHorizontal')
    expect(componentSource).not.toContain('{{ sourceCommitLabel(environment) }}')
    expect(componentSource.indexOf('environment-port-cell')).toBeLessThan(
      componentSource.indexOf('environment-source-cell'),
    )
  })

  it('styles source as compact branch and message text', () => {
    expect(stylesSource).toContain('.environment-source-cell')
    expect(stylesSource).toContain('.environment-source-row')
    expect(stylesSource).toContain('.environment-source-pill')
    expect(stylesSource).toContain('.environment-source-message')
  })

  it('marks stale snapshots and shows their sample time', () => {
    expect(componentSource).toContain('sampledAtLabel')
    expect(componentSource).toContain('更新于')
    expect(componentSource).toContain('数据已过期')
    expect(componentSource).toContain('is_stale')
    expect(stylesSource).toContain('.environment-status-meta')
  })
})
