import { describe, expect, it } from 'vitest'
import type { DockerService } from '@/entities/service'
import type { ProjectNetwork } from '@/entities/project-network'
import { buildNetworkTopology } from './networkTopology'

describe('buildNetworkTopology', () => {
  it('uses the logical project networks directly', () => {
    const networks = [
      { id: 'backend', name: 'backend', driver: 'bridge' },
    ] as ProjectNetwork[]
    const services = [{
      id: 'api',
      name: 'api',
      environments: [{ environment_name: 'production', container_name: 'api' }],
      networks: [{ id: 'prod-backend', name: 'backend' }],
    }] as unknown as DockerService[]

    const view = buildNetworkTopology(services, networks)

    expect(view.networks).toEqual([{
      id: 'backend',
      name: 'backend',
      driver: 'bridge',
    }])
    expect(view.connections).toEqual([{ serviceId: 'api', networkId: 'backend' }])
  })

  it('shows a service without logical networks as disconnected', () => {
    const services = [{
      id: 'worker',
      name: 'worker',
      environments: [{ environment_name: 'production', container_name: 'worker' }],
      networks: [],
    }] as unknown as DockerService[]

    const view = buildNetworkTopology(services, [])

    expect(view.services[0].networkNames).toEqual([])
    expect(view.connections).toEqual([])
  })
})
