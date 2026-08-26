<script setup lang="ts">
import AgentTable from '@/entities/agent/ui/AgentTable.vue'
</script>

<template>
  <div class="agent-list">
    <main class="agent-list-body">
      <section class="panel">
        <div class="panel-title">服务器</div>
        <AgentTable />
      </section>
    </main>
  </div>
</template>

<style scoped>
.agent-list {
  min-height: 100%;
  padding: 24px 28px;
  box-sizing: border-box;
}
.agent-list-body {
  margin-top: 0;
}
.panel {
  margin-bottom: 20px;
}
.panel-title {
  color: #172033;
  margin-bottom: 16px;
  font-size: 17px;
  font-weight: 600;
}
</style>
