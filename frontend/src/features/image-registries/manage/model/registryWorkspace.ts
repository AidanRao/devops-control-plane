import type {
  ImageRegistryCatalogItem,
  ImageRepository,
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
