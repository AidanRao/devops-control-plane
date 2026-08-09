import type { ProjectNetwork } from '@/entities/project-network'
import type { DockerService } from '@/entities/service'

export interface NetworkTopologyService {
  id: string
  name: string
  containerName: string
  networkNames: string[]
}

export interface NetworkTopologyNetwork {
  id: string
  name: string
  driver: string
}

export interface NetworkTopologyView {
  services: NetworkTopologyService[]
  networks: NetworkTopologyNetwork[]
  connections: Array<{
    serviceId: string
    networkId: string
  }>
}

export function buildNetworkTopology(
  services: DockerService[],
  networks: ProjectNetwork[],
): NetworkTopologyView {
  const topologyNetworks = networks.map((network) => ({
      id: network.name,
      name: network.name,
      driver: network.driver,
    })).sort((a, b) => a.name.localeCompare(b.name))
  const availableNames = new Set(topologyNetworks.map((network) => network.name))
  const topologyServices = services.map((service) => ({
    id: service.id,
    name: service.name,
    containerName: service.environments.find((environment) => environment.environment_name === 'production')?.container_name ?? '-',
    networkNames: [...new Set(
      service.networks.map((network) => network.name).filter((name) => availableNames.has(name)),
    )],
  }))

  return {
    services: topologyServices,
    networks: topologyNetworks,
    connections: topologyServices.flatMap((service) => service.networkNames.map((networkId) => ({
      serviceId: service.id,
      networkId,
    }))),
  }
}
