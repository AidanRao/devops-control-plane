import { describe, expect, it } from 'vitest'
import { readFileSync } from 'node:fs'
import { dirname, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'

const currentDir = dirname(fileURLToPath(import.meta.url))
const componentSource = readFileSync(resolve(currentDir, 'ServiceDetailPage.vue'), 'utf8')
const serviceApiSource = readFileSync(
  resolve(currentDir, '../../../entities/service/api/serviceApi.ts'),
  'utf8',
)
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
const createDeploymentModalSource = readFileSync(
  resolve(currentDir, '../../../features/deployment-create/ui/CreateDeploymentModal.vue'),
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
const buildMachineSource = readFileSync(
  resolve(currentDir, '../../../features/services/config/ui/BuildMachineSection.vue'),
  'utf8',
)
const gitRepositorySource = readFileSync(
  resolve(currentDir, '../../../features/services/config/ui/GitRepositorySection.vue'),
  'utf8',
)
const buildSettingsSource = readFileSync(
  resolve(currentDir, '../../../features/services/config/ui/BuildSettingsSection.vue'),
  'utf8',
)
const branchTrackingSource = readFileSync(
  resolve(currentDir, '../../../features/services/config/ui/BranchTrackingSection.vue'),
  'utf8',
)
const deliveryTabSource = readFileSync(
  resolve(currentDir, '../../../widgets/service-detail/ui/tabs/DeliveryTab.vue'),
  'utf8',
)
const deliveryDetailSource = readFileSync(
  resolve(currentDir, '../../delivery-detail/ui/DeliveryDetailPage.vue'),
  'utf8',
)
const deliveryRedeploySource = readFileSync(
  resolve(currentDir, '../../../features/delivery-actions/ui/DeliveryRedeployModal.vue'),
  'utf8',
)
const deliveryRollbackSource = readFileSync(
  resolve(currentDir, '../../../features/delivery-actions/ui/DeliveryRollbackModal.vue'),
  'utf8',
)
const githubRepositoryPickerSource = readFileSync(
  resolve(currentDir, '../../../features/github-app/ui/GitHubRepositoryPicker.vue'),
  'utf8',
)

describe('ServiceDetailPage tab information architecture', () => {
  it('uses cache-first loading and a dedicated live refresh endpoint', () => {
    expect(serviceApiSource).toContain('/container/refresh')
    expect(serviceApiSource).toContain('http.post<ContainerStatus>')
    expect(componentSource).toContain('refreshContainerStatus(false, true)')
    expect(componentSource).toContain('refreshContainerStatusLive')
    expect(componentSource).toContain(
      'if (!force && environmentName === selectedEnvironmentName.value) containerStatus.value = null',
    )
    expect(componentSource).toContain('refreshContainerStatus(false, true, environmentName)')
    expect(componentSource).toContain("activeTab.value === 'runtime'")
    expect(componentSource).toContain(
      'containerStatus.value = environmentStatuses.value[selectedEnvironmentName.value] ?? null',
    )
  })

  it('loads image build branches only after opening the builds tab', () => {
    const loadStart = componentSource.indexOf('async function load()')
    const loadEnd = componentSource.indexOf('async function loadImageBuilds', loadStart)
    const loadSource = componentSource.slice(loadStart, loadEnd)
    const tabWatcherStart = componentSource.indexOf('watch(activeTab')
    const tabWatcherEnd = componentSource.indexOf('</script>', tabWatcherStart)
    const tabWatcherSource = componentSource.slice(tabWatcherStart, tabWatcherEnd)

    expect(loadSource).not.toContain('loadImageBuildBranches(')
    expect(loadSource).not.toContain('fetchImageBuildBranches(')
    expect(loadSource).toContain(
      "activeTab.value === 'builds' ? ensureImageBuildBranches()",
    )
    expect(tabWatcherSource).toContain("if (tab === 'builds')")
    expect(tabWatcherSource).toContain('ensureImageBuildBranches()')
    expect(componentSource).toContain(
      'imageBuildBranches.value = await fetchImageBuildBranches(props.projectId, props.serviceId)',
    )
    expect(branchTrackingSource).not.toContain('fetchImageBuildBranches')
  })

  it('defers config-only metadata on overview', () => {
    const loadStart = componentSource.indexOf('async function load()')
    const loadEnd = componentSource.indexOf('async function ensureConfigMetadata', loadStart)
    const loadSource = componentSource.slice(loadStart, loadEnd)

    expect(loadSource).not.toContain('fetchProjectEnvironments(')
    expect(loadSource).not.toContain('fetchAgents(')
    expect(loadSource).not.toContain('fetchProjectNetworks(')
    expect(componentSource).toContain("activeTab.value === 'config' ? ensureConfigMetadata()")
    expect(componentSource).toContain("if (tab === 'config')")
  })

  it('uses delivery history and opens deployment creation in a modal', () => {
    expect(componentSource).toContain('<ElTabPane label="概览" name="overview">')
    expect(componentSource).not.toContain('<ElTabPane label="发布" name="deploy">')
    expect(componentSource).toContain('<ElTabPane label="构建" name="builds">')
    expect(componentSource).toContain('<ElTabPane label="运行情况" name="runtime"')
    expect(componentSource).toContain('<ElTabPane label="配置" name="config">')
    expect(componentSource).toContain('<ElTabPane label="Delivery" name="delivery">')
    expect(componentSource).toContain('<CreateDeploymentModal')
    expect(componentSource).toContain('@deploy="deploymentModalOpen = true"')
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
    expect(configTabSource).toContain("label: 'Network'")
    expect(configTabSource).toContain('Build and Deployment')
    expect(configTabSource).toContain('Create Environment')
    expect(configTabSource).toContain('All Environments')
    expect(configTabSource).toContain('environment-table-row')
    expect(configTabSource).toContain('environment-detail-select')
    expect(configTabSource).toContain('v-for="environment in sortedServiceEnvironments"')
    expect(configTabSource).not.toContain('v-for="environment in projectEnvironments"')
    expect(configTabSource).toContain('availableProjectEnvironments')
    expect(configTabSource).toContain('创建预发布环境')
    expect(configTabSource).toContain('Import Variables')
    expect(configTabSource).toContain('importVariablesFromEnvironmentName')
    expect(configTabSource).toContain('Running Machine')
    expect(configTabSource).toContain("environmentName !== 'production'")
    expect(configTabSource).toContain('UiEnvironmentBadge')
    expect(configTabSource).toContain('删除当前环境')
    expect(configTabSource).toContain('BranchTrackingSection')
    expect(branchTrackingSource).toContain('Branch is not')
    expect(branchTrackingSource).toContain('Branch not in')
    expect(branchTrackingSource).toContain('multiple')
    expect(branchTrackingSource).not.toContain('append-to=".ui-sheet"')
    expect(branchTrackingSource).toContain('font-size: 14px;')
    expect(branchTrackingSource).toContain('font-size: 13px;')
  })

  it('shows paginated environment-level delivery records and audit details', () => {
    expect(componentSource).toContain("'delivery'")
    expect(deliveryTabSource).toContain('All branches')
    expect(deliveryTabSource).toContain('All Environments')
    expect(deliveryTabSource).toContain('UiMultiSelect')
    expect(deliveryTabSource).not.toContain('All statuses')
    expect(deliveryTabSource).toContain('v-model="selectedBranch"')
    expect(deliveryTabSource).toContain('v-model="selectedEnvironment"')
    expect(deliveryTabSource.indexOf('label="All branches"')).toBeLessThan(
      deliveryTabSource.indexOf('v-for="branch in facets.branches"'),
    )
    expect(deliveryTabSource.indexOf('label="All Environments"')).toBeLessThan(
      deliveryTabSource.indexOf('v-for="environment in facets.environments"'),
    )
    expect(deliveryTabSource).toContain('selectedBranch.value === ALL_BRANCHES_OPTION')
    expect(deliveryTabSource).toContain('selectedEnvironment.value === ALL_ENVIRONMENTS_OPTION')
    expect(deliveryTabSource).toContain("'Ready',\n  'Error',\n  'Running',\n  'Pending',")
    expect(deliveryTabSource).toContain('color: STATUS_COLORS[status]')
    expect(deliveryTabSource).toContain('grid-template-columns: minmax(190px, 1fr) 180px')
    expect(deliveryTabSource).toContain('box-sizing: border-box;')
    expect(deliveryTabSource).toContain('min-width: 1140px;')
    expect(deliveryTabSource).toContain('min-height: 58px;')
    expect(deliveryTabSource).toContain(
      'grid-template-columns: minmax(200px, 1fr) 120px 156px 568px 38px;',
    )
    expect(deliveryTabSource).toContain(
      'grid-template-columns: minmax(0, 260px) 132px 152px;',
    )
    expect(deliveryTabSource).toContain("'has-records': records.length")
    expect(deliveryTabSource).toContain('.delivery-list.has-records')
    expect(deliveryTabSource).toContain('width: fit-content;')
    expect(deliveryTabSource).toContain('justify-self: start;')
    expect(deliveryTabSource).toContain(':current="currentRecordIds.has(record.id)"')
    expect(componentSource).toContain(':environment-statuses="deliveryEnvironmentStatuses"')
    expect(componentSource).toContain(':github-repository-full-name="service?.build.github_repository_full_name ||')
    expect(deliveryTabSource).toContain('githubCommitUrl(githubRepositoryFullName, record.source.commit_sha)')
    expect(deliveryTabSource).toContain("githubBranchUrl(githubRepositoryFullName, record.source.branch || '')")
    expect(deliveryTabSource).toContain('shortCommitSha(record.source.commit_sha)')
    expect(deliveryTabSource).toContain("record.trigger_type === 'push'")
    expect(deliveryTabSource).toContain('source_delivery_target_id')
    expect(deliveryTabSource).toContain('sourceActionLabel(record)')
    expect(deliveryTabSource).toContain("name: 'delivery-detail'")
    expect(deliveryTabSource).toContain('@keydown.stop')
    expect(deliveryTabSource).toContain('@click.stop')
    expect(deliveryTabSource).toContain(':metadata="record.source.github_metadata"')
    expect(deliveryTabSource).not.toContain('record.github_username')
    expect(deliveryTabSource).toContain('Create Deployment')
    expect(deliveryTabSource).toContain("settings: 'build-and-deployment'")
    expect(deliveryTabSource).toContain('deliveryTargetId: record.id')
    expect(deliveryTabSource).toContain(':page-size="PAGE_SIZE"')
    expect(deliveryDetailSource).toContain('Deployment Details')
    expect(deliveryDetailSource).toContain('Settings')
    expect(deliveryDetailSource).toContain('<strong>Build</strong>')
    expect(deliveryDetailSource).toContain('<strong>Deployment</strong>')
    expect(deliveryDetailSource).not.toContain('Domains')
    expect(deliveryDetailSource).toContain('Deployment actions')
    expect(deliveryDetailSource).toContain('Redeploy')
    expect(deliveryRedeploySource).toContain('Use existing image')
    expect(deliveryRedeploySource).toContain('<Tag :size="17"')
    expect(deliveryRedeploySource).not.toContain('{{ record.source.digest }}')
    expect(deliveryDetailSource).toContain('Reused existing image')
    expect(deliveryDetailSource).toContain('Build Machine')
    expect(deliveryDetailSource).toContain('Running Machine')
    expect(deliveryDetailSource).toContain('shortCommitSha(record.source.commit_sha)')
    expect(deliveryDetailSource).not.toContain('{{ record.source.commit_sha }}')
    expect(deliveryDetailSource).toContain(':disabled="actionsLocked || actionBusy"')
    expect(deliveryTabSource).toContain('Rollback')
    expect(deliveryTabSource).toContain('UiMenuSeparator')
    expect(deliveryTabSource).toContain('Inspect Deployment')
    expect(deliveryTabSource).toContain('This Deployment Is Already In')
    expect(deliveryTabSource).toContain('@click.stop')
    expect(deliveryRollbackSource).toContain('Use latest configuration')
    expect(deliveryRollbackSource).toContain('<Tag :size="15"')
    expect(deliveryRollbackSource).not.toContain('preview.current.source.digest')
    expect(deliveryRollbackSource).not.toContain('preview.target.source.digest')
    expect(deliveryRollbackSource).toContain('Use configuration from this deployment')
    expect(deliveryRollbackSource).toContain("ref<RollbackConfigStrategy>('latest')")
    expect(configTabSource).toContain('route.query.settings')
  })

  it('splits service settings into Vercel-like modules', () => {
    const configTemplateSource = configTabSource.slice(
      configTabSource.indexOf('<template>'),
      configTabSource.lastIndexOf('</template>'),
    )
    const generalStart = configTemplateSource.indexOf('data-settings-module="general"')
    const environmentStart = configTemplateSource.indexOf('data-settings-module="environment"')
    const networkStart = configTemplateSource.indexOf('data-settings-module="network"')
    const healthStart = configTemplateSource.indexOf('data-settings-module="health-check"')
    const buildStart = configTemplateSource.indexOf('data-settings-module="build-and-deployment"')

    expect(generalStart).toBeGreaterThan(-1)
    expect(environmentStart).toBeGreaterThan(generalStart)
    expect(networkStart).toBeGreaterThan(environmentStart)
    expect(healthStart).toBeGreaterThan(networkStart)
    expect(buildStart).toBeGreaterThan(healthStart)

    const generalModule = configTemplateSource.slice(generalStart, environmentStart)
    const environmentModule = configTemplateSource.slice(environmentStart, networkStart)
    const networkModule = configTemplateSource.slice(networkStart, healthStart)
    const healthModule = configTemplateSource.slice(healthStart, buildStart)
    const buildModule = configTemplateSource.slice(buildStart)

    expect(generalModule).toContain('BasicInfoSection')
    expect(generalModule).not.toContain('HealthCheckSection')
    expect(generalModule).not.toContain('BuildMachineSection')
    expect(generalModule).not.toContain('EnvironmentBasicSection')

    expect(environmentModule).toContain('environment-management')
    expect(environmentModule).toContain('EnvironmentBasicSection')
    expect(environmentModule).not.toContain('NetworkSection')
    expect(environmentModule).not.toContain('RuntimeSection')
    expect(environmentModule).toContain('PortsSection')
    expect(environmentModule).toContain('EnvSection')
    expect(environmentModule).toContain('VolumesSection')
    expect(healthModule).toContain('HealthCheckSection')

    expect(networkModule).toContain('NetworkSection')
    expect(networkModule).toContain('network-global-scope')
    expect(networkModule).not.toContain('network-environment-switcher')
    expect(networkModule).not.toContain('RuntimeSection')

    const machineStart = buildModule.indexOf('BuildMachineSection')
    const repositoryStart = buildModule.indexOf('GitRepositorySection')
    const settingsStart = buildModule.indexOf('BuildSettingsSection')
    expect(machineStart).toBeGreaterThan(-1)
    expect(repositoryStart).toBeGreaterThan(machineStart)
    expect(settingsStart).toBeGreaterThan(repositoryStart)
    expect(buildModule).not.toContain('environment-management')
  })

  it('keeps GitHub App and advanced build details focused', () => {
    expect(buildMachineSource).toContain('Build Machine')
    expect(gitRepositorySource).toContain('Git Repository')
    expect(gitRepositorySource).not.toContain('defaultGitBranch')
    expect(gitRepositorySource).not.toContain('默认构建分支')
    expect(gitRepositorySource).not.toContain('Webhook URL')
    expect(gitRepositorySource).not.toContain('Webhook 自动配置')
    expect(buildSettingsSource).toContain('Build Settings')
    expect(buildSettingsSource).toContain('Root Directory')
    expect(buildSettingsSource).toContain('Dockerfile Path')
    expect(buildSettingsSource).toContain('Advanced Build Settings')
    expect(buildSettingsSource).toContain('const expandedSections = ref<string[]>([])')
    expect(buildSettingsSource).toContain('v-if="form.multiPlatformBuildEnabled"')
    expect(githubRepositoryPickerSource).toContain("event.data?.type !== 'devops-control-plane:github-app-installed'")
    expect(githubRepositoryPickerSource).toContain('await loadInstallations(installationId)')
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

  it('moves creation into a source-switching deployment modal', () => {
    expect(createDeploymentModalSource).toContain('Git Repository')
    expect(createDeploymentModalSource).toContain('Container Image')
    expect(createDeploymentModalSource).toContain('Create ${activeEnvironment.value} Deployment')
    expect(buildsTabSource).not.toContain('回滚')
  })
})
