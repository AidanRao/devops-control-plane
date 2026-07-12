from __future__ import annotations

from sqlalchemy import (
    JSON,
    Boolean,
    Column,
    DateTime,
    ForeignKey,
    Float,
    Integer,
    MetaData,
    String,
    Table,
    Text,
    UniqueConstraint,
    Index,
)


metadata = MetaData()


agents = Table(
    "agents",
    metadata,
    Column("device_id", String(200), primary_key=True),
    Column("remark", String(100), nullable=True),
    Column("device_token", String(500), nullable=True),
    Column("token_expires_at", DateTime(timezone=True), nullable=True),
)

agent_presence = Table(
    "agent_presence",
    metadata,
    Column("agent_id", String(200), ForeignKey("agents.device_id", ondelete="CASCADE"), primary_key=True),
    Column("connection_id", String(64), nullable=False),
    Column("api_instance_id", String(200), nullable=False),
    Column("connected", Boolean, nullable=False),
    Column("last_heartbeat_at", DateTime(timezone=True), nullable=False),
    Column("metrics", JSON, nullable=False, default=dict),
    Column("updated_at", DateTime(timezone=True), nullable=False),
)

commands = Table(
    "commands",
    metadata,
    Column("task_uuid", String(64), primary_key=True),
    Column("command", Text, nullable=False),
    Column("targets", JSON, nullable=False, default=list),
    Column("work_dir", Text, nullable=True),
    Column("timeout_seconds", Integer, nullable=False),
    Column("idempotency_key", String(200), nullable=True),
    Column("status", String(40), nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False),
)

command_results = Table(
    "command_results",
    metadata,
    Column("task_uuid", String(64), ForeignKey("commands.task_uuid", ondelete="CASCADE"), primary_key=True),
    Column("agent_id", String(200), primary_key=True),
    Column("status", String(40), nullable=False),
    Column("exit_code", Integer, nullable=True),
    Column("stdout", Text, nullable=True),
    Column("stderr", Text, nullable=True),
)

terminal_sessions = Table(
    "terminal_sessions",
    metadata,
    Column("session_id", String(80), primary_key=True),
    Column("device_id", String(200), nullable=False, index=True),
    Column("status", String(40), nullable=False),
    Column("title", String(300), nullable=False),
    Column("shell", String(500), nullable=False),
    Column("cwd", Text, nullable=True),
    Column("env_summary", JSON, nullable=True),
    Column("cols", Integer, nullable=False),
    Column("rows", Integer, nullable=False),
    Column("created_at", String(80), nullable=False),
    Column("updated_at", String(80), nullable=False),
    Column("last_active_at", String(80), nullable=False),
    Column("exit_code", Integer, nullable=True),
    Column("close_reason", Text, nullable=True),
    Column("agent_session_ref", String(300), nullable=True),
    Column("shell_pid", Integer, nullable=True),
)

terminal_replay_chunks = Table(
    "terminal_replay_chunks",
    metadata,
    Column("session_id", String(80), ForeignKey("terminal_sessions.session_id", ondelete="CASCADE"), primary_key=True),
    Column("seq", Integer, primary_key=True),
    Column("stream", String(40), nullable=False),
    Column("data", Text, nullable=False),
    Column("cwd", Text, nullable=False),
    Column("title", String(300), nullable=False),
    Column("is_binary", Boolean, nullable=False),
)

image_registries = Table(
    "image_registries",
    metadata,
    Column("id", String(64), primary_key=True),
    Column("name", String(100), nullable=False),
    Column("registry_type", String(80), nullable=False),
    Column("registry_url", String(500), nullable=False, unique=True),
    Column("auth_config", JSON, nullable=False, default=dict),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Column("updated_at", DateTime(timezone=True), nullable=False),
)

image_namespaces = Table(
    "image_namespaces",
    metadata,
    Column("id", String(64), primary_key=True),
    Column("registry_id", String(64), ForeignKey("image_registries.id", ondelete="CASCADE"), nullable=False, index=True),
    Column("name", String(200), nullable=False),
    Column("username", String(300), nullable=False, default=""),
    Column("password", String(1000), nullable=False, default=""),
    Column("api_client_id", String(300), nullable=False, default=""),
    Column("api_client_secret", String(1000), nullable=False, default=""),
    Column("is_healthy", Boolean, nullable=False),
    Column("last_checked_at", DateTime(timezone=True), nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Column("updated_at", DateTime(timezone=True), nullable=False),
    UniqueConstraint("registry_id", "name"),
)

image_repositories = Table(
    "image_repositories",
    metadata,
    Column("id", String(64), primary_key=True),
    Column("namespace_id", String(64), ForeignKey("image_namespaces.id", ondelete="CASCADE"), nullable=False, index=True),
    Column("name", String(300), nullable=False),
    Column("is_healthy", Boolean, nullable=False),
    Column("last_checked_at", DateTime(timezone=True), nullable=False),
    Column("last_synced_at", DateTime(timezone=True), nullable=True),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Column("updated_at", DateTime(timezone=True), nullable=False),
    UniqueConstraint("namespace_id", "name"),
)

image_tags = Table(
    "image_tags",
    metadata,
    Column("id", String(64), primary_key=True),
    Column("repository_id", String(64), ForeignKey("image_repositories.id", ondelete="CASCADE"), nullable=False, index=True),
    Column("tag", String(300), nullable=False),
    Column("platforms", JSON, nullable=False, default=list),
    Column("synced_at", DateTime(timezone=True), nullable=False),
    UniqueConstraint("repository_id", "tag"),
)

projects = Table(
    "projects",
    metadata,
    Column("id", String(64), primary_key=True),
    Column("name", String(100), nullable=False),
    Column("slug", String(120), nullable=False, unique=True),
    Column("description", Text, nullable=False, default=""),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Column("updated_at", DateTime(timezone=True), nullable=False),
)

project_environments = Table(
    "project_environments",
    metadata,
    Column("id", String(64), primary_key=True),
    Column("project_id", String(64), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True),
    Column("name", String(80), nullable=False),
    Column("is_default", Boolean, nullable=False, default=False),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Column("updated_at", DateTime(timezone=True), nullable=False),
    UniqueConstraint("project_id", "name"),
)

project_networks = Table(
    "project_networks",
    metadata,
    Column("id", String(64), primary_key=True),
    Column("project_id", String(64), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True),
    Column("environment_name", String(80), nullable=False, default="dev"),
    Column("name", String(100), nullable=False),
    Column("docker_name", String(200), nullable=False),
    Column("driver", String(40), nullable=False, default="bridge"),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Column("updated_at", DateTime(timezone=True), nullable=False),
    UniqueConstraint("project_id", "environment_name", "name"),
    UniqueConstraint("project_id", "environment_name", "docker_name"),
)

services = Table(
    "services",
    metadata,
    Column("id", String(64), primary_key=True),
    Column("project_id", String(64), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True),
    Column("name", String(100), nullable=False),
    Column("default_agent_id", String(200), nullable=False),
    Column("container_name", String(200), nullable=False),
    Column(
        "image_repository_id",
        String(64),
        ForeignKey("image_repositories.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    ),
    Column("build_enabled", Boolean, nullable=False, default=False),
    Column("build_agent_id", String(200), nullable=False, default=""),
    Column("github_installation_id", Integer, nullable=False, default=0),
    Column("github_repository_id", Integer, nullable=False, default=0),
    Column("github_repository_full_name", String(300), nullable=False, default=""),
    Column("default_git_branch", String(300), nullable=False, default="main"),
    Column("dockerfile_path", Text, nullable=False, default="Dockerfile"),
    Column("build_context_dir", Text, nullable=False, default="."),
    Column("multi_platform_build_enabled", Boolean, nullable=False, default=False),
    Column("build_platforms", JSON, nullable=False, default=list),
    Column("build_timeout_minutes", Integer, nullable=False, default=10),
    Column("ports", JSON, nullable=False, default=list),
    Column("env", JSON, nullable=False, default=dict),
    Column("volumes", JSON, nullable=False, default=list),
    Column("memory_limit_mb", Integer, nullable=False, default=0),
    Column("cpu_limit", Float, nullable=False, default=0),
    Column("restart_policy", String(80), nullable=False, default="unless-stopped"),
    Column("health_check_port", Integer, nullable=False, default=0),
    Column("health_check_path", Text, nullable=False, default="/"),
    Column("health_check_timeout_seconds", Integer, nullable=False),
    Column("health_check_interval_seconds", Integer, nullable=False),
    Column("health_check_retries", Integer, nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Column("updated_at", DateTime(timezone=True), nullable=False),
)

service_networks = Table(
    "service_networks",
    metadata,
    Column("service_id", String(64), ForeignKey("services.id", ondelete="CASCADE"), primary_key=True),
    Column("network_id", String(64), ForeignKey("project_networks.id", ondelete="CASCADE"), primary_key=True),
    Column("position", Integer, nullable=False, default=0),
)

service_environments = Table(
    "service_environments",
    metadata,
    Column("id", String(64), primary_key=True),
    Column("project_id", String(64), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True),
    Column("service_id", String(64), ForeignKey("services.id", ondelete="CASCADE"), nullable=False, index=True),
    Column("environment_name", String(80), nullable=False),
    Column("agent_id", String(200), nullable=False),
    Column("container_base_name", String(200), nullable=False),
    Column("container_name", String(300), nullable=False),
    Column("remark", String(100), nullable=False, default=""),
    Column("ports", JSON, nullable=False, default=list),
    Column("env", JSON, nullable=False, default=dict),
    Column("volumes", JSON, nullable=False, default=list),
    Column("memory_limit_mb", Integer, nullable=False, default=0),
    Column("cpu_limit", Float, nullable=False, default=0),
    Column("restart_policy", String(80), nullable=False, default="unless-stopped"),
    Column("enabled", Boolean, nullable=False, default=True),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Column("updated_at", DateTime(timezone=True), nullable=False),
    UniqueConstraint("service_id", "environment_name"),
)

service_environment_networks = Table(
    "service_environment_networks",
    metadata,
    Column("service_environment_id", String(64), ForeignKey("service_environments.id", ondelete="CASCADE"), primary_key=True),
    Column("network_id", String(64), ForeignKey("project_networks.id", ondelete="CASCADE"), primary_key=True),
    Column("position", Integer, nullable=False, default=0),
)

deployments = Table(
    "deployments",
    metadata,
    Column("id", String(64), primary_key=True),
    Column("project_id", String(64), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True),
    Column("service_id", String(64), ForeignKey("services.id", ondelete="CASCADE"), nullable=False, index=True),
    Column("environment_name", String(80), nullable=False, default="dev"),
    Column("target_agent_id", String(200), nullable=False),
    Column("container_name", String(200), nullable=False),
    Column("image_tag", String(200), nullable=False),
    Column("resolved_image", String(700), nullable=False),
    Column("status", String(40), nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Column("updated_at", DateTime(timezone=True), nullable=False),
    Column("started_at", DateTime(timezone=True), nullable=True),
    Column("finished_at", DateTime(timezone=True), nullable=True),
)

deployment_steps = Table(
    "deployment_steps",
    metadata,
    Column("id", String(64), primary_key=True),
    Column("deployment_id", String(64), ForeignKey("deployments.id", ondelete="CASCADE"), nullable=False, index=True),
    Column("name", String(120), nullable=False),
    Column("status", String(40), nullable=False),
    Column("command", Text, nullable=False, default=""),
    Column("stdout", Text, nullable=False, default=""),
    Column("stderr", Text, nullable=False, default=""),
    Column("operation_id", String(64), nullable=False, default=""),
    Column("operation_type", String(120), nullable=False, default=""),
    Column("operation_spec", JSON, nullable=False, default=dict),
    Column("result_code", String(80), nullable=False, default=""),
    Column("result_message", Text, nullable=False, default=""),
    Column("result_details", JSON, nullable=False, default=dict),
    Column("started_at", DateTime(timezone=True), nullable=True),
    Column("finished_at", DateTime(timezone=True), nullable=True),
    Column("exit_code", Integer, nullable=True),
)

image_builds = Table(
    "image_builds",
    metadata,
    Column("id", String(64), primary_key=True),
    Column("project_id", String(64), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True),
    Column("service_id", String(64), ForeignKey("services.id", ondelete="CASCADE"), nullable=False, index=True),
    Column("agent_id", String(200), nullable=False),
    Column("git_repository", Text, nullable=False),
    Column("git_branch", String(300), nullable=False),
    Column("build_context_dir", Text, nullable=False),
    Column("image_tag", String(200), nullable=False),
    Column("resolved_image", String(700), nullable=False),
    Column("multi_platform_build_enabled", Boolean, nullable=False, default=False),
    Column("build_platforms", JSON, nullable=False, default=list),
    Column("build_timeout_minutes", Integer, nullable=False, default=10),
    Column("build_number", Integer, nullable=False, default=0),
    Column("commit_sha", String(80), nullable=False, default=""),
    Column("trigger_type", String(40), nullable=False, default="Manual"),
    Column("trigger_ref", String(400), nullable=False, default=""),
    Column("trigger_payload", JSON, nullable=False, default=dict),
    Column("status", String(40), nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Column("updated_at", DateTime(timezone=True), nullable=False),
    Column("started_at", DateTime(timezone=True), nullable=True),
    Column("finished_at", DateTime(timezone=True), nullable=True),
)

image_build_steps = Table(
    "image_build_steps",
    metadata,
    Column("id", String(64), primary_key=True),
    Column("build_id", String(64), ForeignKey("image_builds.id", ondelete="CASCADE"), nullable=False, index=True),
    Column("name", String(120), nullable=False),
    Column("status", String(40), nullable=False),
    Column("command", Text, nullable=False, default=""),
    Column("stdout", Text, nullable=False, default=""),
    Column("stderr", Text, nullable=False, default=""),
    Column("started_at", DateTime(timezone=True), nullable=True),
    Column("finished_at", DateTime(timezone=True), nullable=True),
    Column("exit_code", Integer, nullable=True),
)

# Unified execution status. Celery owns delivery while PostgreSQL remains the
# queryable business state source.
tasks = Table(
    "tasks",
    metadata,
    Column("id", String(64), primary_key=True),
    Column("type", String(80), nullable=False, index=True),
    Column("status", String(40), nullable=False, index=True),
    Column("celery_task_id", String(64), nullable=False, unique=True),
    Column("resource_type", String(80), nullable=False),
    Column("resource_id", String(64), nullable=False, index=True),
    Column("requested_by", String(200), nullable=False, default="system"),
    Column("idempotency_key", String(300), nullable=True, unique=True),
    Column("attempt", Integer, nullable=False, default=0),
    Column("max_attempts", Integer, nullable=False, default=3),
    Column("error_code", String(100), nullable=True),
    Column("error_message", Text, nullable=True),
    Column("input", JSON, nullable=False, default=dict),
    Column("result", JSON, nullable=False, default=dict),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Column("updated_at", DateTime(timezone=True), nullable=False),
    Column("started_at", DateTime(timezone=True), nullable=True),
    Column("finished_at", DateTime(timezone=True), nullable=True),
)

agent_commands = Table(
    "agent_commands",
    metadata,
    Column("id", String(64), primary_key=True),
    Column("task_id", String(64), ForeignKey("tasks.id", ondelete="CASCADE"), nullable=False, index=True),
    Column("agent_id", String(200), nullable=False, index=True),
    Column("event", String(120), nullable=False),
    Column("operation", String(120), nullable=False),
    Column("payload", JSON, nullable=False, default=dict),
    Column("status", String(40), nullable=False),
    Column("attempt", Integer, nullable=False, default=1),
    Column("delivery_count", Integer, nullable=False, default=0),
    Column("deadline", DateTime(timezone=True), nullable=False),
    Column("result", JSON, nullable=False, default=dict),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Column("updated_at", DateTime(timezone=True), nullable=False),
    Column("delivered_at", DateTime(timezone=True), nullable=True),
    Column("finished_at", DateTime(timezone=True), nullable=True),
)

container_resource_samples = Table(
    "container_resource_samples",
    metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("agent_id", String(200), nullable=False, index=True),
    Column("container_name", String(300), nullable=False, index=True),
    Column("sampled_at", DateTime(timezone=True), nullable=False, index=True),
    Column("cpu_percent", Float, nullable=True),
    Column("memory_usage", String(100), nullable=False, default=""),
    Column("memory_limit", String(100), nullable=False, default=""),
    Column("memory_percent", Float, nullable=True),
    Column("disk_read_bytes", Integer, nullable=True),
    Column("disk_write_bytes", Integer, nullable=True),
    Column("network_rx_bytes", Integer, nullable=True),
    Column("network_tx_bytes", Integer, nullable=True),
)

Index(
    "ix_container_resource_lookup",
    container_resource_samples.c.agent_id,
    container_resource_samples.c.container_name,
    container_resource_samples.c.sampled_at,
)
