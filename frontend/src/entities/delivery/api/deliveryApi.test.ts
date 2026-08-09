import { beforeEach, describe, expect, it, vi } from 'vitest'

const { get, post, remove } = vi.hoisted(() => ({
  get: vi.fn(),
  post: vi.fn(),
  remove: vi.fn(),
}))

vi.mock('@/shared/api', () => ({
  http: { get, post, delete: remove },
}))

import {
  deleteDeliveryRecord,
  fetchDeliveryRecord,
  fetchDeliveryRecords,
  fetchRollbackPreview,
  redeployDeliveryRecord,
  rollbackDeliveryRecord,
} from './deliveryApi'

describe('delivery record API', () => {
  beforeEach(() => {
    get.mockReset()
    post.mockReset()
    remove.mockReset()
  })

  it('serializes pagination and filters with a comma-separated state', async () => {
    get.mockResolvedValue({
      data: {
        items: [],
        total: 0,
        page: 2,
        page_size: 10,
        facets: { branches: [], environments: [], statuses: [] },
      },
    })

    await fetchDeliveryRecords('project/1', 'service 1', {
      page: 2,
      pageSize: 10,
      branches: ['main', 'release'],
      environments: ['production'],
      statuses: ['Ready', 'Error', 'Running', 'Pending', 'Canceled'],
      pushedFrom: '2026-07-01T00:00:00.000Z',
      pushedTo: '2026-07-31T23:59:59.999Z',
    })

    const url = String(get.mock.calls[0][0])
    expect(url).toContain('/api/projects/project%2F1/services/service%201/delivery-records?')
    const params = new URLSearchParams(url.split('?')[1])
    expect(params.get('page')).toBe('2')
    expect(params.getAll('branch')).toEqual(['main', 'release'])
    expect(params.getAll('environment')).toEqual(['production'])
    expect(params.get('state')).toBe(
      'READY,ERROR,BUILDING,INITIALIZING,BLOCKED',
    )
    expect(params.has('status')).toBe(false)
    expect(params.get('pushed_from')).toBe('2026-07-01T00:00:00.000Z')
    expect(params.get('pushed_to')).toBe('2026-07-31T23:59:59.999Z')
  })

  it('serializes an empty state selection explicitly', async () => {
    get.mockResolvedValue({
      data: {
        items: [],
        total: 0,
        page: 1,
        page_size: 10,
        facets: { branches: [], environments: [], statuses: [] },
      },
    })

    await fetchDeliveryRecords('project-1', 'service-1', { statuses: [] })

    const url = String(get.mock.calls[0][0])
    const params = new URLSearchParams(url.split('?')[1])
    expect(params.get('state')).toBe('empty')
  })

  it('loads detail by stable target id', async () => {
    get.mockResolvedValue({ data: { id: 'target-1' } })

    await fetchDeliveryRecord('target/1')

    expect(get).toHaveBeenCalledWith('/api/delivery-records/target%2F1')
  })

  it('redeploys with the selected image strategy', async () => {
    post.mockResolvedValue({ data: { id: 'target-2', workflowRunId: 'workflow-1' } })

    const result = await redeployDeliveryRecord('target/1', 'reuse_existing')

    expect(post).toHaveBeenCalledWith(
      '/api/delivery-records/target%2F1/redeploy',
      { image_strategy: 'reuse_existing' },
    )
    expect(result).toEqual({ id: 'target-2', workflowRunId: 'workflow-1' })
  })

  it('loads rollback preview and submits the selected configuration strategy', async () => {
    get.mockResolvedValue({ data: { allowed: true, target: { id: 'target-1' } } })
    post.mockResolvedValue({ data: { id: 'target-3', workflowRunId: 'workflow-2' } })

    await fetchRollbackPreview('target/1')
    const result = await rollbackDeliveryRecord('target/1', 'target', 'request-1')

    expect(get).toHaveBeenCalledWith(
      '/api/delivery-records/target%2F1/rollback-preview',
    )
    expect(post).toHaveBeenCalledWith(
      '/api/delivery-records/target%2F1/rollback',
      { config_strategy: 'target' },
      { headers: { 'Idempotency-Key': 'request-1' } },
    )
    expect(result).toEqual({ id: 'target-3', workflowRunId: 'workflow-2' })
  })

  it('deletes a terminal delivery record', async () => {
    remove.mockResolvedValue({ data: undefined })

    await deleteDeliveryRecord('target/1')

    expect(remove).toHaveBeenCalledWith('/api/delivery-records/target%2F1')
  })
})
