import type { ServiceConfigForm } from '@/features/services/config/model/serviceConfigForm'

export const SERVICE_CREATE_STEPS = ['基础信息', '镜像构建', '运行配置', '预览并创建'] as const
export const BUILD_PLATFORM_OPTIONS = [
  'linux/amd64',
  'linux/arm64',
] as const

export function validateWizardStep(form: ServiceConfigForm, step: number): string {
  if (step === 0) {
    if (!form.name.trim()) return '请填写服务名称'
    if (!form.containerName.trim()) return '请填写容器名称'
    if (!form.defaultAgentId.trim()) return '请选择默认 Agent'
    if (!form.imageRepositoryId.trim()) return '请选择镜像仓库'
  }

  if (step === 1 && form.buildEnabled) {
    if (!form.buildAgentId.trim()) return '请选择构建 Agent'
    if (!form.gitRepository.trim()) return '请填写 Git 仓库'
    if (!form.defaultGitBranch.trim()) return '请填写默认分支 / Tag'
    if (!form.dockerfilePath.trim()) return '请填写 Dockerfile 路径'
    if (!form.buildContextDir.trim()) return '请填写构建上下文'
    if (
      !Number.isInteger(Number(form.buildTimeoutMinutes))
      || Number(form.buildTimeoutMinutes) < 1
      || Number(form.buildTimeoutMinutes) > 60
    ) return '最长构建时间必须在 1 到 60 分钟之间'
    if (form.multiPlatformBuildEnabled) {
      if (!form.buildPlatforms.length) return '请至少选择一个构建平台'
      if (
        form.buildPlatforms.some(
          (platform) => !BUILD_PLATFORM_OPTIONS.includes(platform),
        )
      ) return '包含不支持的构建平台'
    }
  }

  if (step === 2) {
    for (const row of form.ports) {
      if (!!row.host.trim() !== !!row.container.trim()) {
        return '端口映射需要同时填写主机端口和容器端口'
      }
    }
    for (const row of form.env) {
      if (!row.key.trim() && row.value.trim()) return '环境变量名称不能为空'
    }
    for (const row of form.volumes) {
      if (!!row.source.trim() !== !!row.target.trim()) {
        return '卷挂载需要同时填写来源路径和容器路径'
      }
    }
    if (!Number.isInteger(Number(form.memoryLimitMb)) || Number(form.memoryLimitMb) < 1) return '最大内存必须为正整数'
    if (Number(form.cpuLimit) <= 0) return '最大 CPU 必须大于 0'
  }

  return ''
}

export function firstInvalidStep(form: ServiceConfigForm): number {
  for (let step = 0; step < 3; step += 1) {
    if (validateWizardStep(form, step)) return step
  }
  return -1
}

export function resolveBuildBranch(branches: string[], configured: string): string {
  if (branches.includes(configured)) return configured
  return branches[0] ?? ''
}

function yamlString(value: string): string {
  return JSON.stringify(value)
}

function appendList(lines: string[], key: string, values: string[]) {
  if (!values.length) return
  lines.push(`    ${key}:`)
  for (const value of values) lines.push(`      - ${yamlString(value)}`)
}

export function buildComposePreview(form: ServiceConfigForm): string {
  const serviceName = form.name.trim() || 'service'
  const image = form.imageRepositoryName.trim()
    ? `${form.imageRepositoryName.trim()}:latest`
    : 'repository/image:latest'
  const lines = [
    'version: "3.8"',
    'services:',
    `  ${yamlString(serviceName)}:`,
    `    image: ${yamlString(image)}`,
  ]

  if (form.containerName.trim()) {
    lines.push(`    container_name: ${yamlString(form.containerName.trim())}`)
  }
  if (form.restartPolicy.trim()) {
    lines.push(`    restart: ${yamlString(form.restartPolicy.trim())}`)
  }
  if (Number(form.memoryLimitMb) > 0) {
    lines.push(`    mem_limit: ${yamlString(`${Number(form.memoryLimitMb)}m`)}`)
  }
  if (Number(form.cpuLimit) > 0) {
    lines.push(`    cpus: ${yamlString(String(Number(form.cpuLimit)))}`)
  }

  appendList(
    lines,
    'ports',
    form.ports
      .filter((row) => row.host.trim() && row.container.trim())
      .map((row) => `${row.host.trim()}:${row.container.trim()}`),
  )

  const env = form.env.filter((row) => row.key.trim())
  if (env.length) {
    lines.push('    environment:')
    for (const row of env) {
      lines.push(`      ${yamlString(row.key.trim())}: ${yamlString(row.value)}`)
    }
  }

  appendList(
    lines,
    'volumes',
    form.volumes
      .filter((row) => row.source.trim() && row.target.trim())
      .map((row) => {
        const base = `${row.source.trim()}:${row.target.trim()}`
        return row.mode.trim() ? `${base}:${row.mode.trim()}` : base
      }),
  )

  const networkDockerNames = [...new Set(form.networkDockerNames.map((name) => name.trim()).filter(Boolean))]
  if (networkDockerNames.length) {
    lines.push('    networks:')
    for (const networkDockerName of networkDockerNames) {
      lines.push(`      - ${yamlString(networkDockerName)}`)
    }
    lines.push('networks:')
    for (const networkDockerName of networkDockerNames) {
      lines.push(`  ${yamlString(networkDockerName)}:`)
      lines.push('    driver: "bridge"')
    }
  }

  return `${lines.join('\n')}\n`
}
