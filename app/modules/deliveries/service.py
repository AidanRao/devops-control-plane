from __future__ import annotations

import uuid
from datetime import datetime
from typing import Optional

from ...core.config import settings
from ...shared.utils import utcnow
from ..deployments.service import DeploymentService
from ..image_builds.service import ImageBuildService
from ..container_runtime.service import ContainerRuntimeService
from ..services.repository import ServiceEnvironmentRepository
from .domain import (
    DeliveryRun,
    DeliveryTarget,
    GitDeliverySource,
    ImageDeliverySource,
)
from .repository import DeliveryRepository
from ...shared.deployment_snapshots import DeploymentSnapshotCodec


class DeliveryBusy(RuntimeError):
    pass


class DeliveryRecordActive(RuntimeError):
    pass


class DeliveryService:
    def __init__(
        self,
        repository: DeliveryRepository,
        image_build_service: ImageBuildService,
        deployment_service: DeploymentService,
        service_environment_repository: ServiceEnvironmentRepository,
        container_runtime_service: ContainerRuntimeService | None = None,
    ) -> None:
        self.repository = repository
        self.image_build_service = image_build_service
        self.deployment_service = deployment_service
        self.service_environment_repository = service_environment_repository
        self.container_runtime_service = container_runtime_service

    def list_runs(self, project_id: str, service_id: str) -> list[DeliveryRun]:
        return self.repository.list_runs(project_id, service_id)

    def get_run(self, delivery_run_id: str) -> Optional[DeliveryRun]:
        return self.repository.get(delivery_run_id)

    def list_records(
        self,
        project_id: str,
        service_id: str,
        **filters,
    ):
        return self.repository.list_records(project_id, service_id, **filters)

    def get_record(self, target_id: str):
        return self.repository.get_record(target_id)

    def create_manual_delivery(
        self,
        *,
        project_id: str,
        service_id: str,
        source_type: str,
        git_branch: str,
        commit_sha: str,
        commit_message: str,
        committed_at: str,
        github_metadata: dict,
        environment_name: str,
    ) -> DeliveryRun:
        if source_type not in {"branch", "commit"}:
            raise ValueError("unsupported Git source type")
        service = self.image_build_service.service_repository.get_service(service_id)
        if service is None or service.project_id != project_id:
            raise KeyError("service not found")
        environment = self.service_environment_repository.get_environment(
            service_id,
            environment_name,
        )
        if environment is None:
            raise ValueError("service environment does not exist")
        service_snapshot, environment_snapshots, captured_at = (
            self.capture_configuration(service, [environment])
        )
        run, _created = self.repository.create(
            project_id=project_id,
            service_id=service_id,
            trigger_id=f"manual:{uuid.uuid4()}",
            source=GitDeliverySource(
                reference_type=source_type,
                branch=git_branch if source_type == "branch" else None,
                commit_sha=commit_sha,
                message=commit_message,
                github_metadata=github_metadata,
            ),
            pushed_at=captured_at,
            trigger_payload={
                "manual": {
                    "source_type": source_type,
                    "committed_at": committed_at,
                }
            },
            environment_names=[environment_name],
            service_config_snapshot=service_snapshot,
            environment_snapshots=environment_snapshots,
        )
        return run

    def create_image_delivery(
        self,
        *,
        project_id: str,
        service_id: str,
        image_tag: str,
        environment_name: str,
    ) -> DeliveryRun:
        service = self.image_build_service.service_repository.get_service(service_id)
        if service is None or service.project_id != project_id:
            raise KeyError("service not found")
        environment = self.service_environment_repository.get_environment(
            service_id,
            environment_name,
        )
        if environment is None:
            raise ValueError("service environment does not exist")
        clean_tag = image_tag.strip()
        if not clean_tag or "/" in clean_tag or ":" in clean_tag:
            raise ValueError("image tag must not include a repository or ':'")
        registry = self.image_build_service.image_registry_service
        repository = registry.resolve_repository_full_name(service.image_repository_id)
        digest = registry.resolve_tag_digest(service.image_repository_id, clean_tag)
        if not digest.startswith("sha256:"):
            raise ValueError("image digest is required")
        service_snapshot, environment_snapshots, captured_at = (
            self.capture_configuration(service, [environment])
        )
        run, _created = self.repository.create(
            project_id=project_id,
            service_id=service_id,
            trigger_id=f"manual-image:{uuid.uuid4()}",
            source=ImageDeliverySource(
                repository_id=service.image_repository_id,
                repository=repository,
                tag=clean_tag,
                digest=digest,
            ),
            trigger_payload={"manual": {"source_type": "image"}},
            environment_names=[environment_name],
            pushed_at=captured_at,
            service_config_snapshot=service_snapshot,
            environment_snapshots=environment_snapshots,
        )
        return run

    def redeploy_record(
        self,
        target_id: str,
        *,
        image_strategy: str,
    ) -> DeliveryRun:
        record = self.repository.get_record(target_id)
        if record is None:
            raise KeyError("delivery record not found")
        if (
            record.public_status in {"Pending", "Running"}
            or record.run.status in {"Queued", "Running"}
        ):
            raise DeliveryRecordActive(
                "pending or running delivery records cannot be redeployed"
            )
        if image_strategy not in {"rebuild", "reuse_existing"}:
            raise ValueError("unsupported redeploy image strategy")
        is_image_source = isinstance(record.run.source, ImageDeliverySource)
        if is_image_source:
            image_strategy = "reuse_existing"

        service = self.image_build_service.service_repository.get_service(
            record.run.service_id
        )
        if service is None or service.project_id != record.run.project_id:
            raise KeyError("service not found")
        environment = self.service_environment_repository.get_environment(
            record.run.service_id,
            record.target.environment_name,
        )
        if environment is None:
            raise ValueError("service environment does not exist")

        existing_build = None
        if image_strategy == "reuse_existing" and not is_image_source:
            existing_build = (
                self.image_build_service.get_build(record.run.image_build_id)
                if record.run.image_build_id
                else None
            )
            if existing_build is None or existing_build.status != "Succeeded":
                raise ValueError(
                    "an existing successful image build is required for this redeploy"
                )

        service_snapshot, environment_snapshots, captured_at = (
            self.capture_configuration(service, [environment])
        )
        trigger_payload = dict(record.run.trigger_payload)
        trigger_payload["redeploy"] = {
            "source_delivery_target_id": record.target.id,
            "source_delivery_run_id": record.run.id,
            "image_strategy": image_strategy,
        }
        run, _created = self.repository.create(
            project_id=record.run.project_id,
            service_id=record.run.service_id,
            trigger_id=f"redeploy:{uuid.uuid4()}",
            source=record.run.source,
            trigger_payload=trigger_payload,
            environment_names=[record.target.environment_name],
            pushed_at=captured_at,
            service_config_snapshot=service_snapshot,
            environment_snapshots=environment_snapshots,
        )
        if existing_build is not None:
            run.image_build_id = existing_build.id
            self.repository.save(run)
        return run

    async def rollback_preview(self, target_id: str) -> dict:
        record = self.repository.get_record(target_id)
        if record is None:
            raise KeyError("delivery record not found")
        current = await self._snapshot_current_record(record)
        target_summary = self._rollback_summary(record)
        current_summary = self._rollback_summary(current) if current else None
        reason = self._rollback_request_disabled_reason(record)
        if not reason:
            try:
                self._rollback_image_source(record)
            except ValueError as exc:
                reason = str(exc) or "Rollback image validation failed"
        return {
            "allowed": not reason,
            "disabled_reason": reason,
            "validation_pending": True,
            "environment": record.target.environment_name,
            "current": current_summary,
            "target": target_summary,
        }

    async def rollback_record(
        self,
        target_id: str,
        *,
        config_strategy: str,
        request_id: str | None = None,
    ) -> DeliveryRun:
        if config_strategy not in {"latest", "target"}:
            raise ValueError("unsupported rollback configuration strategy")
        record = self.repository.get_record(target_id)
        if record is None:
            raise KeyError("delivery record not found")
        clean_request_id = str(request_id or "").strip()
        trigger_id = f"rollback:{clean_request_id or uuid.uuid4()}"
        existing = self.repository.find_by_trigger(
            trigger_id,
            record.run.service_id,
        )
        if existing is not None:
            rollback = existing.trigger_payload.get("rollback")
            if not isinstance(rollback, dict) or (
                str(rollback.get("source_delivery_target_id") or "") != target_id
                or str(rollback.get("config_strategy") or "") != config_strategy
            ):
                raise ValueError("rollback idempotency key was already used")
            return existing
        reason = self._rollback_request_disabled_reason(record)
        if reason:
            raise ValueError(reason)
        if self.repository.has_active_delivery(record.run.service_id):
            raise DeliveryRecordActive("another delivery is active for this service")
        image_source = self._rollback_image_source(record)

        service = self.image_build_service.service_repository.get_service(
            record.run.service_id
        )
        if service is None or service.project_id != record.run.project_id:
            raise KeyError("service not found")
        environment = self.service_environment_repository.get_environment(
            record.run.service_id,
            record.target.environment_name,
        )
        if environment is None:
            raise ValueError("service environment does not exist")

        now = utcnow()
        if config_strategy == "latest":
            service_snapshot, environment_snapshots, _captured_at = (
                self.capture_configuration(service, [environment])
            )
        else:
            if (
                not record.run.service_config_snapshot
                or not record.target.environment_config_snapshot
            ):
                raise ValueError("target deployment configuration is unavailable")
            service_snapshot = dict(record.run.service_config_snapshot)
            environment_snapshots = {
                record.target.environment_name: dict(
                    record.target.environment_config_snapshot
                )
            }

        trigger_payload = dict(record.run.trigger_payload)
        trigger_payload["rollback"] = {
            "source_delivery_target_id": record.target.id,
            "source_delivery_run_id": record.run.id,
            # The authoritative current release is resolved by the durable
            # rollback preflight after the HTTP request has returned.
            "current_delivery_target_id": "",
            "config_strategy": config_strategy,
            "image_digest": image_source.digest,
        }
        run, _created = self.repository.create(
            project_id=record.run.project_id,
            service_id=record.run.service_id,
            trigger_id=trigger_id,
            source=record.run.source,
            trigger_payload=trigger_payload,
            environment_names=[record.target.environment_name],
            pushed_at=now,
            service_config_snapshot=service_snapshot,
            environment_snapshots=environment_snapshots,
        )
        if isinstance(record.run.source, GitDeliverySource):
            run.image_build_id = record.run.image_build_id
        return self.repository.save(run)

    def delete_record(self, target_id: str) -> None:
        record = self.repository.get_record(target_id)
        if record is None:
            raise KeyError("delivery record not found")
        if (
            record.public_status in {"Pending", "Running"}
            or record.run.status in {"Queued", "Running"}
        ):
            raise DeliveryRecordActive(
                "pending or running delivery records cannot be deleted"
            )
        if not self.repository.delete_record(target_id):
            raise KeyError("delivery record not found")

    async def _snapshot_current_record(self, record):
        """Return a display-only current record without performing remote I/O."""

        runtime = self.container_runtime_service
        if runtime is None:
            return None
        environment = self.service_environment_repository.get_environment(
            record.run.service_id,
            record.target.environment_name,
        )
        if environment is None:
            return None
        status = await runtime.snapshot_store.get(
            environment.agent_id,
            environment.container_name,
        )
        return self._record_from_runtime_status(record, status)

    def _record_from_runtime_status(self, record, status):
        if status is None:
            return None
        if not status.exists or not status.running:
            return None
        commit_sha = status.image_build.commit_sha if status.image_build else ""
        return self.repository.find_current_record(
            record.run.project_id,
            record.run.service_id,
            record.target.environment_name,
            runtime_image=status.image,
            commit_sha=commit_sha,
        )

    @staticmethod
    def _rollback_request_disabled_reason(record) -> str:
        if record.public_status != "Ready":
            return "Only Ready deployments can be rolled back"
        return ""

    def _rollback_image_source(self, record) -> ImageDeliverySource:
        """Resolve the immutable image identity using persisted data only."""

        if isinstance(record.run.source, ImageDeliverySource):
            source = record.run.source
            if not source.repository_id or not source.repository or not source.tag:
                raise ValueError("Rollback image identity is incomplete")
            if not source.digest.startswith("sha256:"):
                raise ValueError("Rollback image digest is incomplete")
            return source
        build = (
            self.image_build_service.get_build(record.run.image_build_id)
            if record.run.image_build_id
            else None
        )
        if build is None or build.status != "Succeeded":
            raise ValueError("A successful image build is required for rollback")
        if (
            not build.image_repository_id
            or not build.image_tag
            or not build.image_digest.startswith("sha256:")
        ):
            raise ValueError("Rollback image identity is incomplete")
        suffix = f":{build.image_tag}"
        if not build.resolved_image.endswith(suffix):
            raise ValueError("Rollback image repository or tag no longer matches")
        repository = build.resolved_image[: -len(suffix)]
        if not repository:
            raise ValueError("Rollback image identity is incomplete")
        return ImageDeliverySource(
            repository_id=build.image_repository_id,
            repository=repository,
            tag=build.image_tag,
            digest=build.image_digest,
        )

    def _rollback_summary(self, record) -> dict:
        build = (
            self.image_build_service.get_build(record.run.image_build_id)
            if record.run.image_build_id
            else None
        )
        deployment = (
            self.deployment_service.get_deployment(record.target.deployment_id)
            if record.target.deployment_id
            else None
        )
        source = record.run.source
        repository = source.repository if isinstance(source, ImageDeliverySource) else ""
        image_tag = source.tag if isinstance(source, ImageDeliverySource) else ""
        image_digest = source.digest if isinstance(source, ImageDeliverySource) else ""
        if build is not None and not repository:
            suffix = f":{build.image_tag}"
            repository = (
                build.resolved_image[: -len(suffix)]
                if build.resolved_image.endswith(suffix)
                else build.resolved_image
            )
        return {
            "id": record.target.id,
            "environment": record.target.environment_name,
            "image_repository": repository,
            "image_tag": build.image_tag if build else image_tag,
            "image_digest": build.image_digest if build else image_digest,
            "source": self._source_summary(record.run.source),
            "deployed_at": (
                deployment.finished_at
                if deployment and deployment.finished_at
                else deployment.created_at
                if deployment
                else record.run.finished_at
            ),
        }

    def capture_configuration(self, service, environments) -> tuple[dict, dict[str, dict], datetime]:
        codec = self._snapshot_codec()
        captured_at = utcnow()
        image_repository = (
            self.image_build_service.image_registry_service.resolve_repository_full_name(
                service.image_repository_id
            )
        )
        service_snapshot = codec.service_snapshot(
            service,
            image_repository=image_repository,
            captured_at=captured_at,
        )
        environment_snapshots = {
            environment.environment_name: codec.environment_snapshot(
                environment,
                captured_at=captured_at,
            )
            for environment in environments
        }
        return service_snapshot, environment_snapshots, captured_at

    def enqueue_github_delivery(
        self,
        *,
        project_id: str,
        service_id: str,
        github_delivery_id: str,
        git_branch: str,
        commit_sha: str,
        trigger_payload: dict,
        environment_names: list[str],
        commit_message: str = "",
        github_metadata: dict | None = None,
        pushed_at: datetime | None = None,
        service_config_snapshot: dict | None = None,
        environment_snapshots: dict[str, dict] | None = None,
    ) -> DeliveryRun:
        existing = self.repository.find_by_trigger(github_delivery_id, service_id)
        if existing is not None:
            return existing
        run, _created = self.repository.create(
            project_id=project_id,
            service_id=service_id,
            trigger_id=github_delivery_id,
            source=GitDeliverySource(
                reference_type="branch",
                branch=git_branch,
                commit_sha=commit_sha,
                message=commit_message,
                github_metadata=github_metadata or {},
            ),
            trigger_payload=trigger_payload,
            environment_names=environment_names,
            pushed_at=pushed_at,
            service_config_snapshot=service_config_snapshot,
            environment_snapshots=environment_snapshots,
        )
        return run

    @staticmethod
    def _snapshot_codec() -> DeploymentSnapshotCodec:
        return DeploymentSnapshotCodec(settings.DEPLOYMENT_SNAPSHOT_ENCRYPTION_KEY)

    @staticmethod
    def _source_summary(source) -> dict:
        if isinstance(source, GitDeliverySource):
            return {
                "type": "git",
                "reference_type": source.reference_type,
                "branch": source.branch,
                "commit_sha": source.commit_sha,
                "message": source.message,
                "github_metadata": source.github_metadata,
            }
        return {
            "type": "image",
            "repository_id": source.repository_id,
            "repository": source.repository,
            "short_repository": source.short_repository,
            "tag": source.tag,
            "digest": source.digest,
        }

    @staticmethod
    def _error_summary(targets: list[DeliveryTarget]) -> str:
        failures = [
            f"{target.environment_name}: {target.error_message or target.status}"
            for target in targets
            if target.status != "Succeeded"
        ]
        return "; ".join(failures)
