import { describe, expect, it } from 'vitest'
import type { ImageTag } from '@/entities/image-registry'
import { buildImageTagRows, paginateImageTags } from './tagRows'

describe('repository tag rows', () => {
  it('preserves created and updated times from image metadata', () => {
    const tags: ImageTag[] = [{
      id: 'tag-1',
      repository_id: 'repository-1',
      tag: '2-734b42d',
      synced_at: '2026-07-04T00:00:00Z',
      platforms: [{
        digest: 'sha256:abc',
        platform: 'linux/amd64',
        size_bytes: 2048,
        created_at: '2026-07-02T10:00:00Z',
        updated_at: '2026-07-03T11:30:00Z',
      }],
    }]

    expect(buildImageTagRows(tags)[0]).toMatchObject({
      tag: '2-734b42d',
      created_at: '2026-07-02T10:00:00Z',
      updated_at: '2026-07-03T11:30:00Z',
      tagRowspan: 1,
    })
  })

  it('paginates by tag after sorting without splitting platform rows', () => {
    const tags: ImageTag[] = Array.from({ length: 12 }, (_, index) => ({
      id: `tag-${index + 1}`,
      repository_id: 'repository-1',
      tag: `v${index + 1}`,
      synced_at: '2026-07-04T00:00:00Z',
      platforms: [
        {
          digest: `sha256:${index + 1}-amd64`,
          platform: 'linux/amd64',
          size_bytes: 1024,
          created_at: `2026-07-${String(index + 1).padStart(2, '0')}T10:00:00Z`,
        },
        {
          digest: `sha256:${index + 1}-arm64`,
          platform: 'linux/arm64',
          size_bytes: 1024,
          created_at: `2026-07-${String(index + 1).padStart(2, '0')}T10:00:00Z`,
        },
      ],
    }))

    const pageTags = paginateImageTags(tags, 2, 10)
    const rows = buildImageTagRows(pageTags)

    expect(pageTags.map(tag => tag.tag)).toEqual(['v2', 'v1'])
    expect(rows).toHaveLength(4)
    expect(rows.map(row => row.tag)).toEqual(['v2', 'v2', 'v1', 'v1'])
  })
})
