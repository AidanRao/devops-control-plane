export interface TerminalSession {
  sessionId: string
  deviceId: string
  status: 'opening' | 'open' | 'closing' | 'closed' | 'error'
  title: string
  shell: string
  cwd?: string | null
  envSummary?: Record<string, string> | null
  cols: number
  rows: number
  createdAt: string
  updatedAt: string
  lastActiveAt: string
  exitCode?: number | null
  closeReason?: string | null
}

export interface CreateTerminalSessionPayload {
  shell?: string
  cwd?: string
  env?: Record<string, string>
  cols: number
  rows: number
  title?: string
}

export interface TerminalSessionSnapshot {
  session: TerminalSession
  capabilities: Record<string, boolean>
  seq: number
  connectedClients: number
}
