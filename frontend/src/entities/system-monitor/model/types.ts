export interface WorkflowBacklogByType {
  type: string
  queued: number
  running: number
  waiting: number
  cancelling: number
  active: number
}

export interface WorkflowBacklog {
  queued: number
  running: number
  waiting: number
  cancelling: number
  active: number
  oldestQueuedAt?: string | null
  generatedAt: string
  byType: WorkflowBacklogByType[]
}
