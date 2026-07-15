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
const overviewStylesSource = readFileSync(
  resolve(currentDir, '../../../widgets/service-detail/styles/serviceDetail.css'),
  'utf8',
)
const runtimeTabSource = readFileSync(
  resolve(currentDir, '../../../widgets/service-detail/ui/tabs/RuntimeTab.vue'),
  'utf8',
)
const deployTabSource = readFileSync(
  resolve(currentDir, '../../../widgets/service-detail/ui/tabs/DeployTab.vue'),
  'utf8',
)
const buildsTabSource = readFileSync(
  resolve(currentDir, '../../../widgets/service-detail/ui/tabs/BuildsTab.vue'),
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
    expect(overviewTabSource).toContain('最近构建')
    expect(overviewTabSource).toContain('最近发布')
    expect(overviewTabSource).toContain('overview-side-cards')
    expect(overviewTabSource).toContain('environment-overview-card')
    expect(overviewTabSource).toContain('查看日志')
    expect(overviewTabSource).toContain('发布记录')
    expect(overviewTabSource).toContain('重启')
    expect(overviewTabSource).toContain('更多操作')
    expect(overviewTabSource).toContain('environment-card-metrics')
    expect(overviewTabSource).toContain('CPU 使用率')
    expect(overviewTabSource).toContain('内存使用率')
    expect(overviewTabSource).not.toContain('ServiceLogs')
    expect(overviewTabSource).not.toContain('OverviewCards')
    expect(overviewTabSource).not.toContain('ElTable')
  })

  it('aligns environment resource metrics with the top information grid', () => {
    expect(overviewTabSource).toContain('environment-card-primary')
    expect(overviewStylesSource).toContain('.environment-card-primary')
    expect(overviewStylesSource).toContain('.environment-card-metrics')
    expect(overviewStylesSource).toContain('grid-template-columns: repeat(4, minmax(0, 1fr));')
    expect(overviewStylesSource).toContain('border: 1px solid #e5eaf4;')
  })

  it('stacks environment overview cards vertically', () => {
    expect(overviewStylesSource).toContain('.environment-overview-grid')
    expect(overviewStylesSource).toContain('grid-template-columns: minmax(0, 1fr);')
    expect(overviewStylesSource).not.toContain('repeat(auto-fit')
  })

  it('uses an environment list and detail flow in config', () => {
    expect(runtimeTabSource).toContain('运行环境')
    expect(runtimeTabSource).toContain('MonitorTab')
    expect(runtimeTabSource).toContain('LogsTab')
    expect(configTabSource).toContain('config-module-sidebar')
    expect(configTabSource).toContain('General')
    expect(configTabSource).toContain('Environment')
    expect(configTabSource).toContain("label: '网络'")
    expect(configTabSource).toContain('Build and Deployment')
    expect(configTabSource).toContain('Create Environment')
    expect(configTabSource).toContain('All Environments')
    expect(configTabSource).toContain('environment-table-row')
    expect(configTabSource).toContain('environment-detail-select')
    expect(configTabSource).toContain('v-for="environment in sortedEnabledEnvironments"')
    expect(configTabSource).not.toContain('v-for="environment in projectEnvironments"')
    expect(configTabSource).toContain('availableProjectEnvironments')
    expect(configTabSource).toContain('Create Pre-production Environment')
    expect(configTabSource).toContain('Import Variables')
    expect(configTabSource).toContain('importVariablesFromEnvironmentName')
    expect(configTabSource).toContain('Running Agent')
    expect(configTabSource).toContain("environmentName !== 'production'")
    expect(configTabSource).toContain('CircleArrowUp')
    expect(configTabSource).toContain('删除当前环境')
  })

  it('splits service settings into Vercel-like modules', () => {
    const configTemplateSource = configTabSource.slice(
      configTabSource.indexOf('<template>'),
      configTabSource.lastIndexOf('</template>'),
    )
    const generalStart = configTemplateSource.indexOf('data-settings-module="general"')
    const environmentStart = configTemplateSource.indexOf('data-settings-module="environment"')
    const networkStart = configTemplateSource.indexOf('data-settings-module="network"')
    const buildStart = configTemplateSource.indexOf('data-settings-module="build-and-deployment"')

    expect(generalStart).toBeGreaterThan(-1)
    expect(environmentStart).toBeGreaterThan(generalStart)
    expect(networkStart).toBeGreaterThan(environmentStart)
    expect(buildStart).toBeGreaterThan(networkStart)

    const generalModule = configTemplateSource.slice(generalStart, environmentStart)
    const environmentModule = configTemplateSource.slice(environmentStart, networkStart)
    const networkModule = configTemplateSource.slice(networkStart, buildStart)
    const buildModule = configTemplateSource.slice(buildStart)

    expect(generalModule).toContain('BasicInfoSection')
    expect(generalModule).toContain('HealthCheckSection')
    expect(generalModule).not.toContain('BuildSection')
    expect(generalModule).not.toContain('EnvironmentBasicSection')

    expect(environmentModule).toContain('environment-management')
    expect(environmentModule).toContain('EnvironmentBasicSection')
    expect(environmentModule).not.toContain('NetworkSection')
    expect(environmentModule).not.toContain('RuntimeSection')
    expect(environmentModule).toContain('PortsSection')
    expect(environmentModule).toContain('EnvSection')
    expect(environmentModule).toContain('VolumesSection')

    expect(networkModule).toContain('NetworkSection')
    expect(networkModule).toContain('network-global-scope')
    expect(networkModule).not.toContain('network-environment-switcher')
    expect(networkModule).not.toContain('RuntimeSection')

    expect(buildModule).toContain('BuildSection')
    expect(buildModule).not.toContain('environment-management')
  })

  it('keeps config-only styles inside the config tab component', () => {
    expect(configTabSource).toContain('<style scoped>')
    expect(configTabSource).toContain('settings-config-content')
    expect(configTabSource).not.toContain('class="config-content"')
    expect(overviewStylesSource).not.toContain('.config-module-sidebar')
    expect(overviewStylesSource).not.toContain('.config-module-nav-item')
    expect(overviewStylesSource).not.toContain('.config-module-panel')
    expect(overviewStylesSource).not.toContain('.environment-management')
  })

  it('puts rollback on deployments instead of builds', () => {
    expect(deployTabSource).toContain('回滚到此版本')
    expect(buildsTabSource).not.toContain('回滚')
  })
})
