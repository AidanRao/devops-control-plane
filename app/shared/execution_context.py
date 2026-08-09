from contextvars import ContextVar


current_workflow_run_id: ContextVar[str | None] = ContextVar(
    "current_workflow_run_id", default=None
)
current_workflow_node_attempt_id: ContextVar[str | None] = ContextVar(
    "current_workflow_node_attempt_id", default=None
)
current_execution_log_stream_id: ContextVar[str | None] = ContextVar(
    "current_execution_log_stream_id", default=None
)
