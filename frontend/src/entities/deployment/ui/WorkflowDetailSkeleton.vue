<script setup lang="ts">
import { UiSkeleton } from '@/shared/ui'
</script>

<template>
  <div class="workflow-detail-skeleton" aria-hidden="true">
    <section class="workflow-detail-skeleton__panel">
      <UiSkeleton variant="rect" width="88px" height="24px" />
      <div class="workflow-detail-skeleton__descriptions">
        <div v-for="item in 10" :key="item" class="workflow-detail-skeleton__field">
          <UiSkeleton width="76px" />
          <UiSkeleton :width="item % 3 === 0 ? '56%' : '78%'" />
        </div>
      </div>
    </section>

    <section class="workflow-detail-skeleton__panel">
      <UiSkeleton width="96px" height="20px" />
      <div class="workflow-detail-skeleton__steps">
        <div v-for="step in 4" :key="step" class="workflow-detail-skeleton__step">
          <UiSkeleton variant="circle" width="38px" height="38px" />
          <UiSkeleton :width="step % 2 ? '72%' : '58%'" />
        </div>
      </div>
      <UiSkeleton variant="rect" height="160px" />
    </section>
  </div>
</template>

<style scoped>
.workflow-detail-skeleton { display: grid; gap: 14px; }
.workflow-detail-skeleton__panel { display: grid; gap: 16px; padding: 16px; background: #fff; border: 1px solid #e5e7eb; border-radius: 8px; }
.workflow-detail-skeleton__descriptions { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); border: 1px solid #ebeef5; }
.workflow-detail-skeleton__field { display: grid; grid-template-columns: 112px minmax(0, 1fr); gap: 16px; align-items: center; min-height: 44px; padding: 0 12px; border-right: 1px solid #ebeef5; border-bottom: 1px solid #ebeef5; }
.workflow-detail-skeleton__field:nth-child(2n) { border-right: 0; }
.workflow-detail-skeleton__field:nth-last-child(-n + 2) { border-bottom: 0; }
.workflow-detail-skeleton__steps { display: grid; grid-template-columns: repeat(4, minmax(140px, 1fr)); gap: 18px; overflow: hidden; }
.workflow-detail-skeleton__step { display: flex; align-items: center; gap: 10px; min-height: 72px; padding: 12px; box-sizing: border-box; border: 1px solid #e5e7eb; border-radius: 8px; }
@media (max-width: 760px) {
  .workflow-detail-skeleton__descriptions { grid-template-columns: 1fr; }
  .workflow-detail-skeleton__field { border-right: 0; }
  .workflow-detail-skeleton__field:nth-last-child(2) { border-bottom: 1px solid #ebeef5; }
  .workflow-detail-skeleton__steps { grid-template-columns: repeat(4, 180px); }
}
</style>
