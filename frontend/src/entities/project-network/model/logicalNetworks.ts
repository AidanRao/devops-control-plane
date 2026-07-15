import type { ProjectNetwork } from './types'

export function getLogicalProjectNetworks(networks: ProjectNetwork[]): ProjectNetwork[] {
  const logicalNetworks = new Map<string, ProjectNetwork>()
  for (const network of networks) {
    const current = logicalNetworks.get(network.name)
    if (!current || network.environment_name === 'production') {
      logicalNetworks.set(network.name, network)
    }
  }
  return [...logicalNetworks.values()].sort((a, b) => a.name.localeCompare(b.name))
}
