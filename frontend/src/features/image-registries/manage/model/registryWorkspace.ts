import type {
  HealthStatus,
  ImageNamespace,
  ImageRegistryCatalogItem,
  ImageRepository,
  RegistryType,
} from '@/entities/image-registry'

export interface RegistryRepositoryRow extends ImageRepository {
  namespace_name: string
}

export function resolveSelectedRegistryId(
  catalog: ImageRegistryCatalogItem[],
  selectedId: string,
) {
  if (catalog.some(item => item.id === selectedId)) return selectedId
  return catalog[0]?.id ?? ''
}

export function resolveRegistryDirectoryContext(
  catalog: ImageRegistryCatalogItem[],
  registryId: string,
  namespaceId: string,
) {
  const resolvedRegistryId = resolveSelectedRegistryId(catalog, registryId)
  const registry = catalog.find(item => item.id === resolvedRegistryId)
  const resolvedNamespaceId = registry?.namespaces.some(item => item.id === namespaceId)
    ? namespaceId
    : ''
  return {
    registryId: resolvedRegistryId,
    namespaceId: resolvedNamespaceId,
  }
}

export function repositoryCount(registry: ImageRegistryCatalogItem) {
  return registry.namespaces.reduce(
    (total, namespace) => total + namespace.repositories.length,
    0,
  )
}

export function flattenRepositories(
  registry: ImageRegistryCatalogItem,
): RegistryRepositoryRow[] {
  return registry.namespaces.flatMap(namespace =>
    namespace.repositories.map(repository => ({
      ...repository,
      namespace_name: namespace.name,
    })),
  )
}

export function namespaceOptions(registry: ImageRegistryCatalogItem) {
  return registry.namespaces.map(namespace => ({
    value: namespace.id,
    label: namespace.name,
  }))
}

export function filterRepositoryRows(
  rows: RegistryRepositoryRow[],
  repositoryName: string,
  namespaceId: string,
) {
  const keyword = repositoryName.trim().toLocaleLowerCase()
  return rows.filter(row =>
    (!keyword || row.name.toLocaleLowerCase().includes(keyword))
    && (!namespaceId || row.namespace_id === namespaceId),
  )
}

export function filterNamespaceRows(
  namespaces: ImageNamespace[],
  namespaceName: string,
) {
  const keyword = namespaceName.trim().toLocaleLowerCase()
  return namespaces.filter(namespace =>
    !keyword || namespace.name.toLocaleLowerCase().includes(keyword),
  )
}

export function registryTypeLabel(type: string) {
  if (type === 'aliyun_acr') return '阿里云 ACR'
  if (type === 'tencent_tcr_personal') return '腾讯云 TCR 个人版'
  return type
}

export function namespaceCredentialLabels(type: RegistryType | string) {
  if (type === 'tencent_tcr_personal') {
    return {
      username: '用户名',
      password: '密码',
      passwordEditing: '密码（留空则不修改）',
      apiClientId: 'Client ID',
      apiClientSecret: 'Client Secret',
      apiClientSecretEditing: 'Client Secret（留空则不修改）',
    }
  }
  return {
    username: '用户名',
    password: '密码',
    passwordEditing: '密码（留空则不修改）',
    apiClientId: 'Client ID',
    apiClientSecret: 'Client Secret',
    apiClientSecretEditing: 'Client Secret（留空则不修改）',
  }
}

export function healthStatusLabel(status: HealthStatus | string) {
  if (status === 'ok') return '正常'
  if (status === 'error') return '异常'
  return '未知'
}

export function healthStatusClass(status: HealthStatus | string) {
  return {
    unhealthy: status === 'error',
    unknown: status === 'unknown',
  }
}
