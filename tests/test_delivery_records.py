from __future__ import annotations

import asyncio
import base64
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from contextlib import nullcontext

from nacl.secret import SecretBox
import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.infrastructure.database import model_registry as _model_registry
from app.infrastructure.database.base import metadata
from app.modules.deliveries.repository import DeliveryRepository
from app.modules.deliveries.domain import GitDeliverySource
from app.modules.deliveries.domain import ImageDeliverySource
from app.modules.deliveries.router import (
    _delivery_statuses_from_state,
    _record_view,
    delivery_view,
    redeploy_delivery_record,
    rollback_delivery_record,
)
from app.modules.deliveries.schemas import (
    RedeployDeliveryRecordRequest,
    RollbackDeliveryRecordRequest,
)
from app.modules.deliveries.service import DeliveryRecordActive, DeliveryService
from app.modules.deployments.repository import PostgresDeploymentRepository
from app.modules.image_builds.domain import ImageBuild
from app.modules.image_builds.repository import PostgresImageBuildRepository
from app.modules.projects.domain import ProjectNetwork
from app.modules.services.domain import BranchTracking, DockerService, ServiceEnvironment
from app.modules.services.models import services
from app.shared.deployment_snapshots import (
    MASKED_SECRET,
    DeploymentSnapshotCodec,
    SnapshotEncryptionError,
)
from app.bootstrap.workflow_resources import PostgresWorkflowResourceLinker
from app.modules.workflows.domain import WorkflowGraph
from app.modules.workflows.repository import PostgresWorkflowRepository


def snapshot_key() -> str:
    return base64.b64encode(b"k" * SecretBox.KEY_SIZE).decode("ascii")


def seed_service(factory, service_id: str = "service-1") -> None:
    now = datetime.now(timezone.utc)
    with factory.begin() as session:
        session.execute(
            services.insert().values(
                id=service_id,
                project_id="project-1",
                name="api",
                image_repository_id="repository-1",
                build_enabled=True,
                build_agent_id=None,
                github_installation_id=None,
                github_repository_id=None,
                github_repository_full_name=None,
                github_repository_connected_at=None,
                dockerfile_path="Dockerfile",
                build_context_dir=".",
                multi_platform_build_enabled=False,
                build_platforms=[],
                build_timeout_minutes=10,
                health_check_enabled=False,
                health_check_port=None,
                health_check_path="/",
                health_check_timeout_seconds=5,
                health_check_interval_seconds=2,
                health_check_retries=5,
                created_at=now,
                updated_at=now,
            )
        )


def attach_workflow(
    factory,
    resource_type: str,
    resource_id: str,
    *,
    status: str = "Succeeded",
    outcome_code: str | None = None,
    finished_at=None,
):
    repository = PostgresWorkflowRepository(factory)
    run = repository.create_run(
        workflow_type=resource_type,
        definition_version=1,
        workflow_input={},
        graph=WorkflowGraph(()),
        resource_type=resource_type,
        resource_id=resource_id,
    )
    PostgresWorkflowResourceLinker(factory).link(resource_type, resource_id, run.id)
    repository.start_next_node(run.id)
    if status == "Succeeded":
        repository.complete_run(
            run.id,
            output={},
            outcome_code=outcome_code or f"{resource_type.upper()}_SUCCEEDED",
        )
    elif status == "Failed":
        repository.fail_run(run.id, "TEST_FAILED", "test failure")
    if finished_at is not None:
        from app.modules.workflows.models import workflow_runs
        from sqlalchemy import update

        with factory.begin() as session:
            session.execute(
                update(workflow_runs)
                .where(workflow_runs.c.id == run.id)
                .values(finished_at=finished_at)
            )
    return repository.get(run.id)


def mark_target_ready(factory, run, *, pushed_at=None):
    deployments = PostgresDeploymentRepository(factory)
    target = run.targets[0]
    deployment = deployments.create_deployment(
        project_id=run.project_id,
        service_id=run.service_id,
        environment_name=target.environment_name,
        target_agent_id="agent-1",
        container_name=f"container-{target.id}",
        image_tag="latest",
        resolved_image="registry.example/api:latest",
        image_digest="sha256:" + ("a" * 64),
        delivery_run_id=run.id,
    )
    target.deployment_id = deployment.id
    DeliveryRepository(factory).save(run)
    completed = attach_workflow(factory, "deployment", deployment.id)
    if pushed_at is not None:
        with factory.begin() as session:
            from app.modules.workflows.models import workflow_runs
            from sqlalchemy import update

            session.execute(
                update(workflow_runs)
                .where(workflow_runs.c.id == completed.id)
                .values(finished_at=pushed_at)
            )
    return deployment


def test_snapshot_encrypts_sensitive_values_and_public_view_masks_them():
    codec = DeploymentSnapshotCodec(snapshot_key())
    network = ProjectNetwork(
        id="network-1",
        project_id="project-1",
        name="default",
        docker_name="project_production_default",
    )
    service = DockerService(
        id="service-1",
        project_id="project-1",
        name="api",
        image_repository_id="repository-1",
        build_enabled=True,
        build_agent_id="builder-1",
        github_installation_id=10,
        github_repository_id=20,
        github_repository_full_name="acme/api",
        networks=[network],
        network_ids=[network.id],
    )
    environment = ServiceEnvironment(
        id="environment-1",
        project_id="project-1",
        service_id="service-1",
        environment_name="production",
        agent_id="agent-1",
        container_base_name="api",
        container_name="project_production_api",
        env=[
            {"key": "TOKEN", "value": "top-secret", "sensitive": True},
            {"key": "APP_ENV", "value": "production", "sensitive": False},
        ],
        networks=[network],
        network_ids=[network.id],
        branch_tracking=BranchTracking(
            enabled=True,
            operator="is",
            branches=["main"],
        ),
    )

    service_snapshot = codec.service_snapshot(
        service,
        image_repository="registry.example/acme/api",
    )
    environment_snapshot = codec.environment_snapshot(environment)

    assert "top-secret" not in str(environment_snapshot)
    restored = codec.restore_environment(environment_snapshot)
    assert restored.env[0]["value"] == "top-secret"
    public = codec.public_snapshot(service_snapshot, environment_snapshot)
    assert public["environment"]["env"][0]["value"] == MASKED_SECRET
    assert "ciphertext" not in str(public)
    assert public["environment"]["env"][1]["value"] == "production"


def test_snapshot_codec_rejects_missing_or_invalid_keys():
    for value in ("", "not-base64", base64.b64encode(b"short").decode("ascii")):
        try:
            DeploymentSnapshotCodec(value)
        except SnapshotEncryptionError:
            pass
        else:
            raise AssertionError("invalid snapshot encryption key was accepted")


def test_delivery_records_are_paginated_filtered_and_status_normalized():
    engine = create_engine("sqlite+pysqlite:///:memory:", future=True)
    metadata.create_all(engine)
    factory = sessionmaker(bind=engine, future=True)
    seed_service(factory)
    repository = DeliveryRepository(factory)
    now = datetime(2026, 7, 29, 12, 0, tzinfo=timezone.utc)

    older, _ = repository.create(
        project_id="project-1",
        service_id="service-1",
        trigger_id="delivery-older",
        source=GitDeliverySource("branch", "a" * 40, "main", "older"),
        pushed_at=now - timedelta(hours=1),
        trigger_payload={},
        environment_names=["production"],
        service_config_snapshot={"snapshot_version": 1},
        environment_snapshots={"production": {"snapshot_version": 1}},
    )
    mark_target_ready(factory, older)
    assert older.github_metadata == {
        "github_user": {"login": "", "avatar_url": "", "profile_url": ""},
        "commit_author": {"name": "", "email": "", "username": ""},
    }

    github_metadata = {
        "github_user": {
            "login": "octocat",
            "avatar_url": "https://avatars.example/octocat.png",
            "profile_url": "https://github.com/octocat",
        },
        "commit_author": {
            "name": "The Octocat",
            "email": "octocat@github.com",
            "username": "octocat",
        },
    }
    newer, _ = repository.create(
        project_id="project-1",
        service_id="service-1",
        trigger_id="delivery-newer",
        source=GitDeliverySource(
            "branch", "b" * 40, "release", "newer", github_metadata
        ),
        pushed_at=now,
        trigger_payload={},
        environment_names=["production", "staging"],
        service_config_snapshot={"snapshot_version": 1},
        environment_snapshots={
            "production": {"snapshot_version": 1},
            "staging": {"snapshot_version": 1},
        },
    )
    repository.create(
        project_id="project-1",
        service_id="service-1",
        trigger_id="delivery-image",
        source=ImageDeliverySource(
            "repository-1",
            "registry.example/acme/api",
            "latest",
            "sha256:" + ("f" * 64),
        ),
        pushed_at=now - timedelta(hours=2),
        trigger_payload={},
        environment_names=["production"],
    )

    page = repository.list_records("project-1", "service-1", page=1, page_size=2)
    assert page.total == 4
    assert [item.run.commit_message for item in page.items] == ["newer", "newer"]
    assert page.branches == ["main", "release"]
    assert page.environments == ["production", "staging"]
    assert page.items[0].run.github_metadata == github_metadata

    run_payload = delivery_view(page.items[0].run).model_dump()
    record_payload = _record_view(
        page.items[0],
        SimpleNamespace(
            deployment_service=SimpleNamespace(get_deployment=lambda _id: None)
        ),
    ).model_dump()
    for payload in (run_payload, record_payload):
        assert payload["source"]["github_metadata"] == github_metadata
        assert "github_username" not in payload
        assert "github_avatar_url" not in payload
        assert "github_profile_url" not in payload

    ready = repository.list_records(
        "project-1",
        "service-1",
        statuses=["Ready"],
    )
    assert ready.total == 1
    assert ready.items[0].run.id == older.id
    assert ready.items[0].public_status == "Ready"

    empty = repository.list_records(
        "project-1",
        "service-1",
        statuses=_delivery_statuses_from_state("empty"),
    )
    assert empty.total == 0
    assert empty.items == []

    filtered = repository.list_records(
        "project-1",
        "service-1",
        branches=["release"],
        environments=["staging"],
        pushed_from=now - timedelta(minutes=1),
        pushed_to=now + timedelta(minutes=1),
    )
    assert filtered.total == 1
    assert filtered.items[0].target.environment_name == "staging"
    assert filtered.items[0].public_status == "Pending"

    engine.dispose()


def test_delivery_record_state_filter_maps_api_values_and_rejects_invalid_values():
    assert _delivery_statuses_from_state(
        "READY,ERROR,BUILDING,INITIALIZING,BLOCKED"
    ) == ["Ready", "Error", "Running", "Pending", "Canceled"]
    assert _delivery_statuses_from_state(None) == []

    with pytest.raises(HTTPException) as exc_info:
        _delivery_statuses_from_state("READY,UNKNOWN")
    assert exc_info.value.status_code == 422


def test_record_view_exposes_current_delivery_trigger_and_source():
    base_run = SimpleNamespace(
        id="run-1",
        project_id="project-1",
        service_id="service-1",
        trigger_id="delivery-1",
        source=GitDeliverySource("branch", "a" * 40, "main", "Ship it"),
        pushed_at=datetime(2026, 7, 30, tzinfo=timezone.utc),
        image_build_id=None,
        trigger_payload={},
        started_at=None,
        finished_at=None,
        error_message="",
    )
    target = SimpleNamespace(
        id="target-1",
        deployment_id=None,
        environment_name="production",
        error_message="",
    )
    delivery_service = SimpleNamespace(
        deployment_service=SimpleNamespace(get_deployment=lambda _id: None),
        image_build_service=SimpleNamespace(get_build=lambda _id: None),
    )

    push = _record_view(
        SimpleNamespace(run=base_run, target=target, public_status="Ready"),
        delivery_service,
    )
    assert push.trigger_type == "push"
    assert push.source_delivery_target_id is None

    redeploy_run = SimpleNamespace(
        **{
            **vars(base_run),
            "trigger_id": "redeploy:new-run",
            "trigger_payload": {
                "rollback": {"source_delivery_target_id": "stale-rollback"},
                "redeploy": {"source_delivery_target_id": "source-redeploy"},
            },
        }
    )
    redeploy = _record_view(
        SimpleNamespace(run=redeploy_run, target=target, public_status="Ready"),
        delivery_service,
    )
    assert redeploy.trigger_type == "redeploy"
    assert redeploy.source_delivery_target_id == "source-redeploy"

    rollback_run = SimpleNamespace(
        **{
            **vars(base_run),
            "trigger_id": "rollback:new-run",
            "trigger_payload": {
                "redeploy": {"source_delivery_target_id": "stale-redeploy"},
                "rollback": {"source_delivery_target_id": "source-rollback"},
            },
        }
    )
    rollback = _record_view(
        SimpleNamespace(run=rollback_run, target=target, public_status="Ready"),
        delivery_service,
    )
    assert rollback.trigger_type == "rollback"
    assert rollback.source_delivery_target_id == "source-rollback"

    missing_source_run = SimpleNamespace(
        **{
            **vars(base_run),
            "trigger_id": "redeploy:missing-source",
            "trigger_payload": {"redeploy": {}},
        }
    )
    missing_source = _record_view(
        SimpleNamespace(
            run=missing_source_run,
            target=target,
            public_status="Ready",
        ),
        delivery_service,
    )
    assert missing_source.trigger_type == "redeploy"
    assert missing_source.source_delivery_target_id is None


def test_terminal_records_delete_per_target_and_preserve_shared_build():
    engine = create_engine("sqlite+pysqlite:///:memory:", future=True)
    metadata.create_all(engine)
    factory = sessionmaker(bind=engine, future=True)
    seed_service(factory)
    repository = DeliveryRepository(factory)
    deployment_repository = PostgresDeploymentRepository(factory)
    build_repository = PostgresImageBuildRepository(factory)

    run, _ = repository.create(
        project_id="project-1",
        service_id="service-1",
        trigger_id="delivery-delete",
        source=GitDeliverySource("branch", "a" * 40, "main"),
        trigger_payload={},
        environment_names=["production", "staging"],
    )
    build = build_repository.create_build(
        project_id=run.project_id,
        service_id=run.service_id,
        agent_id="builder-1",
        git_repository="acme/api",
        git_branch="main",
        dockerfile_path="Dockerfile",
        build_context_dir=".",
        image_tag="release-42",
        resolved_image="registry.example/acme/api:release-42",
        delivery_run_id=run.id,
    )
    run.image_build_id = build.id
    for target in run.targets:
        deployment = deployment_repository.create_deployment(
            project_id=run.project_id,
            service_id=run.service_id,
            environment_name=target.environment_name,
            target_agent_id=f"machine-{target.environment_name}",
            container_name=f"api-{target.environment_name}",
            image_tag=build.image_tag,
            resolved_image=build.resolved_image,
            delivery_run_id=run.id,
        )
        target.deployment_id = deployment.id
        target.status = "Succeeded"
    repository.save(run)

    first_target, final_target = run.targets
    assert repository.delete_record(first_target.id) is True
    remaining = repository.get(run.id)
    assert remaining is not None
    assert [target.id for target in remaining.targets] == [final_target.id]
    assert deployment_repository.get_deployment(first_target.deployment_id) is None
    assert build_repository.get_build(build.id) is not None

    assert repository.delete_record(final_target.id) is True
    assert repository.get(run.id) is None
    assert deployment_repository.get_deployment(final_target.deployment_id) is None
    assert build_repository.get_build(build.id) is not None
    engine.dispose()


def test_redeploy_uses_same_source_latest_settings_and_optional_existing_image():
    from app.core.config import settings

    engine = create_engine("sqlite+pysqlite:///:memory:", future=True)
    metadata.create_all(engine)
    factory = sessionmaker(bind=engine, future=True)
    seed_service(factory)
    repository = DeliveryRepository(factory)
    encoded_key = snapshot_key()
    previous_key = settings.DEPLOYMENT_SNAPSHOT_ENCRYPTION_KEY
    settings.DEPLOYMENT_SNAPSHOT_ENCRYPTION_KEY = encoded_key
    try:
        current_service = DockerService(
            id="service-1",
            project_id="project-1",
            name="api",
            image_repository_id="repository-1",
            image_repository="registry.example/acme/api",
            build_enabled=True,
            build_agent_id="latest-builder",
            github_installation_id=10,
            github_repository_id=20,
            github_repository_full_name="acme/api",
        )
        current_environment = ServiceEnvironment(
            id="environment-1",
            project_id="project-1",
            service_id="service-1",
            environment_name="production",
            agent_id="latest-runtime",
            container_base_name="api",
            container_name="project_production_api",
            branch_tracking=BranchTracking(
                enabled=True,
                operator="is",
                branches=["main"],
            ),
        )
        builds: dict[str, ImageBuild] = {}
        existing_build = ImageBuild(
            id="build-existing",
            project_id="project-1",
            service_id="service-1",
            agent_id="old-builder",
            git_repository="acme/api",
            git_branch="main",
            build_context_dir=".",
            image_tag="release-42",
            resolved_image="registry.example/acme/api:release-42",
            commit_sha="a" * 40,
            status="Succeeded",
        )
        builds[existing_build.id] = existing_build
        image_service = SimpleNamespace(
            service_repository=SimpleNamespace(
                get_service=lambda _service_id: current_service
            ),
            image_registry_service=SimpleNamespace(
                resolve_repository_full_name=lambda _repository_id: (
                    current_service.image_repository
                )
            ),
            get_build=lambda build_id: builds.get(build_id),
        )
        service = DeliveryService(
            repository,
            image_service,
            SimpleNamespace(),
            SimpleNamespace(
                get_environment=lambda _service_id, _name: current_environment
            ),
        )
        original, _ = repository.create(
            project_id="project-1",
            service_id="service-1",
            trigger_id="delivery-original",
            source=GitDeliverySource(
                "branch",
                "a" * 40,
                "main",
                "ship it",
                {
                "github_user": {
                    "login": "octocat",
                    "avatar_url": "https://avatars.example/octocat.png",
                    "profile_url": "https://github.com/octocat",
                },
                "commit_author": {
                    "name": "The Octocat",
                    "email": "octocat@github.com",
                    "username": "octocat",
                },
                },
            ),
            trigger_payload={"sender": "octocat"},
            environment_names=["production"],
        )
        original.status = "Succeeded"
        original.image_build_id = existing_build.id
        repository.save(original)
        mark_target_ready(factory, original)
        attach_workflow(factory, "delivery-run", original.id)

        rebuilt = service.redeploy_record(
            original.targets[0].id,
            image_strategy="rebuild",
        )
        assert rebuilt.git_branch == original.git_branch
        assert rebuilt.commit_sha == original.commit_sha
        assert rebuilt.github_metadata == original.github_metadata
        assert rebuilt.image_build_id is None
        assert [target.environment_name for target in rebuilt.targets] == [
            "production"
        ]
        codec = DeploymentSnapshotCodec(encoded_key)
        assert codec.restore_service(
            rebuilt.service_config_snapshot
        ).build_agent_id == "latest-builder"
        assert codec.restore_environment(
            rebuilt.targets[0].environment_config_snapshot
        ).agent_id == "latest-runtime"

        reused = service.redeploy_record(
            original.targets[0].id,
            image_strategy="reuse_existing",
        )
        assert reused.image_build_id == existing_build.id
        assert reused.github_metadata == original.github_metadata
        assert reused.trigger_payload["redeploy"]["image_strategy"] == (
            "reuse_existing"
        )

        image_run, _ = repository.create(
            project_id="project-1",
            service_id="service-1",
            trigger_id="manual-image:original",
            source=ImageDeliverySource(
                "repository-1",
                "registry.example/acme/api",
                "release-42",
                "sha256:" + ("4" * 64),
            ),
            trigger_payload={"manual": {"source_type": "image"}},
            environment_names=["production"],
        )
        image_run.status = "Succeeded"
        repository.save(image_run)
        mark_target_ready(factory, image_run)
        attach_workflow(factory, "delivery-run", image_run.id)
        image_redeploy = service.redeploy_record(
            image_run.targets[0].id,
            image_strategy="rebuild",
        )
        assert image_redeploy.source == image_run.source
        assert image_redeploy.image_build_id is None
        assert image_redeploy.trigger_payload["redeploy"]["image_strategy"] == (
            "reuse_existing"
        )

        original.targets[0].status = "Pending"
        original.status = "Queued"
        repository.save(original)
        with pytest.raises(DeliveryRecordActive):
            service.redeploy_record(
                original.targets[0].id,
                image_strategy="rebuild",
            )
        with pytest.raises(DeliveryRecordActive):
            service.delete_record(original.targets[0].id)
    finally:
        settings.DEPLOYMENT_SNAPSHOT_ENCRYPTION_KEY = previous_key
        engine.dispose()


def test_redeploy_endpoint_starts_delivery_workflow_and_returns_target_id():
    submitted: list[dict] = []
    run = SimpleNamespace(
        id="run-redeploy",
        project_id="project-1",
        service_id="service-1",
        targets=[SimpleNamespace(id="target-redeploy")],
    )
    delivery_service = SimpleNamespace(
        redeploy_record=lambda target_id, image_strategy: (
            run
            if target_id == "target-source"
            and image_strategy == "reuse_existing"
            else None
        )
    )
    workflow_launcher = SimpleNamespace(
        unit_of_work=lambda: nullcontext(),
        start=lambda **kwargs: (
            submitted.append(kwargs) or SimpleNamespace(id="workflow-redeploy")
        )
    )

    response = asyncio.run(
        redeploy_delivery_record(
            "target-source",
            RedeployDeliveryRecordRequest(image_strategy="reuse_existing"),
            SimpleNamespace(
                delivery_service=delivery_service,
                workflow_launcher=workflow_launcher,
            ),
            SimpleNamespace(id="internal-user-1"),
        ),
    )

    assert response.id == "target-redeploy"
    assert response.workflowRunId == "workflow-redeploy"
    assert submitted[0]["workflow_type"] == "delivery"
    assert submitted[0]["resource_id"] == "run-redeploy"
    assert submitted[0]["requested_by"] == "internal-user-1"
    assert submitted[0]["workflow_input"]["image_strategy"] == "reuse_existing"


def test_rollback_submission_uses_cached_runtime_and_persisted_digest():
    from app.core.config import settings

    engine = create_engine("sqlite+pysqlite:///:memory:", future=True)
    metadata.create_all(engine)
    factory = sessionmaker(bind=engine, future=True)
    seed_service(factory)
    repository = DeliveryRepository(factory)
    build_repository = PostgresImageBuildRepository(factory)
    deployment_repository = PostgresDeploymentRepository(factory)
    previous_key = settings.DEPLOYMENT_SNAPSHOT_ENCRYPTION_KEY
    settings.DEPLOYMENT_SNAPSHOT_ENCRYPTION_KEY = snapshot_key()
    try:
        current_service = DockerService(
            id="service-1",
            project_id="project-1",
            name="api",
            image_repository_id="repository-1",
            image_repository="registry.example/acme/api",
            build_enabled=True,
            build_agent_id="latest-builder",
            github_installation_id=10,
            github_repository_id=20,
            github_repository_full_name="acme/api",
        )
        current_environment = ServiceEnvironment(
            id="environment-current",
            project_id="project-1",
            service_id="service-1",
            environment_name="production",
            agent_id="latest-runtime",
            container_base_name="api",
            container_name="project_production_api",
            branch_tracking=BranchTracking(
                enabled=True,
                operator="is",
                branches=["main"],
            ),
        )
        old_environment = ServiceEnvironment(
            id="environment-old",
            project_id="project-1",
            service_id="service-1",
            environment_name="production",
            agent_id="old-runtime",
            container_base_name="api",
            container_name="project_production_api",
            branch_tracking=current_environment.branch_tracking,
        )
        codec = DeploymentSnapshotCodec(snapshot_key())

        def create_release(
            delivery_id: str,
            commit_sha: str,
            tag: str,
            digest: str,
            pushed_at: datetime,
            environment_snapshot: dict,
        ):
            run, _ = repository.create(
                project_id="project-1",
                service_id="service-1",
                trigger_id=delivery_id,
                source=GitDeliverySource(
                    "branch", commit_sha, "main", delivery_id
                ),
                trigger_payload={},
                environment_names=["production"],
                pushed_at=pushed_at,
                service_config_snapshot=codec.service_snapshot(
                    current_service,
                    image_repository=current_service.image_repository,
                ),
                environment_snapshots={
                    "production": environment_snapshot,
                },
            )
            build = build_repository.create_build(
                project_id=run.project_id,
                service_id=run.service_id,
                agent_id="builder-1",
                git_repository="acme/api",
                git_branch="main",
                dockerfile_path="Dockerfile",
                build_context_dir=".",
                image_tag=tag,
                resolved_image=f"registry.example/acme/api:{tag}",
                image_digest=digest,
                image_repository_id="repository-1",
                commit_sha=commit_sha,
                delivery_run_id=run.id,
            )
            deployment = deployment_repository.create_deployment(
                project_id=run.project_id,
                service_id=run.service_id,
                environment_name="production",
                target_agent_id="latest-runtime",
                container_name="project_production_api",
                image_tag=tag,
                resolved_image=build.resolved_image,
                image_digest=digest,
                image_repository_id="repository-1",
                delivery_run_id=run.id,
            )
            deployment.finished_at = pushed_at
            deployment_repository.save_deployment(deployment)
            run.image_build_id = build.id
            run.status = "Succeeded"
            run.targets[0].deployment_id = deployment.id
            repository.save(run)
            attach_workflow(factory, "image-build", build.id)
            attach_workflow(
                factory, "deployment", deployment.id, finished_at=pushed_at
            )
            attach_workflow(factory, "delivery-run", run.id)
            return run, build_repository.get_build(build.id)

        old_run, old_build = create_release(
            "delivery-old",
            "a" * 40,
            "1-aaaaaaa",
            "sha256:" + ("1" * 64),
            datetime(2026, 7, 29, 9, 0, tzinfo=timezone.utc),
            codec.environment_snapshot(old_environment),
        )
        current_run, current_build = create_release(
            "delivery-current",
            "b" * 40,
            "2-bbbbbbb",
            "sha256:" + ("2" * 64),
            datetime(2026, 7, 29, 10, 0, tzinfo=timezone.utc),
            codec.environment_snapshot(current_environment),
        )
        builds = {
            old_build.id: old_build,
            current_build.id: current_build,
        }
        image_registry_service = SimpleNamespace(
            resolve_repository_full_name=lambda _id: (
                "registry.example/acme/api"
            ),
            resolve_tag_digest=lambda *_args: pytest.fail(
                "rollback submission must not access the registry"
            ),
        )
        image_service = SimpleNamespace(
            service_repository=SimpleNamespace(
                get_service=lambda _id: current_service
            ),
            image_registry_service=image_registry_service,
            get_build=lambda build_id: builds.get(build_id),
        )
        runtime_service = SimpleNamespace(
            refresh_status=lambda *_args: pytest.fail(
                "rollback submission must not refresh the agent"
            ),
            snapshot_store=SimpleNamespace(
                get=lambda *_args: asyncio.sleep(
                    0,
                    result=SimpleNamespace(
                        exists=True,
                        running=True,
                        image=(
                            "registry.example/acme/api@"
                            f"{current_build.image_digest}"
                        ),
                        image_build=SimpleNamespace(
                            commit_sha=current_run.commit_sha
                        ),
                    ),
                )
            ),
            agent_online=lambda _agent_id: True,
        )
        delivery_service = DeliveryService(
            repository,
            image_service,
            SimpleNamespace(
                get_deployment=deployment_repository.get_deployment
            ),
            SimpleNamespace(
                get_environment=lambda _service_id, _name: current_environment
            ),
            runtime_service,
        )

        preview = asyncio.run(
            delivery_service.rollback_preview(old_run.targets[0].id)
        )
        assert preview["allowed"] is True, preview
        assert preview["validation_pending"] is True
        assert preview["current"]["id"] == current_run.targets[0].id
        assert preview["target"]["image_tag"] == old_build.image_tag

        current_preview = asyncio.run(
            delivery_service.rollback_preview(current_run.targets[0].id)
        )
        assert current_preview["allowed"] is True
        assert current_preview["disabled_reason"] == ""

        latest = asyncio.run(
            delivery_service.rollback_record(
                old_run.targets[0].id,
                config_strategy="latest",
                request_id="request-latest",
            )
        )
        assert latest.image_build_id == old_build.id
        assert latest.trigger_payload["rollback"]["current_delivery_target_id"] == ""
        assert latest.trigger_payload["rollback"]["image_digest"] == (
            old_build.image_digest
        )
        assert codec.restore_environment(
            latest.targets[0].environment_config_snapshot
        ).agent_id == "latest-runtime"
        duplicate = asyncio.run(
            delivery_service.rollback_record(
                old_run.targets[0].id,
                config_strategy="latest",
                request_id="request-latest",
            )
        )
        assert duplicate.id == latest.id

        latest.status = "Succeeded"
        repository.save(latest)
        target = asyncio.run(
            delivery_service.rollback_record(
                old_run.targets[0].id,
                config_strategy="target",
            )
        )
        assert target.image_build_id == old_build.id
        assert codec.restore_environment(
            target.targets[0].environment_config_snapshot
        ).agent_id == "old-runtime"

    finally:
        settings.DEPLOYMENT_SNAPSHOT_ENCRYPTION_KEY = previous_key
        engine.dispose()


def test_rollback_endpoint_starts_delivery_workflow_and_returns_target_id():
    submitted: list[dict] = []
    run = SimpleNamespace(
        id="run-rollback",
        project_id="project-1",
        service_id="service-1",
        targets=[SimpleNamespace(id="target-rollback")],
    )

    async def rollback_record(target_id, config_strategy, request_id=None):
        assert target_id == "target-source"
        assert config_strategy == "target"
        assert request_id == "request-1"
        return run

    response = asyncio.run(
        rollback_delivery_record(
            "target-source",
            RollbackDeliveryRecordRequest(config_strategy="target"),
            SimpleNamespace(
                delivery_service=SimpleNamespace(
                    rollback_record=rollback_record
                ),
                workflow_launcher=SimpleNamespace(
                    unit_of_work=lambda: nullcontext(),
                    start=lambda **kwargs: (
                        submitted.append(kwargs)
                        or SimpleNamespace(id="workflow-rollback")
                    )
                ),
            ),
            "request-1",
            SimpleNamespace(id="internal-user-1"),
        )
    )

    assert response.id == "target-rollback"
    assert response.workflowRunId == "workflow-rollback"
    assert submitted[0]["workflow_type"] == "delivery"
    assert submitted[0]["resource_id"] == "run-rollback"
    assert submitted[0]["requested_by"] == "internal-user-1"
    assert submitted[0]["idempotency_key"] == (
        "rollback:service-1:request-1"
    )
    assert submitted[0]["workflow_input"]["config_strategy"] == "target"
