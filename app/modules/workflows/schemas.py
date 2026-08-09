from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class WorkflowNodeAttemptView(BaseModel):
    id: str
    attempt: int
    status: str
    failure_category: str | None = None
    error_code: str | None = None
    error_message: str | None = None
    retryable: bool
    execution_ref: str | None = None
    log_stream_id: str | None = None
    next_retry_at: datetime | None = None
    lease_expires_at: datetime | None = None
    heartbeat_at: datetime | None = None
    started_at: datetime
    finished_at: datetime | None = None


class WorkflowNodeRunView(BaseModel):
    id: str
    key: str
    kind: str
    status: str
    input: dict[str, Any] = Field(default_factory=dict)
    output: dict[str, Any] = Field(default_factory=dict)
    dependencies: list[str] = Field(default_factory=list)
    child_workflow_run_id: str | None = None
    error_code: str | None = None
    error_message: str | None = None
    started_at: datetime | None = None
    finished_at: datetime | None = None
    attempts: list[WorkflowNodeAttemptView] = Field(default_factory=list)


class WorkflowRunView(BaseModel):
    id: str
    type: str
    definition_version: int
    status: str
    input: dict[str, Any] = Field(default_factory=dict)
    output: dict[str, Any] = Field(default_factory=dict)
    resource_type: str
    resource_id: str
    root_run_id: str | None = None
    parent_run_id: str | None = None
    parent_node_run_id: str | None = None
    retry_of_run_id: str | None = None
    error_code: str | None = None
    error_message: str | None = None
    cancellation_requested_at: datetime | None = None
    cancellation_reason: str | None = None
    created_at: datetime
    updated_at: datetime
    started_at: datetime | None = None
    finished_at: datetime | None = None
    nodes: list[WorkflowNodeRunView] = Field(default_factory=list)


class WorkflowActionResponse(BaseModel):
    id: str
    status: str


class CreateWorkflowResponse(BaseModel):
    id: str
    workflowRunId: str


class WorkflowLogEventView(BaseModel):
    cursor: int
    producer_seq: int
    channel: str
    data: str
    metadata: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime


class WorkflowLogResponse(BaseModel):
    items: list[WorkflowLogEventView] = Field(default_factory=list)
    next_cursor: int
    has_more: bool
    complete: bool
    truncated_before_cursor: int | None = None
    reset_required: bool = False


class WorkflowBacklogByTypeView(BaseModel):
    type: str
    queued: int
    running: int
    waiting: int
    cancelling: int
    active: int


class WorkflowBacklogView(BaseModel):
    queued: int
    running: int
    waiting: int
    cancelling: int
    active: int
    oldestQueuedAt: datetime | None = None
    generatedAt: datetime
    byType: list[WorkflowBacklogByTypeView] = Field(default_factory=list)
