from __future__ import annotations

import ast
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def test_expected_business_modules_exist() -> None:
    expected = {
        "agents", "auth", "container_runtime", "deployments", "image_builds",
        "image_registries", "projects", "services", "workflows", "terminal_sessions",
    }
    actual = {path.name for path in (ROOT / "app" / "modules").iterdir() if path.is_dir()}
    assert expected <= actual


def test_legacy_top_level_compatibility_packages_are_removed() -> None:
    legacy_packages = {
        "api", "db", "deployments", "image_registries", "repositories",
        "schemas", "services", "tasks", "ws",
    }
    assert all(not (ROOT / "app" / package).exists() for package in legacy_packages)


def test_infrastructure_does_not_depend_on_business_modules() -> None:
    infrastructure = ROOT / "app" / "infrastructure"
    violations: list[str] = []
    for path in infrastructure.rglob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.module:
                # Concrete adapters may type against a module's public domain
                # values, but never its services or repositories.
                allowed_domain_port = node.module.split(".")[-1] in {
                    "domain",
                    "schemas",
                }
                allowed_model_registration = path.name == "model_registry.py"
                if (
                    "modules" in node.module.split(".")
                    and not allowed_domain_port
                    and not allowed_model_registration
                ):
                    violations.append(f"{path.relative_to(ROOT)}:{node.lineno}")
            elif isinstance(node, ast.Import):
                for alias in node.names:
                    if alias.name.startswith("app.modules"):
                        violations.append(f"{path.relative_to(ROOT)}:{node.lineno}")
    assert violations == []


def test_routes_do_not_use_an_application_wide_service_locator() -> None:
    assert not (ROOT / "app" / "api" / "dependencies.py").exists()
    for path in (ROOT / "app" / "api").glob("*_routes.py"):
        source = path.read_text(encoding="utf-8")
        assert "from .dependencies import ApiDependencies" not in source
        assert "app.state.api_dependencies" not in source


def test_celery_contract_uses_one_generic_workflow_task() -> None:
    source = "\n".join(
        path.read_text(encoding="utf-8")
        for path in (ROOT / "app" / "modules").glob("*/tasks.py")
    )
    expected = {
        "devops.execute_workflow", "devops.sync_image_registries",
        "devops.sample_container_resources",
    }
    assert all(name in source for name in expected)
    assert "devops.run_image_build" not in source
    assert "devops.run_deployment" not in source


def test_database_table_names_remain_stable() -> None:
    from app.infrastructure.database.base import metadata
    from app.infrastructure.database import model_registry as _model_registry

    expected = {
        "agents", "agent_presence", "agent_command_requests",
        "terminal_sessions", "terminal_replay_chunks", "image_registries",
        "image_namespaces", "image_repositories", "image_tags", "projects",
        "project_environments", "project_networks", "project_environment_networks", "services",
        "service_networks", "service_environments",
            "deployments", "image_builds",
            "delivery_runs", "delivery_targets", "delivery_leases", "agent_commands",
            "workflow_runs", "workflow_node_runs", "workflow_node_attempts",
            "workflow_dispatch_outbox", "execution_log_streams", "execution_log_events",
            "container_resource_samples",
        "container_runtime_snapshots",
        "users", "project_members",
    }
    assert set(metadata.tables) == expected


def test_every_project_scoped_route_declares_a_project_permission_dependency() -> None:
    from app.main import app
    from app.modules.projects.access import RequireProjectPermission

    indirect_project_resources = (
        "/api/workflow-runs/{run_id}",
        "/api/workflow-node-attempts/{attempt_id}",
        "/api/image-builds/{build_id}",
        "/api/deployments/{deployment_id}",
        "/api/delivery-runs/{delivery_run_id}",
        "/api/delivery-records/{delivery_target_id}",
    )
    violations: list[str] = []
    for route in app.routes:
        dependant = getattr(route, "dependant", None)
        if dependant is None:
            continue
        path = route.path
        project_scoped = "/api/projects/{project_id}" in path or path.startswith(
            indirect_project_resources
        )
        if not project_scoped:
            continue
        if not any(
            isinstance(dependency.call, RequireProjectPermission)
            for dependency in dependant.dependencies
        ):
            violations.append(f"{sorted(route.methods or [])} {path}")
    assert violations == []


def test_read_like_post_routes_declare_read_permission_explicitly() -> None:
    from app.main import app
    from app.modules.projects.access import RequireProjectPermission
    from app.modules.projects.domain import ProjectPermission

    route = next(
        route
        for route in app.routes
        if route.path == "/api/projects/{project_id}/services/compose/parse"
    )
    permissions = [
        dependency.call.permission
        for dependency in route.dependant.dependencies
        if isinstance(dependency.call, RequireProjectPermission)
    ]
    assert permissions == [ProjectPermission.READ]
