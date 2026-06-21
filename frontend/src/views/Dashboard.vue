<script setup lang="ts">
import AgentTable from '@/components/AgentTable.vue'
import logoUrl from '/logo.png?url'
</script>

<template>
  <div class="dashboard">
    <header class="dashboard-header">
      <img :src="logoUrl" alt="logo" class="logo" />
      <h1>DevOps 控制台</h1>
      <router-link class="projects-link" :to="{ name: 'projects' }">项目服务</router-link>
    </header>
    <main class="dashboard-body">
      <section class="panel">
        <div class="panel-title">在线 Agent</div>
        <AgentTable />
      </section>
    </main>
  </div>
</template>

<style scoped>
.dashboard {
  min-height: 100%;
  padding: 24px;
  box-sizing: border-box;
}
.dashboard-header {
  display: flex;
  align-items: center;
  gap: 12px;
  margin-bottom: 20px;
}
.logo {
  width: 32px;
  height: 32px;
}
.dashboard-header h1 {
  margin: 0;
  font-size: 20px;
  color: #1f2937;
}
.projects-link {
  margin-left: auto;
  padding: 7px 12px;
  border: 1px solid #dbeafe;
  border-radius: 8px;
  background: #eff6ff;
  color: #2563eb;
  font-size: 13px;
  font-weight: 600;
  text-decoration: none;
}
.projects-link:hover {
  border-color: #93c5fd;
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
