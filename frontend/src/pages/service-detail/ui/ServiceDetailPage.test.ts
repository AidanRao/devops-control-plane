import { describe, expect, it } from 'vitest'
import { readFileSync } from 'node:fs'
import { dirname, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'

const currentDir = dirname(fileURLToPath(import.meta.url))
const componentSource = readFileSync(resolve(currentDir, 'ServiceDetailPage.vue'), 'utf8')
const stylesheetSource = readFileSync(
  resolve(currentDir, '../../../widgets/service-detail/styles/serviceDetail.css'),
  'utf8',
)
const logsTabSource = readFileSync(
  resolve(currentDir, '../../../widgets/service-detail/ui/tabs/LogsTab.vue'),
  'utf8',
)
const logsComponentSource = readFileSync(
  resolve(currentDir, '../../../widgets/service-detail/ui/ServiceLogs.vue'),
  'utf8',
)

describe('ServiceDetailPage overview layout contract', () => {
  it('keeps the preview cards inside the overview tab content', () => {
    const overviewPaneStart = componentSource.indexOf('<ElTabPane label="概览" name="overview">')
    const overviewPaneEnd = componentSource.indexOf('</ElTabPane>', overviewPaneStart)
    const sidebar = componentSource.indexOf('<ServiceDetailSidebar')

    expect(overviewPaneStart).toBeGreaterThan(-1)
    expect(overviewPaneEnd).toBeGreaterThan(overviewPaneStart)
    expect(sidebar).toBeGreaterThan(overviewPaneStart)
    expect(sidebar).toBeLessThan(overviewPaneEnd)
    expect(componentSource).not.toContain('v-if="activeTab === \'overview\'"')
  })

  it('lays out overview content with a right preview column below the tab line', () => {
    expect(componentSource).toContain('class="overview-tab-layout"')
    expect(componentSource).toContain('class="overview-main"')
    expect(stylesheetSource).toContain('.service-detail-page .overview-tab-layout')
    expect(stylesheetSource).toContain('grid-template-columns: minmax(0, 1fr) 320px')
  })
})

describe('ServiceDetailPage logs layout contract', () => {
  it('lets the logs tab fill the available content height', () => {
    expect(componentSource).toContain('class="service-detail-logs-pane"')
    expect(stylesheetSource).toContain('.service-detail-page .service-detail-logs-pane')
    expect(stylesheetSource).toContain('.service-detail-page .logs-content')
    expect(logsTabSource).toContain(':fill="true"')
    expect(logsComponentSource).toContain('logs-wrapper--fill')
    expect(logsComponentSource).toContain('max-height: none')
  })
})
