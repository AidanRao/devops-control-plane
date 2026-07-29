import { describe, expect, it } from 'vitest'
import type { DeliveryRecord } from '@/entities/delivery'
import type { ContainerStatus } from '@/entities/service'
import { currentDeliveryRecordIds } from './currentDeliveryRecords'

function record(
  id: string,
  environment: string,
  commitSha: string,
): DeliveryRecord {
  return {
    id,
    delivery_run_id: `run-${id}`,
    project_id: 'project-1',
    service_id: 'service-1',
    environment,
    status: 'Ready',
    git_branch: 'main',
    commit_sha: commitSha,
    commit_message: id,
    github_username: 'octocat',
    github_avatar_url: '',
    github_profile_url: '',
    pushed_at: '2026-07-29T12:00:00Z',
    error_message: '',
  }
}

function runtime(
  commitSha: string,
  overrides: Partial<ContainerStatus> = {},
): ContainerStatus {
  return {
    agent_id: 'agent-1',
    container_name: 'project_production_api',
    exists: true,
    running: true,
    status: 'running',
    image: 'registry.example/api:latest',
    command: '',
    started_at: '',
    finished_at: '',
    restart_count: 0,
    env: {},
    ports: [],
    data_source: 'snapshot',
    is_stale: false,
    image_build: {
      git_branch: 'main',
      commit_sha: commitSha,
      commit_info: '',
    },
    ...overrides,
  }
}

describe('currentDeliveryRecordIds', () => {
  it('marks only the newest visible record matching each running environment', () => {
    const records = [
      record('production-newest', 'production', 'abc123456789'),
      record('production-older', 'production', 'abc123456789'),
      record('preview-current', 'preview', 'def987654321'),
    ]

    expect([
      ...currentDeliveryRecordIds(records, {
        production: runtime('abc1234'),
        preview: runtime('def987654321'),
      }),
    ]).toEqual(['production-newest', 'preview-current'])
  })

  it('does not mark records for stopped containers or missing build metadata', () => {
    const records = [record('production', 'production', 'abc123456789')]

    expect(currentDeliveryRecordIds(records, {
      production: runtime('abc1234', { running: false }),
    }).size).toBe(0)
    expect(currentDeliveryRecordIds(records, {
      production: runtime('', { image_build: null }),
    }).size).toBe(0)
  })
})
