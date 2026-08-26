from __future__ import annotations

from pathlib import Path

from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import DateTime, create_engine, inspect

from app.infrastructure.database import model_registry as _model_registry
from app.infrastructure.database.base import metadata


ROOT = Path(__file__).resolve().parents[1]
APPLICATION_TABLES = set(metadata.tables)


def _config(database_url: str) -> Config:
    config = Config(str(ROOT / "alembic.ini"))
    config.attributes["database_url"] = database_url
    return config


def test_revision_graph_has_one_base_and_one_head() -> None:
    scripts = ScriptDirectory.from_config(_config("sqlite://"))

    assert len(scripts.get_bases()) == 1
    assert len(scripts.get_heads()) == 1
    assert scripts.get_bases() == scripts.get_heads()


def test_migrations_upgrade_downgrade_and_upgrade_again(tmp_path: Path) -> None:
    database_path = tmp_path / "migrations.sqlite3"
    database_url = f"sqlite:///{database_path}"
    config = _config(database_url)
    engine = create_engine(database_url)

    command.upgrade(config, "head")
    assert APPLICATION_TABLES <= set(inspect(engine).get_table_names())

    command.downgrade(config, "base")
    assert APPLICATION_TABLES.isdisjoint(inspect(engine).get_table_names())

    command.upgrade(config, "head")
    assert APPLICATION_TABLES <= set(inspect(engine).get_table_names())
    engine.dispose()


def test_head_schema_matches_sqlalchemy_metadata(tmp_path: Path) -> None:
    database_path = tmp_path / "schema-match.sqlite3"
    database_url = f"sqlite:///{database_path}"
    config = _config(database_url)
    engine = create_engine(database_url)

    command.upgrade(config, "head")

    with engine.connect() as connection:
        migration_context = MigrationContext.configure(
            connection,
            opts={
                "compare_type": True,
                "compare_server_default": True,
            },
        )
        assert compare_metadata(migration_context, metadata) == []
    engine.dispose()


def test_initial_revision_creates_expected_constraints_and_indexes(
    tmp_path: Path,
) -> None:
    database_path = tmp_path / "delivery-schema.sqlite3"
    database_url = f"sqlite:///{database_path}"
    config = _config(database_url)
    engine = create_engine(database_url)

    command.upgrade(config, "head")
    inspector = inspect(engine)
    table_names = set(inspector.get_table_names())

    assert {
        "users",
        "project_members",
        "delivery_runs",
        "delivery_targets",
        "deployments",
        "image_builds",
        "container_runtime_snapshots",
        "project_environment_networks",
        "agent_command_requests",
        "agent_commands",
    } <= table_names

    agent_columns = {
        column["name"]: column
        for column in inspector.get_columns("agents")
    }
    for column_name in (
        "os_family",
        "os_name",
        "os_version",
        "kernel_version",
        "architecture",
    ):
        assert agent_columns[column_name]["nullable"] is False

    user_primary_key = inspector.get_pk_constraint("users")
    assert user_primary_key["constrained_columns"] == ["id"]
    user_indexes = {index["name"]: index for index in inspector.get_indexes("users")}
    assert user_indexes["ix_users_sso_user_id"]["unique"] == 1
    member_foreign_keys = {
        tuple(foreign_key["constrained_columns"]): (
            foreign_key["referred_table"],
            tuple(foreign_key["referred_columns"]),
        )
        for foreign_key in inspector.get_foreign_keys("project_members")
    }
    assert member_foreign_keys[("user_id",)] == ("users", ("id",))
    member_indexes = {index["name"]: index for index in inspector.get_indexes("project_members")}
    assert member_indexes["uq_project_members_single_owner"]["unique"] == 1
    assert {
        "commands",
        "command_results",
        "service_environment_networks",
    }.isdisjoint(table_names)

    snapshot_primary_key = inspector.get_pk_constraint("container_runtime_snapshots")
    assert snapshot_primary_key["constrained_columns"] == ["service_environment_id"]
    snapshot_indexes = {
        index["name"] for index in inspector.get_indexes("container_runtime_snapshots")
    }
    assert "ix_container_runtime_snapshots_sampled_at" in snapshot_indexes

    delivery_foreign_tables = {
        foreign_key["referred_table"]
        for foreign_key in inspector.get_foreign_keys("delivery_runs")
    }
    assert delivery_foreign_tables == {"services", "workflow_runs"}

    target_unique_constraints = {
        constraint["name"]
        for constraint in inspector.get_unique_constraints("delivery_targets")
    }
    assert "uq_delivery_target_environment" in target_unique_constraints

    delivery_indexes = {
        index["name"] for index in inspector.get_indexes("delivery_runs")
    }
    assert "ix_delivery_service_branch" in delivery_indexes
    delivery_columns = {
        column["name"]: column
        for column in inspector.get_columns("delivery_runs")
    }
    assert delivery_columns["source_kind"]["nullable"] is False
    assert delivery_columns["trigger_id"]["nullable"] is False
    assert delivery_columns["github_metadata"]["nullable"] is True
    assert delivery_columns["git_branch"]["nullable"] is True
    assert delivery_columns["image_digest"]["nullable"] is True
    assert {
        "github_username",
        "github_avatar_url",
        "github_profile_url",
    }.isdisjoint(delivery_columns)

    image_build_columns = {
        column["name"]: column
        for column in inspector.get_columns("image_builds")
    }
    deployment_columns = {
        column["name"]: column
        for column in inspector.get_columns("deployments")
    }
    assert image_build_columns["image_digest"]["nullable"] is False
    assert "project_id" not in image_build_columns
    assert deployment_columns["image_digest"]["nullable"] is False
    assert deployment_columns["image_repository_id"]["nullable"] is False
    assert "project_id" not in deployment_columns

    environment_columns = {
        column["name"]: column
        for column in inspector.get_columns("service_environments")
    }
    assert "project_id" not in environment_columns
    assert "environment_name" not in environment_columns
    assert environment_columns["project_environment_id"]["nullable"] is False
    for column_name in (
        "branch_tracking_enabled",
        "branch_match_operator",
        "branch_match_values",
    ):
        assert environment_columns[column_name]["nullable"] is False

    service_column_details = {
        column["name"]: column for column in inspector.get_columns("services")
    }
    service_columns = set(service_column_details)
    assert "default_git_branch" not in service_columns
    assert service_column_details["github_repository_connected_at"]["nullable"] is True
    assert service_column_details["health_check_enabled"]["nullable"] is False
    assert service_column_details["health_check_port"]["nullable"] is True
    assert {
        "default_agent_id",
        "container_name",
        "ports",
        "env",
        "volumes",
        "memory_limit_mb",
        "cpu_limit",
        "restart_policy",
    }.isdisjoint(service_columns)
    assert "enabled" not in environment_columns

    namespace_columns = {
        column["name"]: column
        for column in inspector.get_columns("image_namespaces")
    }
    assert namespace_columns["credentials"]["nullable"] is False
    assert {
        "username",
        "password",
        "api_client_id",
        "api_client_secret",
    }.isdisjoint(namespace_columns)

    terminal_columns = {
        column["name"]: column
        for column in inspector.get_columns("terminal_sessions")
    }
    for timestamp_column in ("created_at", "updated_at", "last_active_at"):
        assert isinstance(terminal_columns[timestamp_column]["type"], DateTime)

    service_unique_constraints = {
        constraint["name"]
        for constraint in inspector.get_unique_constraints("services")
    }
    environment_unique_constraints = {
        constraint["name"]
        for constraint in inspector.get_unique_constraints("service_environments")
    }
    assert "uq_service_project_name" in service_unique_constraints
    assert "uq_service_environment_runtime_target" in environment_unique_constraints
    engine.dispose()


def test_revision_uses_explicit_alembic_operations() -> None:
    revisions = list((ROOT / "migrations" / "versions").glob("*.py"))

    assert len(revisions) == 1
    source = revisions[0].read_text(encoding="utf-8")
    assert "op.create_table(" in source
    assert "create_all(" not in source
