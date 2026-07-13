export interface TaskBacklogByType {
  type: string
  pending: number
  running: number
  cancelling: number
  active: number
}

export interface TaskBacklog {
  pending: number
  running: number
  cancelling: number
  active: number
  oldestPendingAt?: string | null
  generatedAt: string
  byType: TaskBacklogByType[]
}
