from __future__ import annotations

from collections.abc import Mapping, Set
from enum import StrEnum

from .domain import NodeStatus, WorkflowStatus


class InvalidStateTransition(RuntimeError):
    pass


WORKFLOW_TRANSITIONS: Mapping[WorkflowStatus, Set[WorkflowStatus]] = {
    WorkflowStatus.QUEUED: {
        WorkflowStatus.RUNNING,
        WorkflowStatus.CANCELLING,
        WorkflowStatus.CANCELLED,
        WorkflowStatus.FAILED,
    },
    WorkflowStatus.RUNNING: {
        WorkflowStatus.WAITING,
        WorkflowStatus.CANCELLING,
        WorkflowStatus.CANCELLED,
        WorkflowStatus.SUCCEEDED,
        WorkflowStatus.FAILED,
        WorkflowStatus.TIMED_OUT,
    },
    WorkflowStatus.WAITING: {
        WorkflowStatus.RUNNING,
        WorkflowStatus.CANCELLING,
        WorkflowStatus.CANCELLED,
        WorkflowStatus.FAILED,
        WorkflowStatus.TIMED_OUT,
    },
    WorkflowStatus.CANCELLING: {WorkflowStatus.CANCELLED},
    WorkflowStatus.CANCELLED: set(),
    WorkflowStatus.SUCCEEDED: set(),
    WorkflowStatus.FAILED: set(),
    WorkflowStatus.TIMED_OUT: set(),
}


NODE_TRANSITIONS: Mapping[NodeStatus, Set[NodeStatus]] = {
    NodeStatus.BLOCKED: {NodeStatus.READY, NodeStatus.CANCELLED},
    NodeStatus.READY: {NodeStatus.RUNNING, NodeStatus.CANCELLED},
    NodeStatus.RUNNING: {
        NodeStatus.WAITING_EXTERNAL,
        NodeStatus.WAITING_RETRY,
        NodeStatus.WAITING_CHILD,
        NodeStatus.SUCCEEDED,
        NodeStatus.FAILED,
        NodeStatus.SKIPPED,
        NodeStatus.CANCELLED,
    },
    NodeStatus.WAITING_EXTERNAL: {
        NodeStatus.WAITING_RETRY,
        NodeStatus.SUCCEEDED,
        NodeStatus.FAILED,
        NodeStatus.CANCELLED,
    },
    NodeStatus.WAITING_CHILD: {
        NodeStatus.SUCCEEDED,
        NodeStatus.FAILED,
        NodeStatus.CANCELLED,
    },
    NodeStatus.WAITING_RETRY: {NodeStatus.READY, NodeStatus.CANCELLED},
    NodeStatus.SUCCEEDED: set(),
    NodeStatus.FAILED: set(),
    NodeStatus.SKIPPED: set(),
    NodeStatus.CANCELLED: set(),
}


def ensure_transition(
    current: StrEnum,
    target: StrEnum,
    transitions: Mapping[StrEnum, Set[StrEnum]],
) -> None:
    if target not in transitions[current]:
        raise InvalidStateTransition(f"illegal state transition: {current} -> {target}")


def ensure_workflow_transition(current: WorkflowStatus, target: WorkflowStatus) -> None:
    ensure_transition(current, target, WORKFLOW_TRANSITIONS)


def ensure_node_transition(current: NodeStatus, target: NodeStatus) -> None:
    ensure_transition(current, target, NODE_TRANSITIONS)
