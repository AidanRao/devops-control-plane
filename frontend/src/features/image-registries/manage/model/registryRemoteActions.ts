import { ElMessageBox } from 'element-plus'
import {
  checkRemoteImageRepository,
  createRemoteImageRepository,
  deleteImageRepository,
  deleteRemoteImageRepository,
  syncNamespaceRepositories,
  type ImageNamespace,
  type ImageRepository,
  type ImageRepositoryPayload,
} from '@/entities/image-registry'

export async function ensureRemoteRepositoryForCreate(
  registryType: string,
  payload: ImageRepositoryPayload,
) {
  if (registryType !== 'tencent_tcr_personal') return
  const remote = await checkRemoteImageRepository(payload)
  if (remote.exists) return

  await ElMessageBox.confirm(
    '远端仓库不存在，是否在腾讯云创建？',
    '创建远端仓库',
    {
      type: 'warning',
      confirmButtonText: '创建远端仓库',
      cancelButtonText: '取消',
    },
  )
  await createRemoteImageRepository(payload)
}

export async function deleteRepositoryWithOptionalRemote(
  repository: ImageRepository,
  deleteRemote: boolean,
) {
  if (deleteRemote) {
    await deleteRemoteImageRepository(repository.id)
  }
  await deleteImageRepository(repository.id)
}

export async function syncRemoteNamespaceRepositories(namespace: ImageNamespace) {
  return syncNamespaceRepositories(namespace.id)
}
