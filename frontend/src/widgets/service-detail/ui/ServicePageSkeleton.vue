<script setup lang="ts">
import { UiSkeleton } from '@/shared/ui'

defineProps<{
  variant: 'builds' | 'runtime'
}>()
</script>

<template>
  <div class="service-page-skeleton" :class="`service-page-skeleton--${variant}`" aria-busy="true">
    <template v-if="variant === 'builds'">
      <section class="service-page-skeleton__panel">
        <div class="service-page-skeleton__heading"><UiSkeleton width="124px" height="22px" /><UiSkeleton width="290px" /></div>
        <div class="service-page-skeleton__form-row"><UiSkeleton variant="rect" height="36px" /><UiSkeleton variant="rect" height="36px" /><UiSkeleton variant="rect" width="112px" height="36px" /></div>
      </section>
      <section class="service-page-skeleton__panel"><UiSkeleton width="112px" height="22px" /><div v-for="row in 5" :key="row" class="service-page-skeleton__row"><UiSkeleton width="76%" /><UiSkeleton width="60%" /><UiSkeleton width="52%" /><UiSkeleton width="72%" /></div></section>
    </template>

    <template v-else>
      <div class="service-page-skeleton__runtime-head"><UiSkeleton variant="rect" width="180px" height="36px" /><div><UiSkeleton variant="rect" width="78px" height="36px" /><UiSkeleton variant="rect" width="78px" height="36px" /></div></div>
      <div class="service-page-skeleton__metric-grid"><article v-for="card in 4" :key="card"><UiSkeleton width="48%" /><UiSkeleton width="66%" height="28px" /></article></div>
      <div class="service-page-skeleton__chart-grid"><UiSkeleton v-for="chart in 4" :key="chart" variant="rect" height="220px" /></div>
      <UiSkeleton variant="rect" height="320px" />
    </template>

  </div>
</template>

<style scoped>
.service-page-skeleton { display: grid; gap: 16px; }
.service-page-skeleton__panel { display: grid; gap: 16px; padding: 20px; background: #fff; border: 1px solid #e4e4e7; border-radius: 12px; }
.service-page-skeleton__heading { display: grid; gap: 8px; }
.service-page-skeleton__metric-grid { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 14px; }
.service-page-skeleton__metric-grid article { display: grid; gap: 9px; min-height: 112px; padding: 18px; box-sizing: border-box; background: #fff; border: 1px solid #e4e4e7; border-radius: 12px; }
.service-page-skeleton__row { display: grid; grid-template-columns: minmax(220px, 1fr) 140px 150px 180px; gap: 18px; align-items: center; min-height: 52px; border-bottom: 1px solid #ececef; }
.service-page-skeleton__row:last-child { border-bottom: 0; }
.service-page-skeleton__form-row { display: grid; grid-template-columns: minmax(220px, 1fr) minmax(180px, .7fr) auto; gap: 12px; }
.service-page-skeleton__runtime-head { display: flex; align-items: center; justify-content: space-between; }
.service-page-skeleton__runtime-head > div { display: flex; gap: 8px; }
.service-page-skeleton__chart-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 14px; }
@media (max-width: 900px) {
  .service-page-skeleton__metric-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
}
@media (max-width: 640px) {
  .service-page-skeleton__metric-grid,
  .service-page-skeleton__chart-grid,
  .service-page-skeleton__form-row { grid-template-columns: 1fr; }
  .service-page-skeleton__row { grid-template-columns: minmax(180px, 1fr) 110px 130px 150px; overflow: hidden; }
}
</style>
