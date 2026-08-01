from __future__ import annotations

import asyncio
import uuid
from datetime import datetime
from typing import Optional

from ...core.config import settings
from ...infrastructure.registry import RegistryClientError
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
        current = await self._current_record(record)
        target_summary = self._rollback_summary(record)
        current_summary = self._rollback_summary(current) if current else None
        reason = self._rollback_disabled_reason(record, current)
        if not reason:
            try:
                await self._validate_rollback_image(record)
            except (ValueError, RegistryClientError) as exc:
                reason = str(exc) or "Rollback image validation failed"
        return {
            "allowed": not reason,
            "disabled_reason": reason,
            "environment": record.target.environment_name,
            "current": current_summary,
            "target": target_summary,
        }

    async def rollback_record(
        self,
        target_id: str,
        *,
        config_strategy: str,
    ) -> DeliveryRun:
        if config_strategy not in {"latest", "target"}:
            raise ValueError("unsupported rollback configuration strategy")
        record = self.repository.get_record(target_id)
        if record is None:
            raise KeyError("delivery record not found")
        current = await self._current_record(record)
        reason = self._rollback_disabled_reason(record, current)
        if reason:
            if current is not None and current.target.id == record.target.id:
                raise DeliveryRecordActive(reason)
            raise ValueError(reason)
        if self.repository.has_active_delivery(record.run.service_id):
            raise DeliveryRecordActive("another delivery is active for this service")
        image_source = await self._validate_rollback_image(record)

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
            "current_delivery_target_id": current.target.id if current else "",
            "config_strategy": config_strategy,
            "image_digest": image_source.digest,
        }
        run, _created = self.repository.create(
            project_id=record.run.project_id,
            service_id=record.run.service_id,
            trigger_id=f"rollback:{uuid.uuid4()}",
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

    async def _current_record(self, record):
        if self.container_runtime_service is None:
            raise ValueError("container runtime service is not configured")
        status = await self.container_runtime_service.refresh_status(
            record.run.project_id,
            record.run.service_id,
            record.target.environment_name,
        )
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

    def _rollback_disabled_reason(self, record, current) -> str:
        if record.public_status != "Ready":
            return "Only Ready deployments can be rolled back"
        if current is None:
            return "The current running deployment could not be identified"
        if current.target.environment_name != record.target.environment_name:
            return "Rollback is only allowed within the same environment"
        if current.target.id == record.target.id:
            return (
                "This Deployment Is Already In "
                f"{record.target.environment_name}"
            )
        return ""

    async def _validate_rollback_image(self, record):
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
        if not build.image_repository_id or not build.image_digest:
            raise ValueError("Rollback image identity is incomplete")
        repository = (
            self.image_build_service.image_registry_service.resolve_repository_full_name(
                build.image_repository_id
            )
        )
        if build.resolved_image != f"{repository}:{build.image_tag}":
            raise ValueError("Rollback image repository or tag no longer matches")
        remote_digest = await asyncio.to_thread(
            self.image_build_service.image_registry_service.resolve_tag_digest,
            build.image_repository_id,
            build.image_tag,
        )
        if remote_digest != build.image_digest:
            raise ValueError("Rollback image digest no longer matches")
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
        run, created = self.repository.create(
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
        if created:
            self.repository.supersede_queued(
                service_id,
                git_branch,
                exclude_id=run.id,
            )
        return run

    async def run(self, delivery_run_id: str) -> DeliveryRun:
        run = self.repository.get(delivery_run_id)
        if run is None:
            raise KeyError("delivery run not found")
        if run.status in {"Succeeded", "PartiallyFailed", "Failed", "Superseded"}:
            return run
        service = (
            self._snapshot_codec().restore_service(run.service_config_snapshot)
            if run.service_config_snapshot
            else self.image_build_service.service_repository.get_service(run.service_id)
        )
        if service is None:
            raise KeyError("service not found")
        if run.status == "Queued":
            redeploy_metadata = run.trigger_payload.get("redeploy")
            build_reused = (
                isinstance(run.source, ImageDeliverySource)
                or (
                    isinstance(redeploy_metadata, dict)
                    and redeploy_metadata.get("image_strategy") == "reuse_existing"
                )
            )
            if (
                not build_reused
                and self.image_build_service.repository.find_active(
                    service.build_agent_id,
                    service.id,
                )
            ):
                raise DeliveryBusy("another image build is active")
            if not self.repository.try_start(run.id, run.service_id):
                current = self.repository.get(run.id)
                if current is not None and current.status == "Superseded":
                    return current
                raise DeliveryBusy("another delivery is active")
            run = self.repository.get(run.id)
            assert run is not None

        build = None
        try:
            if isinstance(run.source, GitDeliverySource):
                if run.image_build_id:
                    build = self.image_build_service.get_build(run.image_build_id)
                    if build is None:
                        raise ValueError("delivery image build not found")
                else:
                    build_options = (
                        {"service_override": service}
                        if run.service_config_snapshot
                        else {}
                    )
                    if isinstance(run.trigger_payload.get("manual"), dict):
                        build_options["trigger_type"] = "ManualDelivery"
                    build = self.image_build_service.start_auto_build_from_commit(
                        run.project_id,
                        run.service_id,
                        f"refs/heads/{run.git_branch}",
                        run.commit_sha,
                        run.trigger_payload,
                        delivery_run_id=run.id,
                        **build_options,
                    )
                    run.image_build_id = build.id
                    self.repository.save(run)

                if build.status in {"Pending", "Failed", "Cancelled"}:
                    build.status = "Running"
                    self.image_build_service.repository.save_build(build)
                if build.status == "Running":
                    build = await self.image_build_service.run_build_job(build.id)
                if build.status != "Succeeded":
                    run.status = "Failed"
                    run.error_message = "image build failed"
                    run.finished_at = utcnow()
                    return self.repository.save(run)
        except (ConnectionError, TimeoutError):
            self.repository.save(run)
            raise
        except ValueError as exc:
            if "image build already running" in str(exc):
                self.repository.save(run)
                raise DeliveryBusy(str(exc)) from exc
            run.status = "Failed"
            run.error_message = str(exc)
            run.finished_at = utcnow()
            self.repository.save(run)
            raise
        except Exception as exc:
            run.status = "Failed"
            run.error_message = str(exc)
            run.finished_at = utcnow()
            self.repository.save(run)
            raise

        prepared: list[tuple[DeliveryTarget, object]] = []
        for target in run.targets:
            if target.status in {"Succeeded", "Failed", "Skipped"}:
                continue
            if target.environment_config_snapshot:
                environment = self._snapshot_codec().restore_environment(
                    target.environment_config_snapshot
                )
            else:
                environment = self.service_environment_repository.get_environment(
                    run.service_id, target.environment_name
                )
                if isinstance(run.source, GitDeliverySource) and (
                    environment is None
                    or not environment.branch_tracking.matches(run.git_branch)
                ):
                    target.status = "Skipped"
                    target.error_message = "branch tracking no longer matches"
                    continue
            try:
                deployment = (
                    self.deployment_service.get_deployment(target.deployment_id)
                    if target.deployment_id
                    else None
                )
                if deployment is None:
                    deployment_options = (
                        {
                            "service_config_snapshot": run.service_config_snapshot,
                            "environment_config_snapshot": (
                                target.environment_config_snapshot
                            ),
                        }
                        if run.service_config_snapshot
                        and target.environment_config_snapshot
                        else {}
                    )
                    if isinstance(run.source, ImageDeliverySource):
                        image_tag = run.source.tag
                        image_digest = run.source.digest
                        image_repository_id = run.source.repository_id
                        resolved_image = f"{run.source.repository}:{run.source.tag}"
                    else:
                        assert build is not None
                        image_tag = build.image_tag
                        image_digest = build.image_digest
                        image_repository_id = build.image_repository_id
                        resolved_image = build.resolved_image
                    deployment = self.deployment_service.start_deployment(
                        run.project_id,
                        run.service_id,
                        target.environment_name,
                        image_tag,
                        delivery_run_id=run.id,
                        image_digest=image_digest,
                        image_repository_id=image_repository_id,
                        resolved_image=resolved_image,
                        **deployment_options,
                    )
                    target.deployment_id = deployment.id
                    self.repository.save(run)
                prepared.append((target, deployment))
            except Exception as exc:
                target.status = "Failed"
                target.error_message = str(exc)
        self.repository.save(run)

        async def deploy(item: tuple[DeliveryTarget, object]):
            target, deployment = item
            try:
                if deployment.status in {"Pending", "Failed", "Cancelled"}:
                    deployment.status = "Running"
                    self.deployment_service.repository.save_deployment(deployment)
                if deployment.status == "Running":
                    deployment = await self.deployment_service.run_deployment_job(deployment.id)
                return target, deployment.status, ""
            except (ConnectionError, TimeoutError) as exc:
                return target, "Retry", str(exc)
            except Exception as exc:
                return target, "Failed", str(exc)

        if prepared:
            results = await asyncio.gather(*(deploy(item) for item in prepared))
            retry_error = ""
            for target, status, error in results:
                if status == "Retry":
                    target.status = "Pending"
                    target.error_message = error
                    retry_error = error
                    continue
                target.status = "Succeeded" if status == "Succeeded" else "Failed"
                target.error_message = error or ("" if status == "Succeeded" else "deployment failed")
            if retry_error:
                self.repository.save(run)
                raise ConnectionError(retry_error)

        statuses = [target.status for target in run.targets]
        succeeded = statuses.count("Succeeded")
        if statuses and all(status == "Succeeded" for status in statuses):
            run.status = "Succeeded"
        elif statuses and all(status == "Skipped" for status in statuses):
            run.status = "Superseded"
        elif succeeded:
            run.status = "PartiallyFailed"
        else:
            run.status = "Failed"
        run.error_message = "" if run.status == "Succeeded" else self._error_summary(run.targets)
        run.finished_at = utcnow()
        return self.repository.save(run)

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
