<script setup lang="ts">
import { computed } from 'vue'
import { Boxes, Cable, Layers3, Network, Sparkles } from 'lucide-vue-next'
import type { ProjectNetwork } from '@/entities/project-network'
import type { DockerService } from '@/entities/service'
import { buildNetworkTopology } from '../model/networkTopology'

const props = defineProps<{
  services: DockerService[]
  networks: ProjectNetwork[]
}>()

const SVG_WIDTH = 860
const ROW_HEIGHT = 84
const TOP_PADDING = 40
const SERVICE_X = 34
const SERVICE_WIDTH = 236
const NETWORK_X = 574
const NETWORK_WIDTH = 252

const topology = computed(() => buildNetworkTopology(props.services, props.networks))

const canvasHeight = computed(() => Math.max(
  248,
  TOP_PADDING + Math.max(topology.value.services.length, topology.value.networks.length) * ROW_HEIGHT + 28,
))

const connectedServiceCount = computed(() => topology.value.services.filter(
  (service) => service.networkNames.length > 0,
).length)

function serviceY(index: number) {
  return TOP_PADDING + index * ROW_HEIGHT
}

function networkY(index: number) {
  return TOP_PADDING + index * ROW_HEIGHT
}

function connectionPath(serviceId: string, networkId: string) {
  const serviceIndex = topology.value.services.findIndex((service) => service.id === serviceId)
  const networkIndex = topology.value.networks.findIndex((network) => network.id === networkId)
  const startX = SERVICE_X + SERVICE_WIDTH
  const startY = serviceY(serviceIndex) + 31
  const endX = NETWORK_X
  const endY = networkY(networkIndex) + 31
  return `M ${startX} ${startY} C 390 ${startY}, 448 ${endY}, ${endX} ${endY}`
}

function networkConnectionCount(networkId: string) {
  return topology.value.connections.filter((connection) => connection.networkId === networkId).length
}

function short(value: string, max = 25) {
  return value.length > max ? `${value.slice(0, max - 1)}…` : value
}

</script>

<template>
  <article class="topology-card">
    <header class="topology-head">
      <div class="topology-title">
        <span class="topology-title-icon"><Sparkles :size="17" /></span>
        <div>
          <h3>服务网络拓扑</h3>
          <p>查看项目服务与逻辑网络的全局连接关系，配置自动覆盖所有环境</p>
        </div>
      </div>
      <div class="topology-stats">
        <span><strong>{{ connectedServiceCount }}</strong> / {{ topology.services.length }} 服务已连接</span>
        <span><strong>{{ topology.connections.length }}</strong> 条链路</span>
      </div>
    </header>

    <div class="topology-global-scope">
      <Layers3 :size="14" />
      <strong>全环境拓扑</strong>
      <span>每条连接会自动映射为 production_backend、dev_backend 等环境实例</span>
    </div>

    <div class="topology-canvas">
      <div class="topology-column-label is-services">
        <Boxes :size="14" /> 服务容器
      </div>
      <div class="topology-column-label is-networks">
        <Network :size="14" /> Docker 网络
      </div>

      <svg
        v-if="topology.services.length || topology.networks.length"
        class="topology-svg"
        :viewBox="`0 0 ${SVG_WIDTH} ${canvasHeight}`"
        role="img"
        aria-label="项目服务逻辑网络拓扑"
      >
        <defs>
          <linearGradient id="topology-link-gradient" x1="0" y1="0" x2="1" y2="0">
            <stop offset="0%" stop-color="#60a5fa" />
            <stop offset="52%" stop-color="#818cf8" />
            <stop offset="100%" stop-color="#22d3ee" />
          </linearGradient>
          <filter id="topology-glow" x="-30%" y="-30%" width="160%" height="160%">
            <feGaussianBlur stdDeviation="3" result="blur" />
            <feMerge><feMergeNode in="blur" /><feMergeNode in="SourceGraphic" /></feMerge>
          </filter>
        </defs>

        <g class="topology-grid-lines" aria-hidden="true">
          <line x1="305" y1="0" x2="305" :y2="canvasHeight" />
          <line x1="539" y1="0" x2="539" :y2="canvasHeight" />
        </g>

        <g class="topology-links">
          <path
            v-for="connection in topology.connections"
            :key="`${connection.serviceId}-${connection.networkId}`"
            :d="connectionPath(connection.serviceId, connection.networkId)"
          />
        </g>

        <g
          v-for="(service, index) in topology.services"
          :key="service.id"
          class="topology-node topology-service-node"
          :class="{ 'is-disconnected': !service.networkNames.length }"
          :transform="`translate(${SERVICE_X} ${serviceY(index)})`"
        >
          <rect :width="SERVICE_WIDTH" height="62" rx="12" />
          <circle cx="28" cy="31" r="15" />
          <g class="service-cube" transform="translate(20 23)">
            <path d="M8 0 16 4.4 8 8.8 0 4.4 8 0Z" />
            <path d="M0 4.4v8.1L8 17V8.8L0 4.4Z" />
            <path d="M16 4.4v8.1L8 17V8.8l8-4.4Z" />
          </g>
          <text x="54" y="26" class="node-title">{{ short(service.name, 23) }}</text>
          <text x="54" y="44" class="node-subtitle">
            {{ short(service.containerName, 27) }}
          </text>
          <circle class="node-port" :cx="SERVICE_WIDTH" cy="31" r="5" />
        </g>

        <g
          v-for="(network, index) in topology.networks"
          :key="network.id"
          class="topology-node topology-network-node"
          :class="{ 'is-unused': networkConnectionCount(network.id) === 0 }"
          :transform="`translate(${NETWORK_X} ${networkY(index)})`"
        >
          <rect :width="NETWORK_WIDTH" height="62" rx="12" />
          <circle cx="30" cy="31" r="16" />
          <g class="network-glyph" transform="translate(21 22)">
            <circle cx="9" cy="3" r="2.5" />
            <circle cx="3" cy="15" r="2.5" />
            <circle cx="15" cy="15" r="2.5" />
            <path d="M8 5.2 4.2 12M10 5.2l3.8 6.8M5.5 15h7" />
          </g>
          <text x="58" y="25" class="node-title">{{ short(network.name, 22) }}</text>
          <text x="58" y="43" class="node-subtitle">{{ network.environmentCount }} 个环境实例 · {{ network.driver }}</text>
          <circle class="node-port" cx="0" cy="31" r="5" />
          <g class="network-count" transform="translate(213 13)">
            <rect width="27" height="19" rx="9.5" />
            <text x="13.5" y="13">{{ networkConnectionCount(network.id) }}</text>
          </g>
        </g>

        <g v-if="!topology.networks.length" class="topology-svg-empty" transform="translate(585 92)">
          <rect width="220" height="90" rx="14" />
          <text x="110" y="39">当前环境暂无网络</text>
          <text x="110" y="60">先创建逻辑网络，再连接服务</text>
        </g>
      </svg>

      <div v-else class="topology-empty">
        <Layers3 :size="22" />
        <strong>暂无可展示的网络关系</strong>
      </div>
    </div>

    <footer class="topology-legend">
      <span><i class="is-connected" /> 已连接</span>
      <span><i class="is-disconnected" /> 未连接</span>
      <span><Cable :size="13" /> 配置关系将在下次部署时应用</span>
    </footer>
  </article>
</template>

<style scoped>
.topology-card {
  overflow: hidden;
  background:
    radial-gradient(circle at 50% 0%, rgb(59 130 246 / 8%), transparent 38%),
    #0b1020;
  border: 1px solid #1e293b;
  border-radius: 14px;
  box-shadow: 0 18px 45px rgb(15 23 42 / 14%);
}

.topology-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 20px;
  padding: 20px 22px 14px;
}

.topology-title {
  display: flex;
  align-items: center;
  gap: 12px;
}

.topology-title-icon {
  display: grid;
  flex: 0 0 auto;
  width: 38px;
  height: 38px;
  color: #93c5fd;
  background: #172554;
  border: 1px solid #1e3a8a;
  border-radius: 11px;
  place-items: center;
}

.topology-title h3 {
  margin: 0;
  color: #f8fafc;
  font-size: 15px;
  line-height: 1.35;
}

.topology-title p {
  margin: 4px 0 0;
  color: #94a3b8;
  font-size: 11px;
}

.topology-stats {
  display: flex;
  flex-wrap: wrap;
  justify-content: flex-end;
  gap: 8px;
}

.topology-stats span {
  padding: 5px 9px;
  color: #94a3b8;
  font-size: 10px;
  background: rgb(15 23 42 / 70%);
  border: 1px solid #273449;
  border-radius: 999px;
}

.topology-stats strong {
  color: #e0f2fe;
}

.topology-global-scope {
  display: flex;
  align-items: center;
  gap: 7px;
  padding: 0 22px 15px;
  color: #7dd3fc;
  font-size: 11px;
}

.topology-global-scope strong {
  color: #e0f2fe;
  font-size: 11px;
}

.topology-global-scope span {
  color: #64748b;
  font-size: 10px;
}

.topology-canvas {
  position: relative;
  min-height: 248px;
  overflow-x: auto;
  background-image:
    linear-gradient(rgb(148 163 184 / 4%) 1px, transparent 1px),
    linear-gradient(90deg, rgb(148 163 184 / 4%) 1px, transparent 1px);
  background-size: 24px 24px;
  border-top: 1px solid #1e293b;
  border-bottom: 1px solid #1e293b;
}

.topology-column-label {
  position: absolute;
  z-index: 2;
  top: 10px;
  display: inline-flex;
  align-items: center;
  gap: 6px;
  color: #64748b;
  font-size: 9px;
  font-weight: 700;
  letter-spacing: .08em;
  text-transform: uppercase;
}

.topology-column-label.is-services {
  left: 34px;
}

.topology-column-label.is-networks {
  left: min(67%, 574px);
}

.topology-svg {
  display: block;
  width: 100%;
  min-width: 720px;
  height: auto;
  min-height: 248px;
}

.topology-grid-lines line {
  stroke: #1e293b;
  stroke-dasharray: 3 7;
}

.topology-links path {
  fill: none;
  stroke: url(#topology-link-gradient);
  stroke-width: 2;
  stroke-linecap: round;
  stroke-dasharray: 8 5;
  filter: url(#topology-glow);
  animation: topology-flow 1.4s linear infinite;
}

@keyframes topology-flow {
  to { stroke-dashoffset: -26; }
}

.topology-node > rect {
  fill: #111827;
  stroke: #334155;
}

.topology-node .node-title {
  fill: #f1f5f9;
  font-family: "Geist Sans", sans-serif;
  font-size: 12px;
  font-weight: 700;
}

.topology-node .node-subtitle {
  fill: #64748b;
  font-family: "Geist Mono", ui-monospace, monospace;
  font-size: 9px;
}

.topology-service-node > circle:first-of-type {
  fill: #172554;
  stroke: #1d4ed8;
}

.service-cube path {
  fill: #60a5fa;
  stroke: #bfdbfe;
  stroke-width: .4;
}

.topology-network-node > rect {
  fill: #0f1c2e;
  stroke: #155e75;
}

.topology-network-node > circle:first-of-type {
  fill: #083344;
  stroke: #0e7490;
}

.network-glyph circle {
  fill: #67e8f9;
}

.network-glyph path {
  fill: none;
  stroke: #22d3ee;
  stroke-width: 1.5;
}

.node-port {
  fill: #38bdf8;
  stroke: #bae6fd;
  stroke-width: 2;
  filter: url(#topology-glow);
}

.network-count rect {
  fill: #164e63;
}

.network-count text {
  fill: #a5f3fc;
  font-family: "Geist Mono", ui-monospace, monospace;
  font-size: 9px;
  text-anchor: middle;
}

.topology-node.is-disconnected > rect,
.topology-node.is-unused > rect {
  stroke-dasharray: 4 4;
  opacity: .72;
}

.topology-node.is-disconnected .node-port,
.topology-node.is-unused .node-port {
  fill: #475569;
  stroke: #64748b;
  filter: none;
}

.topology-svg-empty rect {
  fill: #0f172a;
  stroke: #334155;
  stroke-dasharray: 5 5;
}

.topology-svg-empty text {
  fill: #94a3b8;
  font-family: "Geist Sans", sans-serif;
  font-size: 11px;
  text-anchor: middle;
}

.topology-svg-empty text + text {
  fill: #64748b;
  font-size: 9px;
}

.topology-empty {
  display: flex;
  min-height: 248px;
  align-items: center;
  justify-content: center;
  flex-direction: column;
  gap: 8px;
  color: #64748b;
  font-size: 12px;
}

.topology-legend {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 16px;
  padding: 12px 22px;
  color: #64748b;
  font-size: 9px;
}

.topology-legend span {
  display: inline-flex;
  align-items: center;
  gap: 6px;
}

.topology-legend span:last-child {
  margin-left: auto;
}

.topology-legend i {
  width: 7px;
  height: 7px;
  border-radius: 50%;
}

.topology-legend i.is-connected {
  background: #38bdf8;
  box-shadow: 0 0 8px #38bdf8;
}

.topology-legend i.is-disconnected {
  background: #475569;
}

@media (prefers-reduced-motion: reduce) {
  .topology-links path { animation: none; }
}

@media (max-width: 720px) {
  .topology-head {
    align-items: flex-start;
    flex-direction: column;
  }

  .topology-stats {
    justify-content: flex-start;
  }

  .topology-legend span:last-child {
    width: 100%;
    margin-left: 0;
  }
}
</style>
