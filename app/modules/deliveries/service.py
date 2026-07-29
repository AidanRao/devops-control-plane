from __future__ import annotations

import asyncio
import uuid
from datetime import datetime
from typing import Optional

from ...core.config import settings
from ...shared.utils import utcnow
from ..deployments.service import DeploymentService
from ..image_builds.service import ImageBuildService
from ..services.repository import ServiceEnvironmentRepository
from .domain import DeliveryRun, DeliveryTarget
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
    ) -> None:
        self.repository = repository
        self.image_build_service = image_build_service
        self.deployment_service = deployment_service
        self.service_environment_repository = service_environment_repository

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
        if image_strategy == "reuse_existing":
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
            github_delivery_id=f"redeploy:{uuid.uuid4()}",
            git_branch=record.run.git_branch,
            commit_sha=record.run.commit_sha,
            trigger_payload=trigger_payload,
            environment_names=[record.target.environment_name],
            commit_message=record.run.commit_message,
            github_username=record.run.github_username,
            github_avatar_url=record.run.github_avatar_url,
            github_profile_url=record.run.github_profile_url,
            pushed_at=captured_at,
            service_config_snapshot=service_snapshot,
            environment_snapshots=environment_snapshots,
        )
        if existing_build is not None:
            run.image_build_id = existing_build.id
            self.repository.save(run)
        return run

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
        github_username: str = "",
        github_avatar_url: str = "",
        github_profile_url: str = "",
        pushed_at: datetime | None = None,
        service_config_snapshot: dict | None = None,
        environment_snapshots: dict[str, dict] | None = None,
    ) -> DeliveryRun:
        existing = self.repository.find_by_github_delivery(github_delivery_id, service_id)
        if existing is not None:
            return existing
        run, created = self.repository.create(
            project_id=project_id,
            service_id=service_id,
            github_delivery_id=github_delivery_id,
            git_branch=git_branch,
            commit_sha=commit_sha,
            trigger_payload=trigger_payload,
            environment_names=environment_names,
            commit_message=commit_message,
            github_username=github_username,
            github_avatar_url=github_avatar_url,
            github_profile_url=github_profile_url,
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
                isinstance(redeploy_metadata, dict)
                and redeploy_metadata.get("image_strategy") == "reuse_existing"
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
                if (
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
                    deployment = self.deployment_service.start_deployment(
                        run.project_id,
                        run.service_id,
                        target.environment_name,
                        build.image_tag,
                        delivery_run_id=run.id,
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
    def _error_summary(targets: list[DeliveryTarget]) -> str:
        failures = [
            f"{target.environment_name}: {target.error_message or target.status}"
            for target in targets
            if target.status != "Succeeded"
        ]
        return "; ".join(failures)
