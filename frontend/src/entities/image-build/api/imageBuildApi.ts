import { http, type CreatedWorkflow } from '@/shared/api'
import type {
  ImageBuild,
  ImageBuildBranch,
  ImageBuildsResponse,
} from '../model/types'

export async function createImageBuild(
  projectId: string,
  serviceId: string,
  gitBranch: string,
  imageTag: string,
  tagMode: 'Auto' | 'Manual' = 'Auto',
  commitSha = '',
): Promise<CreatedWorkflow> {
  const { data } = await http.post<CreatedWorkflow>(
    `/api/projects/${encodeURIComponent(projectId)}/services/${encodeURIComponent(serviceId)}/image-builds`,
    {
      git_branch: gitBranch,
      image_tag: imageTag,
      tag_mode: tagMode,
      commit_sha: commitSha,
    },
  )
  return data
}

export async function fetchImageBuilds(
  projectId: string,
  serviceId: string,
  page = 1,
  pageSize = 10,
): Promise<ImageBuildsResponse> {
  const { data } = await http.get<ImageBuildsResponse>(
    `/api/projects/${encodeURIComponent(projectId)}/services/${encodeURIComponent(serviceId)}/image-builds`,
    { params: { page, page_size: pageSize } },
  )
  return {
    items: data?.items ?? [],
    total: data?.total ?? 0,
    page: data?.page ?? page,
    page_size: data?.page_size ?? pageSize,
  }
}

export async function fetchImageBuild(buildId: string): Promise<ImageBuild> {
  const { data } = await http.get<ImageBuild>(`/api/image-builds/${encodeURIComponent(buildId)}`)
  return data
}

export async function fetchImageBuildBranches(
  projectId: string,
  serviceId: string,
): Promise<ImageBuildBranch[]> {
  const { data } = await http.get<{ items: ImageBuildBranch[] }>(
    `/api/projects/${encodeURIComponent(projectId)}/services/${encodeURIComponent(serviceId)}/image-build-branches`,
  )
  return data?.items ?? []
}
