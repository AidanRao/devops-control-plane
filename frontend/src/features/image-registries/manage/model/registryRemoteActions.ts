import { confirm } from '@/shared/lib/uiFeedback'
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

  const confirmed = await confirm({
    title: '创建远端仓库？',
    description: '腾讯云中尚不存在对应仓库，需要先创建后才能继续。',
    confirmText: '创建远端仓库',
    tone: 'warning',
  })
  if (!confirmed) throw 'cancel'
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
