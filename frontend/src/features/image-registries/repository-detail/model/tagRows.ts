import type { ImageTag } from '@/entities/image-registry'

export interface ImageTagRow {
  key: string
  tag: string
  tagRowspan: number
  digest: string
  platform: string
  size_bytes: number
  created_at?: string | null
  updated_at?: string | null
}

function latestBuildTime(tag: ImageTag) {
  return tag.platforms.reduce((latest, platform) => {
    if (!platform.created_at) return latest
    const timestamp = Date.parse(platform.created_at)
    return Number.isNaN(timestamp) ? latest : Math.max(latest, timestamp)
  }, Number.NEGATIVE_INFINITY)
}

export function sortImageTags(tags: ImageTag[]): ImageTag[] {
  return [...tags].sort((left, right) => (
    latestBuildTime(right) - latestBuildTime(left)
  ))
}

export function paginateImageTags(
  tags: ImageTag[],
  page: number,
  pageSize: number,
): ImageTag[] {
  const start = (Math.max(1, page) - 1) * pageSize
  return sortImageTags(tags).slice(start, start + pageSize)
}

export function buildImageTagRows(tags: ImageTag[]): ImageTagRow[] {
  return sortImageTags(tags).flatMap(tag => {
    const platforms = tag.platforms.length
      ? tag.platforms
      : [{ digest: '', platform: '-', size_bytes: 0, created_at: null, updated_at: null }]

    return platforms.map((platform, index) => ({
      key: `${tag.id}:${platform.platform}:${platform.digest}:${index}`,
      tag: tag.tag,
      tagRowspan: index === 0 ? platforms.length : 0,
      ...platform,
    }))
  })
}
