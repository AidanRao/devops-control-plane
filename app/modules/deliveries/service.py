from __future__ import annotations

import asyncio
from typing import Optional

from ...shared.utils import utcnow
from ..deployments.service import DeploymentService
from ..image_builds.service import ImageBuildService
from ..services.repository import ServiceEnvironmentRepository
from .domain import DeliveryRun, DeliveryTarget
from .repository import DeliveryRepository


class DeliveryBusy(RuntimeError):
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
        if run.status == "Queued":
            service = self.image_build_service.service_repository.get_service(run.service_id)
            if service is None:
                raise KeyError("service not found")
            if self.image_build_service.repository.find_active(service.build_agent_id, service.id):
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
                build = self.image_build_service.start_auto_build_from_commit(
                    run.project_id,
                    run.service_id,
                    f"refs/heads/{run.git_branch}",
                    run.commit_sha,
                    run.trigger_payload,
                    delivery_run_id=run.id,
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
                    deployment = self.deployment_service.start_deployment(
                        run.project_id,
                        run.service_id,
                        target.environment_name,
                        build.image_tag,
                        delivery_run_id=run.id,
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
    def _error_summary(targets: list[DeliveryTarget]) -> str:
        failures = [
            f"{target.environment_name}: {target.error_message or target.status}"
            for target in targets
            if target.status != "Succeeded"
        ]
        return "; ".join(failures)
