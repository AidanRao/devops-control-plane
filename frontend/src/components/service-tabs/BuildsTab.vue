<script setup lang="ts">
import { useRouter } from 'vue-router'
import type { ImageBuild } from '@/api/deployments'

defineProps<{
  imageBuilds: ImageBuild[]
}>()

const router = useRouter()

function viewBuild(buildId: string) {
  router.push({ name: 'image-build-detail', params: { buildId } })
}
</script>

<template>
  <div class="builds-content">
    <div class="builds-section">
      <h3 class="section-title">构建历史</h3>
      <div v-if="imageBuilds.length" class="builds-table">
        <table>
          <thead>
            <tr>
              <th>镜像标签</th>
              <th>分支</th>
              <th>状态</th>
              <th>构建时间</th>
              <th>操作</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="build in imageBuilds" :key="build.id">
              <td>{{ build.image_tag }}</td>
              <td>{{ build.git_branch }}</td>
              <td>
                <span :class="`status-badge ${build.status === 'Succeeded' ? 'success' : build.status === 'Failed' ? 'danger' : 'warning'}`">
                  {{ build.status }}
                </span>
              </td>
              <td>{{ build.created_at }}</td>
              <td>
                <a @click="viewBuild(build.id)">查看</a>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
      <div v-else class="empty-state">暂无构建记录</div>
    </div>
  </div>
</template>
