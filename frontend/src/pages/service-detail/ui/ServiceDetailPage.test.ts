import { describe, expect, it } from 'vitest'
import { readFileSync } from 'node:fs'
import { dirname, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'

const currentDir = dirname(fileURLToPath(import.meta.url))
const frontendSrc = resolve(currentDir, '../../..')
const componentSource = readFileSync(resolve(currentDir, 'ServiceDetailPage.vue'), 'utf8')
const routerSource = readFileSync(resolve(frontendSrc, 'app/router/index.ts'), 'utf8')
const navSource = readFileSync(
  resolve(frontendSrc, 'widgets/service-detail/ui/ServicePageNav.vue'),
  'utf8',
)
const topBarSource = readFileSync(
  resolve(frontendSrc, 'widgets/service-detail/ui/ServiceTopBar.vue'),
  'utf8',
)
const switcherSource = readFileSync(
  resolve(frontendSrc, 'widgets/service-detail/ui/ServiceContextSwitcher.vue'),
  'utf8',
)
const settingsSource = readFileSync(
  resolve(frontendSrc, 'widgets/service-detail/ui/pages/ServiceSettingsPage.vue'),
  'utf8',
)
const settingsLoadingSource = readFileSync(
  resolve(frontendSrc, 'widgets/service-detail/ui/ServiceSettingsLoadingState.vue'),
  'utf8',
)
const deliverySource = readFileSync(
  resolve(frontendSrc, 'widgets/service-detail/ui/pages/ServiceDeliveryPage.vue'),
  'utf8',
)
const sidebarSource = readFileSync(
  resolve(frontendSrc, 'widgets/sidebar/ui/Sidebar.vue'),
  'utf8',
)
const tokensSource = readFileSync(resolve(frontendSrc, 'app/styles/ui-tokens.css'), 'utf8')

describe('Service detail routed information architecture', () => {
  it('defines dedicated service pages and redirects the service root to Overview', () => {
    expect(routerSource).toContain("path: '/projects/:projectId/services/:serviceId'")
    expect(routerSource).toContain("redirect: to => ({ name: 'service-overview', params: to.params })")
    expect(routerSource).toContain("path: 'overview'")
    expect(routerSource).toContain("name: 'service-overview'")
    expect(routerSource).toContain("path: 'delivery'")
    expect(routerSource).toContain("name: 'service-delivery'")
    expect(routerSource).toContain("path: 'builds'")
    expect(routerSource).toContain("name: 'service-builds'")
    expect(routerSource).toContain("path: 'runtime'")
    expect(routerSource).toContain("name: 'service-runtime'")
    expect(routerSource).toContain("path: 'settings'")
    expect(routerSource).toContain("name: 'service-settings'")
    expect(routerSource).not.toContain("name: 'service-detail'")
  })

  it('renders child pages through RouterView instead of Element Plus tabs', () => {
    expect(componentSource).toContain('<RouterView v-slot="{ Component }">')
    expect(componentSource).toContain('<ServiceTopBar')
    expect(componentSource).toContain('<ServicePageNav')
    expect(componentSource).not.toContain('ElTabs')
    expect(componentSource).not.toContain('ElTabPane')
    expect(componentSource).not.toContain('ServiceHeader')
    expect(componentSource).toContain("route.name === 'service-overview'")
    expect(componentSource).toContain("route.name === 'service-settings'")
  })

  it('uses English route links for all service pages', () => {
    expect(navSource).toContain("{ label: 'Overview', name: 'service-overview' }")
    expect(navSource).toContain("{ label: 'Delivery', name: 'service-delivery' }")
    expect(navSource).toContain("{ label: 'Builds', name: 'service-builds' }")
    expect(navSource).toContain("{ label: 'Runtime', name: 'service-runtime' }")
    expect(navSource).toContain("{ label: 'Settings', name: 'service-settings', query: { tab: 'general' } }")
  })

  it('loads route-specific data instead of every service module eagerly', () => {
    expect(componentSource).toContain("route.name === 'service-overview'")
    expect(componentSource).toContain("route.name === 'service-builds'")
    expect(componentSource).toContain("route.name === 'service-runtime'")
    expect(componentSource).toContain("route.name === 'service-settings'")
    expect(componentSource).toContain('await loadActivePage()')
    expect(componentSource).toContain('await ensureConfigMetadata()')
    expect(componentSource).toContain('await ensureImageBuildBranches()')
  })
})

describe('Service top bar and context switchers', () => {
  it('shares an exact 72px shell header token with the sidebar', () => {
    expect(tokensSource).toContain('--app-shell-header-height: 72px;')
    expect(sidebarSource).toContain('height: var(--app-shell-header-height);')
    expect(topBarSource).toContain('height: var(--app-shell-header-height);')
    expect(topBarSource).toContain('min-height: var(--app-shell-header-height);')
  })

  it('shows project/service context and the centered route location', () => {
    expect(topBarSource).toContain('service-top-bar-context')
    expect(topBarSource).toContain('service-top-bar-separator')
    expect(topBarSource).toContain('service-top-bar-location')
    expect(topBarSource).toContain('grid-template-columns: minmax(0, 1fr) auto minmax(0, 1fr)')
    expect(componentSource).toContain('`Settings / ${SETTINGS_TABS[activeSettingsTab.value]}`')
  })

  it('implements search, separate current-item clear controls, Escape, and Create Service', () => {
    expect(switcherSource).toContain('toLocaleLowerCase()')
    expect(switcherSource).toContain('@keydown.esc.stop="open = false"')
    expect(switcherSource).toContain('service-context-option-target')
    expect(switcherSource).toContain('service-context-option-clear')
    expect(switcherSource).toContain('aria-label="返回上一级"')
    expect(switcherSource).toContain("emit('clear')")
    expect(topBarSource).toContain('footer-label="Create Service"')
    expect(topBarSource).toContain(':footer-disabled="!canWrite"')
    expect(componentSource).toContain("name: 'service-overview'")
    expect(componentSource).toContain("name: 'project-detail'")
    expect(componentSource).toContain("name: 'projects'")
    expect(componentSource).toContain("window.open(target.href, '_blank', 'noopener,noreferrer')")
    expect(switcherSource).not.toContain('.service-context-option.is-selected {')
    expect(switcherSource).toContain('.service-context-trigger-icon {')
    expect(switcherSource).toContain('opacity: 1;')
  })
})

describe('Service settings routing', () => {
  it('keeps the real Settings shell and skeletonizes only module data', () => {
    expect(componentSource).toContain("v-else-if=\"route.name === 'service-settings'\"")
    expect(componentSource).toContain(':initial-loading="pageInitialLoading"')
    expect(settingsSource).toContain(':aria-busy="initialLoading"')
    expect(settingsSource).toContain('<ServiceSettingsLoadingState')
    expect(settingsLoadingSource).toContain('服务名称')
    expect(settingsLoadingSource).toContain('Running Machine')
    expect(settingsLoadingSource).toContain('服务网络')
    expect(settingsLoadingSource).toContain('检查端口')
    expect(settingsLoadingSource).toContain('构建状态')
  })

  it('normalizes missing or invalid Settings tabs to General without parsing legacy settings', () => {
    expect(componentSource).toContain("tab: 'general'")
    expect(componentSource).not.toContain('query.settings')
    expect(settingsSource).toContain('route.query.tab')
    expect(settingsSource).not.toContain('route.query.settings')
  })

  it('uses left-side query-driven settings modules', () => {
    expect(settingsSource).toContain('class="settings-module-sidebar"')
    expect(settingsSource).toContain('class="settings-module-nav-item"')
    expect(settingsSource).toContain("{ key: 'general', label: 'General' }")
    expect(settingsSource).toContain("{ key: 'environments', label: 'Environments' }")
    expect(settingsSource).toContain("{ key: 'network', label: 'Network' }")
    expect(settingsSource).toContain("{ key: 'health-check', label: 'Health Check' }")
    expect(settingsSource).toContain("{ key: 'build-and-deployment', label: 'Build and Deployment' }")
    expect(settingsSource).toContain("query: { tab: module }")
    expect(settingsSource).toContain('grid-template-columns: 220px minmax(0, 1fr)')
  })

  it('keeps environment details addressable and links Delivery settings correctly', () => {
    expect(settingsSource).toContain('route.query.env')
    expect(settingsSource).toContain('environmentView')
    expect(componentSource).toContain("query: { tab: 'environments', env: environmentName }")
    expect(deliverySource).toContain("name: 'service-settings'")
    expect(deliverySource).toContain("query: { tab: 'build-and-deployment' }")
  })

  it('guards dirty Settings navigation before changing tabs or routes', () => {
    expect(componentSource).toContain('onBeforeRouteUpdate')
    expect(componentSource).toContain('onBeforeRouteLeave')
    expect(componentSource).toContain('confirmSettingsNavigation')
    expect(componentSource).toContain('放弃未保存的设置？')
  })
})
