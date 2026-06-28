<script setup lang="ts">
import { useRouter } from 'vue-router'
import { ElPagination } from 'element-plus'
import type { ImageBuild } from '@/entities/image-build'

defineProps<{
  imageBuilds: ImageBuild[]
  page: number
  pageSize: number
  total: number
}>()

const emit = defineEmits<{
  (e: 'page-change', page: number): void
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
        <ElPagination
          v-if="total > pageSize"
          class="builds-pagination"
          :current-page="page"
          :page-size="pageSize"
          :total="total"
          layout="total, prev, pager, next"
          background
          @current-change="(nextPage: number) => emit('page-change', nextPage)"
        />
      </div>
      <div v-else class="empty-state">暂无构建记录</div>
    </div>
  </div>
</template>

<style scoped>
.builds-pagination {
  display: flex;
  justify-content: flex-end;
  margin-top: 16px;
}
</style>
