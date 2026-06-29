import { describe, expect, it } from 'vitest'
import { readFileSync } from 'node:fs'
import { dirname, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'

const currentDir = dirname(fileURLToPath(import.meta.url))
const componentSource = readFileSync(resolve(currentDir, 'ServiceDetailPage.vue'), 'utf8')
const overviewTabSource = readFileSync(
  resolve(currentDir, '../../../widgets/service-detail/ui/tabs/OverviewTab.vue'),
  'utf8',
)
const runtimeTabSource = readFileSync(
  resolve(currentDir, '../../../widgets/service-detail/ui/tabs/RuntimeTab.vue'),
  'utf8',
)
const configTabSource = readFileSync(
  resolve(currentDir, '../../../widgets/service-detail/ui/tabs/ConfigTab.vue'),
  'utf8',
)

describe('ServiceDetailPage tab information architecture', () => {
  it('keeps the requested five tabs', () => {
    expect(componentSource).toContain('<ElTabPane label="概览" name="overview">')
    expect(componentSource).toContain('<ElTabPane label="发布" name="deploy">')
    expect(componentSource).toContain('<ElTabPane label="构建" name="builds">')
    expect(componentSource).toContain('<ElTabPane label="运行情况" name="runtime"')
    expect(componentSource).toContain('<ElTabPane label="配置" name="config">')
    expect(componentSource).not.toContain('label="日志"')
    expect(componentSource).not.toContain('label="资源监控"')
  })

  it('keeps overview environment-agnostic without logs or runtime sidebar', () => {
    const overviewPaneStart = componentSource.indexOf('<ElTabPane label="概览" name="overview">')
    const overviewPaneEnd = componentSource.indexOf('</ElTabPane>', overviewPaneStart)
    const overviewPane = componentSource.slice(overviewPaneStart, overviewPaneEnd)

    expect(overviewPane).toContain('<OverviewTab')
    expect(overviewPane).not.toContain('<ServiceDetailSidebar')
    expect(overviewPane).not.toContain('<LogsTab')
    expect(overviewPane).not.toContain('v-model="selectedEnvironmentName"')
    expect(overviewTabSource).toContain('环境概览')
    expect(overviewTabSource).toContain('最近构建')
    expect(overviewTabSource).toContain('最近发布')
    expect(overviewTabSource).not.toContain('ServiceLogs')
    expect(overviewTabSource).not.toContain('OverviewCards')
  })

  it('scopes environment selection to runtime and config', () => {
    expect(runtimeTabSource).toContain('运行环境')
    expect(runtimeTabSource).toContain('MonitorTab')
    expect(runtimeTabSource).toContain('LogsTab')
    expect(configTabSource).toContain('通用配置')
    expect(configTabSource).toContain('环境配置')
  })
})
