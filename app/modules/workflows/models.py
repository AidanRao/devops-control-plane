from sqlalchemy import (
    JSON,
    Boolean,
    Column,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Table,
    Text,
    UniqueConstraint,
)

from ...infrastructure.database.base import metadata


workflow_runs = Table(
    "workflow_runs",
    metadata,
    Column("id", String(64), primary_key=True),
    Column("type", String(80), nullable=False, index=True),
    Column("definition_version", Integer, nullable=False),
    Column("status", String(40), nullable=False, index=True),
    Column("input", JSON, nullable=False, default=dict),
    Column("output", JSON, nullable=False, default=dict),
    Column("resource_type", String(80), nullable=False),
    Column("resource_id", String(64), nullable=False, index=True),
    Column(
        "project_id",
        String(64),
        ForeignKey("projects.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    ),
    Column("requested_by", String(200), nullable=False),
    Column("idempotency_key", String(300), nullable=True, unique=True),
    Column("root_run_id", String(64), ForeignKey("workflow_runs.id", ondelete="SET NULL"), nullable=True, index=True),
    Column("parent_run_id", String(64), ForeignKey("workflow_runs.id", ondelete="CASCADE"), nullable=True, index=True),
    Column("parent_node_run_id", String(64), nullable=True, index=True),
    Column("retry_of_run_id", String(64), ForeignKey("workflow_runs.id", ondelete="SET NULL"), nullable=True, index=True),
    Column("error_code", String(100), nullable=True),
    Column("error_message", Text, nullable=True),
    Column("available_at", DateTime(timezone=True), nullable=True, index=True),
    Column("cancellation_requested_at", DateTime(timezone=True), nullable=True),
    Column("cancellation_reason", String(100), nullable=True),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Column("updated_at", DateTime(timezone=True), nullable=False),
    Column("started_at", DateTime(timezone=True), nullable=True),
    Column("finished_at", DateTime(timezone=True), nullable=True),
    Column("lock_version", Integer, nullable=False, default=0),
    Index("ix_workflow_runs_resource", "resource_type", "resource_id"),
)


workflow_node_runs = Table(
    "workflow_node_runs",
    metadata,
    Column("id", String(64), primary_key=True),
    Column("workflow_run_id", String(64), ForeignKey("workflow_runs.id", ondelete="CASCADE"), nullable=False, index=True),
    Column("node_key", String(200), nullable=False),
    Column("node_kind", String(40), nullable=False),
    Column("handler", String(160), nullable=False),
    Column("status", String(40), nullable=False, index=True),
    Column("input", JSON, nullable=False, default=dict),
    Column("output", JSON, nullable=False, default=dict),
    Column("dependencies", JSON, nullable=False, default=list),
    Column("retry_policy", JSON, nullable=False, default=dict),
    Column("current_attempt", Integer, nullable=False, default=0),
    Column("child_workflow_run_id", String(64), ForeignKey("workflow_runs.id", ondelete="SET NULL"), nullable=True, index=True),
    Column("error_code", String(100), nullable=True),
    Column("error_message", Text, nullable=True),
    Column("available_at", DateTime(timezone=True), nullable=True, index=True),
    Column("started_at", DateTime(timezone=True), nullable=True),
    Column("finished_at", DateTime(timezone=True), nullable=True),
    UniqueConstraint("workflow_run_id", "node_key", name="uq_workflow_node_run_key"),
)


execution_log_streams = Table(
    "execution_log_streams",
    metadata,
    Column("id", String(64), primary_key=True),
    Column("status", String(40), nullable=False),
    Column("retained_chars", Integer, nullable=False, default=0),
    Column("truncated_before_cursor", Integer, nullable=True),
    Column("latest_cursor", Integer, nullable=False, default=-1),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Column("updated_at", DateTime(timezone=True), nullable=False),
    Column("finished_at", DateTime(timezone=True), nullable=True),
)


workflow_node_attempts = Table(
    "workflow_node_attempts",
    metadata,
    Column("id", String(64), primary_key=True),
    Column("node_run_id", String(64), ForeignKey("workflow_node_runs.id", ondelete="CASCADE"), nullable=False, index=True),
    Column("attempt", Integer, nullable=False),
    Column("status", String(40), nullable=False, index=True),
    Column("failure_category", String(40), nullable=True),
    Column("error_code", String(100), nullable=True),
    Column("error_message", Text, nullable=True),
    Column("retryable", Boolean, nullable=False, default=False),
    Column("execution_ref", String(100), nullable=True, index=True),
    Column("log_stream_id", String(64), ForeignKey("execution_log_streams.id", ondelete="SET NULL"), nullable=True, index=True),
    Column("next_retry_at", DateTime(timezone=True), nullable=True),
    Column("lease_expires_at", DateTime(timezone=True), nullable=True, index=True),
    Column("heartbeat_at", DateTime(timezone=True), nullable=True),
    Column("started_at", DateTime(timezone=True), nullable=False),
    Column("finished_at", DateTime(timezone=True), nullable=True),
    UniqueConstraint("node_run_id", "attempt", name="uq_workflow_node_attempt_number"),
)


execution_log_events = Table(
    "execution_log_events",
    metadata,
    Column("stream_id", String(64), ForeignKey("execution_log_streams.id", ondelete="CASCADE"), nullable=False),
    Column("cursor", Integer, nullable=False),
    Column("producer_seq", Integer, nullable=False),
    Column("channel", String(40), nullable=False),
    Column("data", Text, nullable=False, default=""),
    Column("metadata", JSON, nullable=False, default=dict),
    Column("created_at", DateTime(timezone=True), nullable=False),
    UniqueConstraint("stream_id", "cursor", name="uq_execution_log_event_cursor"),
    UniqueConstraint("stream_id", "producer_seq", name="uq_execution_log_event_producer_seq"),
)


workflow_dispatch_outbox = Table(
    "workflow_dispatch_outbox",
    metadata,
    Column("id", String(64), primary_key=True),
    Column("workflow_run_id", String(64), ForeignKey("workflow_runs.id", ondelete="CASCADE"), nullable=False, index=True),
    Column("deduplication_key", String(200), nullable=False, unique=True),
    Column("status", String(40), nullable=False, index=True),
    Column("available_at", DateTime(timezone=True), nullable=False, index=True),
    Column("delivery_attempts", Integer, nullable=False, default=0),
    Column("last_error", Text, nullable=True),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Column("updated_at", DateTime(timezone=True), nullable=False),
    Column("delivered_at", DateTime(timezone=True), nullable=True),
)
