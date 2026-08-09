import {
  computed,
  onScopeDispose,
  ref,
  toValue,
  watch,
  type MaybeRefOrGetter,
} from 'vue'
import { getErrorMessage } from '@/shared/lib/errors'
import { fetchWorkflowAttemptLogs, fetchWorkflowRun } from '../api/workflowApi'
import type { WorkflowLogEvent, WorkflowNodeRun, WorkflowRun } from './types'

const TERMINAL = new Set(['Cancelled', 'Succeeded', 'Failed', 'TimedOut'])

export function useWorkflowExecution(
  runId: MaybeRefOrGetter<string | null | undefined>,
  pollingMs = 1500,
) {
  const runs = ref<Record<string, WorkflowRun>>({})
  const logs = ref<Record<string, WorkflowLogEvent[]>>({})
  const truncatedAttempts = ref<Record<string, boolean>>({})
  const loading = ref(false)
  const error = ref('')
  const cursors = new Map<string, number>()
  const completedAttempts = new Set<string>()
  let timer: number | undefined
  let inFlight: Promise<void> | null = null
  let generation = 0

  const root = computed(() => {
    const id = toValue(runId)
    return id ? runs.value[id] ?? null : null
  })
  const allRuns = computed(() => Object.values(runs.value))
  const nodes = computed(() => allRuns.value.flatMap(run => run.nodes))
  const active = computed(() => allRuns.value.some(run => !TERMINAL.has(run.status)))

  async function drainAttempt(attemptId: string, forceTail = false) {
    if (completedAttempts.has(attemptId) && !forceTail) return
    let cursor = cursors.get(attemptId) ?? -1
    do {
      const page = await fetchWorkflowAttemptLogs(attemptId, cursor)
      if (page.reset_required) {
        logs.value = { ...logs.value, [attemptId]: [] }
      }
      if (page.items.length) {
        const known = new Set((logs.value[attemptId] ?? []).map(item => item.cursor))
        logs.value = {
          ...logs.value,
          [attemptId]: [
            ...(logs.value[attemptId] ?? []),
            ...page.items.filter(item => !known.has(item.cursor)),
          ],
        }
      }
      truncatedAttempts.value = {
        ...truncatedAttempts.value,
        [attemptId]: page.truncated_before_cursor !== null
          && page.truncated_before_cursor !== undefined,
      }
      cursor = page.next_cursor
      cursors.set(attemptId, cursor)
      if (!page.has_more) {
        if (page.complete) completedAttempts.add(attemptId)
        break
      }
    } while (true)
  }

  async function loadRunTree(id: string, seen: Set<string>) {
    if (seen.has(id)) return
    seen.add(id)
    const run = await fetchWorkflowRun(id)
    runs.value = { ...runs.value, [id]: run }
    await Promise.all(run.nodes.flatMap(node => node.attempts.map(async (attempt) => {
      if (!attempt.log_stream_id) return
      try {
        await drainAttempt(attempt.id, TERMINAL.has(run.status))
      } catch {
        // A newly created stream may not be queryable until its transaction commits.
      }
    })))
    await Promise.all(
      run.nodes
        .map(node => node.child_workflow_run_id)
        .filter((childId): childId is string => Boolean(childId))
        .map(childId => loadRunTree(childId, seen)),
    )
  }

  async function refresh() {
    const id = toValue(runId)
    if (!id) return
    if (inFlight) return inFlight
    const currentGeneration = generation
    loading.value = true
    inFlight = (async () => {
      try {
        await loadRunTree(id, new Set())
        if (currentGeneration === generation) error.value = ''
      } catch (cause) {
        if (currentGeneration === generation) {
          error.value = getErrorMessage(cause, 'Failed to load workflow execution')
        }
      } finally {
        if (currentGeneration === generation) loading.value = false
        inFlight = null
      }
    })()
    return inFlight
  }

  function syncTimer() {
    if (timer !== undefined) window.clearInterval(timer)
    timer = undefined
    if (toValue(runId) && active.value) {
      timer = window.setInterval(() => void refresh(), pollingMs)
    }
  }

  function reset() {
    generation += 1
    runs.value = {}
    logs.value = {}
    truncatedAttempts.value = {}
    error.value = ''
    cursors.clear()
    completedAttempts.clear()
  }

  function nodeLog(node: WorkflowNodeRun) {
    const attempt = node.attempts.at(-1)
    if (!attempt) return ''
    return (logs.value[attempt.id] ?? []).map(item => item.data).join('')
  }

  watch(
    () => toValue(runId),
    () => {
      reset()
      void refresh()
    },
    { immediate: true },
  )
  watch(active, syncTimer)
  onScopeDispose(() => {
    if (timer !== undefined) window.clearInterval(timer)
  })

  return {
    root,
    runs: allRuns,
    nodes,
    logs,
    truncatedAttempts,
    loading,
    error,
    active,
    refresh,
    nodeLog,
  }
}
