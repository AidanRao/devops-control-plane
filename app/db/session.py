from __future__ import annotations

from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import sessionmaker

from ..config import settings
from .schema import metadata


engine = create_engine(settings.DATABASE_URL, future=True, pool_pre_ping=True)
SessionLocal = sessionmaker(bind=engine, future=True)


def ensure_build_columns(target_engine) -> None:
    inspector = inspect(target_engine)
    table_names = set(inspector.get_table_names())
    statements = []
    if "project_networks" not in table_names and "projects" in table_names:
        statements.append(
            "CREATE TABLE project_networks ("
            "id VARCHAR(64) PRIMARY KEY, "
            "project_id VARCHAR(64) NOT NULL, "
            "name VARCHAR(100) NOT NULL, "
            "docker_name VARCHAR(200) NOT NULL UNIQUE, "
            "driver VARCHAR(40) NOT NULL DEFAULT 'bridge', "
            "created_at DATETIME NOT NULL, "
            "updated_at DATETIME NOT NULL, "
            "FOREIGN KEY(project_id) REFERENCES projects (id) ON DELETE CASCADE"
            ")"
        )
    if "services" in table_names:
        existing = {column["name"] for column in inspector.get_columns("services")}
        service_additions = {
            "github_installation_id": (
                "ALTER TABLE services ADD COLUMN github_installation_id INTEGER NOT NULL DEFAULT 0"
            ),
            "github_repository_id": (
                "ALTER TABLE services ADD COLUMN github_repository_id INTEGER NOT NULL DEFAULT 0"
            ),
            "github_repository_full_name": (
                "ALTER TABLE services ADD COLUMN github_repository_full_name VARCHAR(300) NOT NULL DEFAULT ''"
            ),
            "default_git_branch": (
                "ALTER TABLE services ADD COLUMN "
                "default_git_branch VARCHAR(300) NOT NULL DEFAULT 'main'"
            ),
            "dockerfile_path": (
                "ALTER TABLE services ADD COLUMN "
                "dockerfile_path TEXT NOT NULL DEFAULT 'Dockerfile'"
            ),
            "multi_platform_build_enabled": (
                "ALTER TABLE services ADD COLUMN "
                "multi_platform_build_enabled BOOLEAN NOT NULL DEFAULT FALSE"
            ),
            "build_platforms": (
                "ALTER TABLE services ADD COLUMN "
                "build_platforms JSON NOT NULL DEFAULT '[]'"
            ),
            "build_timeout_minutes": (
                "ALTER TABLE services ADD COLUMN "
                "build_timeout_minutes INTEGER NOT NULL DEFAULT 10"
            ),
            "memory_limit_mb": (
                "ALTER TABLE services ADD COLUMN "
                "memory_limit_mb INTEGER NOT NULL DEFAULT 0"
            ),
            "cpu_limit": (
                "ALTER TABLE services ADD COLUMN "
                "cpu_limit FLOAT NOT NULL DEFAULT 0"
            ),
        }
        statements.extend(
            statement
            for column, statement in service_additions.items()
            if column not in existing
        )
        if "service_networks" not in table_names:
            statements.append(
                "CREATE TABLE service_networks ("
                "service_id VARCHAR(64) NOT NULL, "
                "network_id VARCHAR(64) NOT NULL, "
                "position INTEGER NOT NULL DEFAULT 0, "
                "PRIMARY KEY (service_id, network_id), "
                "FOREIGN KEY(service_id) REFERENCES services (id) ON DELETE CASCADE, "
                "FOREIGN KEY(network_id) REFERENCES project_networks (id) ON DELETE CASCADE"
                ")"
            )

    if "image_builds" in table_names:
        existing = {column["name"] for column in inspector.get_columns("image_builds")}
        build_additions = {
            "multi_platform_build_enabled": (
                "ALTER TABLE image_builds ADD COLUMN "
                "multi_platform_build_enabled BOOLEAN NOT NULL DEFAULT FALSE"
            ),
            "build_platforms": (
                "ALTER TABLE image_builds ADD COLUMN "
                "build_platforms JSON NOT NULL DEFAULT '[]'"
            ),
            "build_timeout_minutes": (
                "ALTER TABLE image_builds ADD COLUMN "
                "build_timeout_minutes INTEGER NOT NULL DEFAULT 10"
            ),
            "build_number": (
                "ALTER TABLE image_builds ADD COLUMN "
                "build_number INTEGER NOT NULL DEFAULT 0"
            ),
            "commit_sha": (
                "ALTER TABLE image_builds ADD COLUMN "
                "commit_sha VARCHAR(80) NOT NULL DEFAULT ''"
            ),
            "trigger_type": (
                "ALTER TABLE image_builds ADD COLUMN "
                "trigger_type VARCHAR(40) NOT NULL DEFAULT 'Manual'"
            ),
            "trigger_ref": (
                "ALTER TABLE image_builds ADD COLUMN "
                "trigger_ref VARCHAR(400) NOT NULL DEFAULT ''"
            ),
            "trigger_payload": (
                "ALTER TABLE image_builds ADD COLUMN "
                "trigger_payload JSON NOT NULL DEFAULT '{}'"
            ),
        }
        statements.extend(
            statement
            for column, statement in build_additions.items()
            if column not in existing
        )

    if "image_namespaces" in table_names:
        existing = {column["name"] for column in inspector.get_columns("image_namespaces")}
        namespace_additions = {
            "api_client_id": (
                "ALTER TABLE image_namespaces ADD COLUMN "
                "api_client_id VARCHAR(300) NOT NULL DEFAULT ''"
            ),
            "api_client_secret": (
                "ALTER TABLE image_namespaces ADD COLUMN "
                "api_client_secret VARCHAR(1000) NOT NULL DEFAULT ''"
            ),
        }
        statements.extend(
            statement
            for column, statement in namespace_additions.items()
            if column not in existing
        )

    if "service_environments" in table_names:
        existing = {column["name"] for column in inspector.get_columns("service_environments")}
        service_environment_additions = {
            "remark": (
                "ALTER TABLE service_environments ADD COLUMN "
                "remark VARCHAR(100) NOT NULL DEFAULT ''"
            ),
        }
        statements.extend(
            statement
            for column, statement in service_environment_additions.items()
            if column not in existing
        )

    if "deployment_steps" in table_names:
        existing = {column["name"] for column in inspector.get_columns("deployment_steps")}
        deployment_step_additions = {
            "operation_id": (
                "ALTER TABLE deployment_steps ADD COLUMN "
                "operation_id VARCHAR(64) NOT NULL DEFAULT ''"
            ),
            "operation_type": (
                "ALTER TABLE deployment_steps ADD COLUMN "
                "operation_type VARCHAR(120) NOT NULL DEFAULT ''"
            ),
            "operation_spec": (
                "ALTER TABLE deployment_steps ADD COLUMN "
                "operation_spec JSON NOT NULL DEFAULT '{}'"
            ),
            "result_code": (
                "ALTER TABLE deployment_steps ADD COLUMN "
                "result_code VARCHAR(80) NOT NULL DEFAULT ''"
            ),
            "result_message": (
                "ALTER TABLE deployment_steps ADD COLUMN "
                "result_message TEXT NOT NULL DEFAULT ''"
            ),
            "result_details": (
                "ALTER TABLE deployment_steps ADD COLUMN "
                "result_details JSON NOT NULL DEFAULT '{}'"
            ),
        }
        statements.extend(
            statement
            for column, statement in deployment_step_additions.items()
            if column not in existing
        )

    with target_engine.begin() as connection:
        for statement in statements:
            connection.execute(text(statement))


def ensure_service_build_columns(target_engine) -> None:
    ensure_build_columns(target_engine)


def init_database() -> None:
    metadata.create_all(engine)
    ensure_build_columns(engine)
