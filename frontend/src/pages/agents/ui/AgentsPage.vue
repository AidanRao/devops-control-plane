<script setup lang="ts">
import AgentTable from '@/entities/agent/ui/AgentTable.vue'
</script>

<template>
  <div class="agent-list">
    <main class="agent-list-body">
      <section class="panel">
        <div class="panel-title">在线 Agent</div>
        <AgentTable />
      </section>
    </main>
  </div>
</template>

<style scoped>
.agent-list {
  min-height: 100%;
  padding: 24px;
  box-sizing: border-box;
}
.agent-list-body {
  margin-top: 0;
}
.panel {
  margin-bottom: 20px;
}
.panel-title {
  font-size: 13px;
  color: #64748b;
  margin-bottom: 8px;
  letter-spacing: 0.5px;
}
</style>
