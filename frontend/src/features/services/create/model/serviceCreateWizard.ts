import type { ServiceCreateForm } from '@/features/services/config/model/serviceConfigForm'
import type { ImageBuildBranch } from '@/entities/image-build'
import type { ImageRepository } from '@/entities/image-registry'

export const SERVICE_CREATE_STEPS = ['基础信息', '镜像构建', '运行配置', '健康检查', '预览并创建'] as const
export const BUILD_PLATFORM_OPTIONS = [
  'linux/amd64',
  'linux/arm64',
] as const

export function validateWizardStep(form: ServiceCreateForm, step: number): string {
  if (step === 0) {
    if (!form.name.trim()) return '请填写服务名称'
    if (!form.containerBaseName.trim()) return '请填写容器基础名'
    if (!form.imageRepositoryId.trim()) return '请选择镜像仓库'
    if (!form.agentId.trim()) return '请选择 production 运行 Agent'
  }

  if (step === 1 && form.buildEnabled) {
    if (!form.buildAgentId.trim()) return '请选择构建 Agent'
    if (!form.githubInstallationId || !form.githubRepositoryId || !form.githubRepositoryFullName.trim()) return '请绑定 GitHub App 仓库'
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
    if (form.branchTrackingEnabled) {
      const branches = form.branchMatchValues.map((item) => item.trim()).filter(Boolean)
      if (['is', 'is_not'].includes(form.branchMatchOperator) && branches.length !== 1) return 'is 和 is not 必须且只能选择一个分支'
      if (['in', 'not_in'].includes(form.branchMatchOperator) && !branches.length) return 'in 和 not in 至少需要选择一个分支'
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
    if (!Number.isInteger(Number(form.memoryLimitMb)) || Number(form.memoryLimitMb) < 0) return '最大内存不能小于 0'
    if (Number(form.cpuLimit) < 0) return '最大 CPU 不能小于 0'
  }

  if (step === 3 && form.healthCheckEnabled) {
    if (!Number.isInteger(Number(form.healthCheckPort)) || Number(form.healthCheckPort) < 1) {
      return '启用健康检查时请填写容器端口'
    }
    if (!form.healthCheckPath.trim().startsWith('/')) return '健康检查路径必须以 / 开头'
    if (!Number.isInteger(Number(form.healthCheckTimeoutSeconds)) || Number(form.healthCheckTimeoutSeconds) < 1) {
      return '健康检查超时必须为正整数'
    }
    if (!Number.isInteger(Number(form.healthCheckIntervalSeconds)) || Number(form.healthCheckIntervalSeconds) < 0) {
      return '健康检查间隔不能小于 0'
    }
    if (!Number.isInteger(Number(form.healthCheckRetries)) || Number(form.healthCheckRetries) < 1) {
      return '健康检查重试次数必须为正整数'
    }
  }

  return ''
}

export function firstInvalidStep(form: ServiceCreateForm): number {
  for (let step = 0; step < SERVICE_CREATE_STEPS.length - 1; step += 1) {
    if (validateWizardStep(form, step)) return step
  }
  return -1
}

export function extractComposeImageReference(content: string): string {
  const match = content.match(/^\s*image\s*:\s*['"]?([^'"\n#]+)['"]?\s*(?:#.*)?$/m)
  return match?.[1]?.trim() ?? ''
}

function stripImageTagAndDigest(imageReference: string): string {
  const withoutDigest = imageReference.trim().split('@')[0] ?? ''
  const slashIndex = withoutDigest.lastIndexOf('/')
  const colonIndex = withoutDigest.lastIndexOf(':')
  if (colonIndex > slashIndex) return withoutDigest.slice(0, colonIndex)
  return withoutDigest
}

export function findComposeImageRepositoryCandidates(
  imageReference: string,
  repositories: ImageRepository[],
) {
  return findComposeImageRepositoryCandidatesByName(imageReference, repositories)
}

export function findComposeImageRepositoryCandidatesByName<T extends Pick<ImageRepository, 'name' | 'full_name'>>(
  imageReference: string,
  repositories: T[],
) {
  const repositoryName = stripImageTagAndDigest(imageReference)
  if (!repositoryName || repositoryName.includes('/')) return []
  return repositories.filter((repository) => repository.name === repositoryName)
}

type BuildBranchOption = string | ImageBuildBranch

function branchName(branch: BuildBranchOption): string {
  return typeof branch === 'string' ? branch : branch.name
}

export function resolveBuildBranch(branches: BuildBranchOption[], configured: string): string {
  const names = branches.map(branchName)
  if (names.includes(configured)) return configured
  return names[0] ?? ''
}

function yamlString(value: string): string {
  return JSON.stringify(value)
}

function appendList(lines: string[], key: string, values: string[]) {
  if (!values.length) return
  lines.push(`    ${key}:`)
  for (const value of values) lines.push(`      - ${yamlString(value)}`)
}

export function buildComposePreview(form: ServiceCreateForm): string {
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

  if (form.containerBaseName.trim()) {
    lines.push(`    container_name: ${yamlString(form.containerBaseName.trim())}`)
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
