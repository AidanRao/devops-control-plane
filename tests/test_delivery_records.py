from __future__ import annotations

import asyncio
import base64
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

from nacl.secret import SecretBox
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.infrastructure.database import model_registry as _model_registry
from app.infrastructure.database.base import metadata
from app.modules.deliveries.repository import DeliveryRepository
from app.modules.deliveries.router import redeploy_delivery_record
from app.modules.deliveries.schemas import RedeployDeliveryRecordRequest
from app.modules.deliveries.service import DeliveryRecordActive, DeliveryService
from app.modules.deployments.repository import PostgresDeploymentRepository
from app.modules.image_builds.domain import ImageBuild
from app.modules.image_builds.repository import PostgresImageBuildRepository
from app.modules.projects.domain import ProjectNetwork
from app.modules.services.domain import BranchTracking, DockerService, ServiceEnvironment
from app.shared.deployment_snapshots import (
    MASKED_SECRET,
    DeploymentSnapshotCodec,
    SnapshotEncryptionError,
)


def snapshot_key() -> str:
    return base64.b64encode(b"k" * SecretBox.KEY_SIZE).decode("ascii")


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
    repository = DeliveryRepository(sessionmaker(bind=engine, future=True))
    now = datetime(2026, 7, 29, 12, 0, tzinfo=timezone.utc)

    older, _ = repository.create(
        project_id="project-1",
        service_id="service-1",
        github_delivery_id="delivery-older",
        git_branch="main",
        commit_sha="a" * 40,
        commit_message="older",
        pushed_at=now - timedelta(hours=1),
        trigger_payload={},
        environment_names=["production"],
        service_config_snapshot={"snapshot_version": 1},
        environment_snapshots={"production": {"snapshot_version": 1}},
    )
    older.targets[0].status = "Succeeded"
    repository.save(older)

    newer, _ = repository.create(
        project_id="project-1",
        service_id="service-1",
        github_delivery_id="delivery-newer",
        git_branch="release",
        commit_sha="b" * 40,
        commit_message="newer",
        pushed_at=now,
        trigger_payload={},
        environment_names=["production", "staging"],
        service_config_snapshot={"snapshot_version": 1},
        environment_snapshots={
            "production": {"snapshot_version": 1},
            "staging": {"snapshot_version": 1},
        },
    )

    page = repository.list_records("project-1", "service-1", page=1, page_size=2)
    assert page.total == 3
    assert [item.run.commit_message for item in page.items] == ["newer", "newer"]
    assert page.branches == ["main", "release"]
    assert page.environments == ["production", "staging"]

    ready = repository.list_records(
        "project-1",
        "service-1",
        statuses=["Ready"],
    )
    assert ready.total == 1
    assert ready.items[0].run.id == older.id
    assert ready.items[0].public_status == "Ready"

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


def test_terminal_records_delete_per_target_and_preserve_shared_build():
    engine = create_engine("sqlite+pysqlite:///:memory:", future=True)
    metadata.create_all(engine)
    factory = sessionmaker(bind=engine, future=True)
    repository = DeliveryRepository(factory)
    deployment_repository = PostgresDeploymentRepository(factory)
    build_repository = PostgresImageBuildRepository(factory)

    run, _ = repository.create(
        project_id="project-1",
        service_id="service-1",
        github_delivery_id="delivery-delete",
        git_branch="main",
        commit_sha="a" * 40,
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
        status="Succeeded",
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
            status="Succeeded",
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
            github_delivery_id="delivery-original",
            git_branch="main",
            commit_sha="a" * 40,
            commit_message="ship it",
            trigger_payload={"sender": "octocat"},
            environment_names=["production"],
        )
        original.status = "Succeeded"
        original.image_build_id = existing_build.id
        original.targets[0].status = "Succeeded"
        repository.save(original)

        rebuilt = service.redeploy_record(
            original.targets[0].id,
            image_strategy="rebuild",
        )
        assert rebuilt.git_branch == original.git_branch
        assert rebuilt.commit_sha == original.commit_sha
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
        assert reused.trigger_payload["redeploy"]["image_strategy"] == (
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


def test_redeploy_endpoint_enqueues_delivery_task_and_returns_target_id():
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
    task_service = SimpleNamespace(
        submit=lambda **kwargs: (
            submitted.append(kwargs) or SimpleNamespace(id="task-redeploy")
        )
    )

    response = asyncio.run(
        redeploy_delivery_record(
            "target-source",
            RedeployDeliveryRecordRequest(image_strategy="reuse_existing"),
            SimpleNamespace(
                delivery_service=delivery_service,
                task_service=task_service,
            ),
        ),
    )

    assert response.id == "target-redeploy"
    assert response.taskId == "task-redeploy"
    assert submitted[0]["celery_task_name"] == "devops.run_delivery"
    assert submitted[0]["resource_id"] == "run-redeploy"
    assert submitted[0]["payload"]["image_strategy"] == "reuse_existing"
