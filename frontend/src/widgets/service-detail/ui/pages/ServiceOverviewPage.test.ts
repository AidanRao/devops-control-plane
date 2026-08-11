import { describe, expect, it } from 'vitest'
import { readFileSync } from 'node:fs'
import { dirname, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'

const currentDir = dirname(fileURLToPath(import.meta.url))
const componentSource = readFileSync(resolve(currentDir, 'ServiceOverviewPage.vue'), 'utf8')
const stylesSource = readFileSync(resolve(currentDir, '../../styles/serviceDetail.css'), 'utf8')

function styleBlock(selector: string) {
  const start = stylesSource.indexOf(selector)
  const end = stylesSource.indexOf('}', start)
  return stylesSource.slice(start, end + 1)
}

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
    expect(componentSource).toContain('<span>Source</span>')
    expect(componentSource).toContain('sourceBranchLabel')
    expect(componentSource).toContain('sourceCommitLabel')
    expect(componentSource).toContain('sourceCommitMessage')
    expect(componentSource).not.toContain('<span>分支</span>')
    expect(componentSource).toContain('GitCommitHorizontal')
    expect(componentSource).toContain('{{ sourceCommitLabel(environment) }}')
    expect(componentSource.indexOf('environment-port-cell')).toBeLessThan(
      componentSource.indexOf('environment-source-cell'),
    )
  })

  it('keeps branch and short commit together above the commit message', () => {
    expect(componentSource).toContain("commit_sha?.trim().slice(0, 8)")
    expect(componentSource.indexOf('{{ sourceBranchLabel(environment) }}')).toBeLessThan(
      componentSource.indexOf('{{ sourceCommitLabel(environment) }}'),
    )
    expect(componentSource.indexOf('{{ sourceCommitLabel(environment) }}')).toBeLessThan(
      componentSource.indexOf('{{ sourceCommitMessage(environment) }}'),
    )
    expect(stylesSource).toContain('.environment-source-cell')
    expect(stylesSource).toContain('.environment-source-row')
    expect(stylesSource).toContain('.environment-source-pill')
    expect(stylesSource).toContain('.environment-source-commit')
    expect(stylesSource).toContain('.environment-source-message')
  })

  it('prefers the deployment tag and removes registry path from the overview image', () => {
    expect(componentSource).toContain('const image = deployment?.resolved_image')
    expect(componentSource).toContain('`${props.service.image_repository}:${deployment.image_tag}`')
    expect(componentSource).toContain("return image.split('/').pop() || image")
  })

  it('uses one outer card with section dividers instead of nested bordered panels', () => {
    expect(stylesSource).toContain('.environment-overview-card')
    expect(styleBlock('.service-detail-page .environment-card-primary')).toContain(
      'border-bottom: 1px solid #e5e7eb;',
    )
    expect(styleBlock('.service-detail-page .environment-card-primary')).not.toContain(
      'border: 1px solid',
    )
    expect(styleBlock('.service-detail-page .environment-card-metrics')).not.toContain(
      'border: 1px solid',
    )
  })

  it('marks stale snapshots and shows their sample time', () => {
    expect(componentSource).toContain('sampledAtLabel')
    expect(componentSource).toContain('更新于')
    expect(componentSource).toContain('数据已过期')
    expect(componentSource).toContain('is_stale')
    expect(stylesSource).toContain('.environment-status-meta')
  })
})
