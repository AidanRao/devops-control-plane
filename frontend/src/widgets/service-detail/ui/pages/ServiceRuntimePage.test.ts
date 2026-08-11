import { describe, expect, it } from 'vitest'
import { readFileSync } from 'node:fs'
import { dirname, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'

const currentDir = dirname(fileURLToPath(import.meta.url))
const componentSource = readFileSync(resolve(currentDir, 'ServiceRuntimePage.vue'), 'utf8')
const stylesSource = readFileSync(resolve(currentDir, '../../styles/serviceDetail.css'), 'utf8')

describe('ServiceRuntimePage container overview card', () => {
  it('shows snapshot freshness and stale-state feedback', () => {
    expect(componentSource).toContain('数据更新于')
    expect(componentSource).toContain('数据已过期')
    expect(componentSource).toContain("containerStatus.data_source === 'live'")
    expect(componentSource).toContain('containerStatus.is_stale')
  })

  it('moves resource charts behind the monitor dialog', () => {
    expect(componentSource).toContain('monitorDialogVisible')
    expect(componentSource).toContain('monitorDialogOpened')
    expect(componentSource).toContain('<UiModal')
    expect(componentSource).toContain('@opened="monitorDialogOpened = true"')
    expect(componentSource).toContain('查看监控')
    expect(componentSource).toContain(':charts-only="true"')
    expect(componentSource).toContain(':active="monitorDialogOpened"')
  })

  it('shows node as id with optional remark and hides pids', () => {
    expect(componentSource).toContain('nodeLabel')
    expect(componentSource).toContain('selectedEnvironment.value?.remark')
    expect(componentSource).toContain('节点')
    expect(componentSource).not.toMatch(/PIDs?/i)
  })

  it('keeps detail facts concise without helper descriptions', () => {
    expect(componentSource).toContain('运行时长')
    expect(componentSource).toContain('启动时间')
    expect(componentSource).toContain("label: 'image'")
    expect(componentSource).not.toContain('镜像地址')
    expect(componentSource).toContain('启动命令')
    expect(componentSource).toContain('暴露端口')
    expect(componentSource).not.toContain('自启动后持续运行')
    expect(componentSource).not.toContain('容器启动时执行的命令')
    expect(componentSource).not.toContain('映射到主机端口')
  })

  it('keeps the overview copy and resource footer lightweight', () => {
    expect(componentSource).not.toContain('当前容器')
    expect(componentSource).not.toContain('服务对外提供稳定访问')
    expect(componentSource).not.toContain('cpuPercent')
    expect(componentSource).toContain('runtime-resource-group')
    expect(componentSource).toContain('class="runtime-resource-meter is-cpu"')
    expect(componentSource).toContain('class="runtime-resource-meter is-memory"')
    expect(componentSource).toContain('link')

    const cpuMeterStart = componentSource.indexOf('class="runtime-resource-meter is-cpu"')
    const memoryMeterStart = componentSource.indexOf('class="runtime-resource-meter is-memory"')
    const cpuMeterSource = componentSource.slice(cpuMeterStart, memoryMeterStart)
    expect(cpuMeterSource).not.toContain('runtime-mini-bar')
  })

  it('uses a left status panel with a right-side information card grid', () => {
    expect(componentSource).toContain('runtime-overview-layout')
    expect(componentSource).toContain('runtime-status-panel')
    expect(componentSource).toContain('runtime-status-health')
    expect(componentSource).toContain('runtime-status-uptime')
    expect(componentSource).toContain('runtime-info-grid')
    expect(componentSource).not.toContain("{ label: '运行时长'")
  })

  it('separates resource summary items with light dividers without large gaps', () => {
    expect(stylesSource).toContain('.runtime-resource-strip')
    expect(stylesSource).toContain('justify-content: space-between;')
    expect(stylesSource).toContain('.runtime-resource-group')
    expect(stylesSource).toContain('.runtime-resource-separator')
    expect(stylesSource).toContain('background: #e5edf6;')
    expect(stylesSource).not.toContain('grid-template-columns: auto minmax(280px, 50%) auto;')
  })

  it('shows only the image name and tag instead of the full registry address', () => {
    expect(componentSource).toContain('const imageLabel = computed(() => compactImageName')
    expect(componentSource).toContain('function compactImageName(value: string)')
    expect(componentSource).toContain("return parts[parts.length - 1] || value")
  })

  it('shows image build branch and commit info when container metadata is available', () => {
    expect(componentSource).toContain('imageBuildInfo')
    expect(componentSource).toContain('runtime-info-column')
    expect(componentSource).toContain('构建来源')
    expect(componentSource).toContain('runtime-build-row')
    expect(componentSource).toContain('runtime-build-pill')
    expect(componentSource).toContain('commit_info')
    expect(componentSource).toContain('git_branch')
    expect(componentSource).toContain('shortCommit')
  })

  it('keeps image build metadata in the right information column', () => {
    expect(stylesSource).toContain('.runtime-info-column')
    expect(stylesSource).toContain('grid-column: 2;')
    expect(stylesSource).toContain('.runtime-build-row')
    expect(stylesSource).toContain('.runtime-build-pill')
  })
})
