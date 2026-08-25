import { describe, expect, it } from 'vitest'
import type { ImageRegistryCatalogItem } from '@/entities/image-registry'
import {
  filterNamespaceRows,
  filterRepositoryRows,
  flattenRepositories,
  healthStatusLabel,
  namespaceCredentialLabels,
  namespaceOptions,
  repositoryCount,
  registryTypeLabel,
  resolveRegistryDirectoryContext,
  resolveSelectedRegistryId,
} from './registryWorkspace'

function registry(
  id: string,
  namespaceRepositories: number[],
): ImageRegistryCatalogItem {
  return {
    id,
    name: id,
    registry_type: 'aliyun_acr',
    registry_url: `${id}.example.com`,
    auth_config: {},
    created_at: '2026-06-25T00:00:00Z',
    updated_at: '2026-06-25T00:00:00Z',
    namespaces: namespaceRepositories.map((count, namespaceIndex) => ({
      id: `${id}-namespace-${namespaceIndex}`,
      registry_id: id,
      name: `namespace-${namespaceIndex}`,
      username: 'user',
      has_password: true,
      api_client_id: '',
      has_api_client_secret: false,
      remark: '',
      is_healthy: true,
      health_status: 'ok',
      last_checked_at: '2026-06-25T00:00:00Z',
      repository_count: count,
      created_at: '2026-06-25T00:00:00Z',
      updated_at: '2026-06-25T00:00:00Z',
      repositories: Array.from({ length: count }, (_, repositoryIndex) => ({
        id: `${id}-repository-${namespaceIndex}-${repositoryIndex}`,
        registry_id: id,
        namespace_id: `${id}-namespace-${namespaceIndex}`,
        namespace: `namespace-${namespaceIndex}`,
        name: `repository-${repositoryIndex}`,
        registry_url: `${id}.example.com`,
        full_name: `${id}.example.com/namespace-${namespaceIndex}/repository-${repositoryIndex}`,
        remark: '',
        is_healthy: true,
        health_status: 'ok',
        last_checked_at: '2026-06-25T00:00:00Z',
        created_at: '2026-06-25T00:00:00Z',
        updated_at: '2026-06-25T00:00:00Z',
      })),
    })),
  }
}

describe('resolveSelectedRegistryId', () => {
  it('selects the first registry when no selection exists', () => {
    expect(resolveSelectedRegistryId([registry('first', []), registry('second', [])], ''))
      .toBe('first')
  })

  it('preserves a valid selection and falls back when it disappears', () => {
    const catalog = [registry('first', []), registry('second', [])]

    expect(resolveSelectedRegistryId(catalog, 'second')).toBe('second')
    expect(resolveSelectedRegistryId([catalog[0]], 'second')).toBe('first')
    expect(resolveSelectedRegistryId([], 'second')).toBe('')
  })
})

describe('resolveRegistryDirectoryContext', () => {
  it('keeps valid URL context and clears a namespace from another registry', () => {
    const catalog = [registry('first', [1]), registry('second', [1])]

    expect(resolveRegistryDirectoryContext(
      catalog,
      'second',
      'second-namespace-0',
    )).toEqual({
      registryId: 'second',
      namespaceId: 'second-namespace-0',
    })
    expect(resolveRegistryDirectoryContext(
      catalog,
      'second',
      'first-namespace-0',
    )).toEqual({
      registryId: 'second',
      namespaceId: '',
    })
  })

  it('falls back to the first registry for an invalid URL context', () => {
    expect(resolveRegistryDirectoryContext(
      [registry('first', [1]), registry('second', [1])],
      'missing',
      'missing-namespace',
    )).toEqual({
      registryId: 'first',
      namespaceId: '',
    })
  })
})

it('counts repositories across namespaces', () => {
  expect(repositoryCount(registry('first', [2, 3]))).toBe(5)
})

it('flattens repositories with their namespace names', () => {
  const rows = flattenRepositories(registry('first', [1, 1]))

  expect(rows.map(row => [row.namespace_name, row.name])).toEqual([
    ['namespace-0', 'repository-0'],
    ['namespace-1', 'repository-0'],
  ])
})

it('builds namespace filter options from the selected registry', () => {
  expect(namespaceOptions(registry('first', [1, 1]))).toEqual([
    { value: 'first-namespace-0', label: 'namespace-0' },
    { value: 'first-namespace-1', label: 'namespace-1' },
  ])
})

it('combines case-insensitive repository-name and namespace filters', () => {
  const selected = registry('first', [2, 1])
  selected.namespaces[0].repositories[0].name = 'API-Service'
  selected.namespaces[0].repositories[1].name = 'worker'
  selected.namespaces[1].repositories[0].name = 'api-console'
  const rows = flattenRepositories(selected)

  expect(filterRepositoryRows(rows, 'api', 'first-namespace-0').map(row => row.name))
    .toEqual(['API-Service'])
  expect(filterRepositoryRows(rows, 'API', '').map(row => row.name))
    .toEqual(['API-Service', 'api-console'])
})

it('filters namespaces by a case-insensitive name keyword', () => {
  const selected = registry('first', [1, 1])

  expect(filterNamespaceRows(selected.namespaces, '').map(row => row.name))
    .toEqual(['namespace-0', 'namespace-1'])
  expect(filterNamespaceRows(selected.namespaces, 'NAMESPACE-1').map(row => row.name))
    .toEqual(['namespace-1'])
  expect(filterNamespaceRows(selected.namespaces, 'missing')).toEqual([])
})

it('labels Tencent registry type and credentials', () => {
  expect(registryTypeLabel('tencent_tcr_personal')).toBe('腾讯云 TCR 个人版')
  expect(namespaceCredentialLabels('tencent_tcr_personal')).toEqual({
    username: '用户名',
    password: '密码',
    passwordEditing: '密码（留空则不修改）',
    apiClientId: 'Client ID',
    apiClientSecret: 'Client Secret',
    apiClientSecretEditing: 'Client Secret（留空则不修改）',
  })
})

it('labels tri-state health status', () => {
  expect(healthStatusLabel('ok')).toBe('正常')
  expect(healthStatusLabel('error')).toBe('异常')
  expect(healthStatusLabel('unknown')).toBe('未知')
})
