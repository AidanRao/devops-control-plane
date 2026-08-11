from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import StrEnum
from typing import Any, Mapping, Protocol, Sequence

from ...shared.utils import utcnow


class WorkflowStatus(StrEnum):
    QUEUED = "Queued"
    RUNNING = "Running"
    WAITING = "Waiting"
    CANCELLING = "Cancelling"
    CANCELLED = "Cancelled"
    SUCCEEDED = "Succeeded"
    FAILED = "Failed"
    TIMED_OUT = "TimedOut"


class NodeStatus(StrEnum):
    BLOCKED = "Blocked"
    READY = "Ready"
    RUNNING = "Running"
    WAITING_EXTERNAL = "WaitingExternal"
    WAITING_RETRY = "WaitingRetry"
    WAITING_CHILD = "WaitingChild"
    SUCCEEDED = "Succeeded"
    FAILED = "Failed"
    SKIPPED = "Skipped"
    CANCELLED = "Cancelled"


class AttemptStatus(StrEnum):
    RUNNING = "Running"
    WAITING_EXTERNAL = "WaitingExternal"
    SUCCEEDED = "Succeeded"
    FAILED = "Failed"
    CANCELLED = "Cancelled"
    TIMED_OUT = "TimedOut"


class FailureCategory(StrEnum):
    TRANSIENT = "Transient"
    PERMANENT = "Permanent"
    RESOURCE_BUSY = "ResourceBusy"
    CANCELLED = "Cancelled"
    TIMED_OUT = "TimedOut"
    INTERNAL = "Internal"


TERMINAL_WORKFLOW_STATUSES = {
    WorkflowStatus.CANCELLED,
    WorkflowStatus.SUCCEEDED,
    WorkflowStatus.FAILED,
    WorkflowStatus.TIMED_OUT,
}

TERMINAL_NODE_STATUSES = {
    NodeStatus.CANCELLED,
    NodeStatus.SUCCEEDED,
    NodeStatus.FAILED,
    NodeStatus.SKIPPED,
}


@dataclass(frozen=True)
class RetryPolicy:
    max_attempts: int = 3
    initial_delay_seconds: int = 2
    max_delay_seconds: int = 120
    multiplier: float = 2.0

    def delay_for(self, completed_attempts: int) -> timedelta:
        exponent = max(0, completed_attempts - 1)
        seconds = min(
            self.max_delay_seconds,
            int(self.initial_delay_seconds * (self.multiplier**exponent)),
        )
        return timedelta(seconds=max(0, seconds))


@dataclass(frozen=True)
class WorkflowFailure:
    code: str
    category: FailureCategory
    message: str
    retryable: bool = False
    details: Mapping[str, Any] = field(default_factory=dict)


class FailureClassifier:
    """Maps execution exceptions to stable workflow failure contracts."""

    def classify(self, error: Exception) -> WorkflowFailure:
        if isinstance(error, (ConnectionError, TimeoutError)):
            return WorkflowFailure(
                code="INFRASTRUCTURE_UNAVAILABLE",
                category=FailureCategory.TRANSIENT,
                message=str(error),
                retryable=True,
            )
        if isinstance(error, (ValueError, PermissionError)):
            return WorkflowFailure(
                code=("AUTHORIZATION_FAILED" if isinstance(error, PermissionError) else "INVALID_WORKFLOW_INPUT"),
                category=FailureCategory.PERMANENT,
                message=str(error),
                retryable=False,
            )
        return WorkflowFailure(
            code="INTERNAL_ERROR",
            category=FailureCategory.INTERNAL,
            message=str(error),
            retryable=True,
        )


@dataclass(frozen=True)
class WorkflowOutcome:
    code: str
    output: Mapping[str, Any] = field(default_factory=dict)
    resource_refs: Mapping[str, str] = field(default_factory=dict)
    succeeded: bool = True


@dataclass(frozen=True)
class WorkflowNode:
    key: str
    handler: str
    dependencies: tuple[str, ...] = ()
    input: Mapping[str, Any] = field(default_factory=dict)
    retry_policy: RetryPolicy = field(default_factory=RetryPolicy)
    kind: str = "Activity"


@dataclass(frozen=True)
class ActivityNode(WorkflowNode):
    kind: str = field(default="Activity", init=False)


@dataclass(frozen=True)
class SubworkflowNode(WorkflowNode):
    workflow_type: str = ""
    kind: str = field(default="Subworkflow", init=False)


@dataclass(frozen=True)
class MapWorkflowNode(WorkflowNode):
    workflow_type: str = ""
    items_input_key: str = "items"
    kind: str = field(default="MapWorkflow", init=False)


@dataclass(frozen=True)
class JoinNode(WorkflowNode):
    kind: str = field(default="Join", init=False)


@dataclass(frozen=True)
class WorkflowGraph:
    nodes: tuple[WorkflowNode, ...]

    def __post_init__(self) -> None:
        keys = [node.key for node in self.nodes]
        if len(keys) != len(set(keys)):
            raise ValueError("workflow node keys must be unique")
        known = set(keys)
        for node in self.nodes:
            missing = set(node.dependencies) - known
            if missing:
                raise ValueError(
                    f"workflow node {node.key!r} has unknown dependencies: {sorted(missing)}"
                )
        remaining = {node.key: set(node.dependencies) for node in self.nodes}
        ready = [key for key, dependencies in remaining.items() if not dependencies]
        visited = 0
        while ready:
            completed = ready.pop()
            visited += 1
            for key, dependencies in remaining.items():
                if completed not in dependencies:
                    continue
                dependencies.remove(completed)
                if not dependencies:
                    ready.append(key)
        if visited != len(self.nodes):
            cyclic = sorted(key for key, dependencies in remaining.items() if dependencies)
            raise ValueError(f"workflow graph contains a dependency cycle: {cyclic}")


class WorkflowDefinition(Protocol):
    type: str
    version: int

    def build_graph(self, workflow_input: Mapping[str, Any]) -> WorkflowGraph:
        ...

    def aggregate(
        self,
        workflow_input: Mapping[str, Any],
        node_outputs: Mapping[str, Mapping[str, Any]],
    ) -> WorkflowOutcome:
        ...


@dataclass(frozen=True)
class CompleteNode:
    output: Mapping[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class SkipNode:
    output: Mapping[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class FailNode:
    failure: WorkflowFailure


@dataclass(frozen=True)
class WaitNode:
    reason: str
    resume_at: datetime
    output: Mapping[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class WaitExternal:
    execution_ref: str
    log_stream_id: str | None = None


@dataclass(frozen=True)
class StartChildWorkflow:
    workflow_type: str
    workflow_input: Mapping[str, Any]
    resource_type: str = ""
    resource_id: str = ""
    idempotency_key: str | None = None


NodeDecision = (
    CompleteNode
    | SkipNode
    | FailNode
    | WaitNode
    | WaitExternal
    | StartChildWorkflow
)


@dataclass(frozen=True)
class NodeExecutionContext:
    workflow_run_id: str
    node_run_id: str
    attempt_id: str
    node_key: str
    workflow_input: Mapping[str, Any]
    node_input: Mapping[str, Any]
    dependency_outputs: Mapping[str, Mapping[str, Any]]


class NodeHandler(Protocol):
    async def execute(self, context: NodeExecutionContext) -> NodeDecision:
        ...


@dataclass
class WorkflowRun:
    id: str
    type: str
    definition_version: int
    status: WorkflowStatus
    input: dict[str, Any]
    output: dict[str, Any]
    resource_type: str
    resource_id: str
    project_id: str | None = None
    requested_by: str = "system"
    idempotency_key: str | None = None
    root_run_id: str | None = None
    parent_run_id: str | None = None
    parent_node_run_id: str | None = None
    retry_of_run_id: str | None = None
    error_code: str | None = None
    error_message: str | None = None
    available_at: datetime | None = None
    cancellation_requested_at: datetime | None = None
    cancellation_reason: str | None = None
    created_at: datetime = field(default_factory=utcnow)
    updated_at: datetime = field(default_factory=utcnow)
    started_at: datetime | None = None
    finished_at: datetime | None = None
    lock_version: int = 0


@dataclass
class WorkflowNodeRun:
    id: str
    workflow_run_id: str
    node_key: str
    node_kind: str
    handler: str
    status: NodeStatus
    input: dict[str, Any]
    output: dict[str, Any]
    dependencies: list[str]
    retry_policy: dict[str, Any]
    current_attempt: int = 0
    child_workflow_run_id: str | None = None
    error_code: str | None = None
    error_message: str | None = None
    available_at: datetime | None = None
    started_at: datetime | None = None
    finished_at: datetime | None = None


@dataclass
class WorkflowNodeAttempt:
    id: str
    node_run_id: str
    attempt: int
    status: AttemptStatus
    failure_category: FailureCategory | None = None
    error_code: str | None = None
    error_message: str | None = None
    retryable: bool = False
    execution_ref: str | None = None
    log_stream_id: str | None = None
    next_retry_at: datetime | None = None
    lease_expires_at: datetime | None = None
    heartbeat_at: datetime | None = None
    started_at: datetime = field(default_factory=utcnow)
    finished_at: datetime | None = None


def node_outputs_by_key(
    nodes: Sequence[WorkflowNodeRun],
) -> dict[str, Mapping[str, Any]]:
    return {node.node_key: node.output for node in nodes}
