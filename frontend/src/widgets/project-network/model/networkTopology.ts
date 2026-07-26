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
  environmentCount: number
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
  const groupedNetworks = new Map<string, NetworkTopologyNetwork>()
  for (const network of networks) {
    const current = groupedNetworks.get(network.name)
    groupedNetworks.set(network.name, {
      id: network.name,
      name: network.name,
      driver: network.driver,
      environmentCount: (current?.environmentCount ?? 0) + 1,
    })
  }
  const topologyNetworks = [...groupedNetworks.values()].sort((a, b) => a.name.localeCompare(b.name))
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
