from __future__ import annotations

import asyncio
from dataclasses import asdict
from celery import current_app
from celery.signals import worker_process_init, worker_process_shutdown
from dishka import Container
from dishka.integrations.celery import FromDishka, inject, setup_dishka

from .celery_app import celery_app
from .db import init_database
from .db.session import SessionLocal
from .runtime.services import ContainerRuntimeService
from .deployments.prechecks import BuildPrecheckInput, BuildPrecheckService
from .deployments.wiring import create_application_container
from .deployment_jobs.services import DeploymentService
from .image_builds.services import ImageBuildService
from .image_registries import ImageRegistryService
from .tasks.context import current_task_id
from .tasks.domain import TaskStatus
from .tasks.repository import PostgresTaskRepository, TaskConflictError


task_repository = PostgresTaskRepository(SessionLocal)


@worker_process_init.connect
def initialize_worker_process(**_kwargs) -> None:
    init_database()
    existing_container = current_app.conf.get("dishka_container")
    if existing_container is not None:
        existing_container.close()
    container = create_application_container()
    setup_dishka(container=container, app=current_app)


@worker_process_shutdown.connect
def close_worker_container(**_kwargs) -> None:
    dishka_container: Container | None = current_app.conf.get("dishka_container")
    if dishka_container is not None:
        dishka_container.close()


def _start_task(task_id: str):
    task = task_repository.get(task_id)
    if task is None:
        raise ValueError("task not found")
    try:
        return task_repository.transition(
            task_id,
            {TaskStatus.PENDING, TaskStatus.RUNNING},
            TaskStatus.RUNNING,
        )
    except TaskConflictError:
        current = task_repository.get(task_id)
        if current is None or current.status in {
            TaskStatus.CANCELLED,
            TaskStatus.SUCCEEDED,
        }:
            return current
        raise


def _finish(task_id: str, status: str, result: dict) -> None:
    task_repository.transition(
        task_id,
        {TaskStatus.RUNNING},
        TaskStatus.SUCCEEDED if status == "Succeeded" else TaskStatus.FAILED,
        result=result,
        error_code=None if status == "Succeeded" else "TASK_FAILED",
        error_message=None if status == "Succeeded" else str(result.get("error_message") or "task failed"),
    )


def _fail(task_id: str, exc: Exception) -> None:
    task = task_repository.get(task_id)
    if task is None or task.status != TaskStatus.RUNNING:
        return
    task_repository.transition(
        task_id,
        {TaskStatus.RUNNING},
        TaskStatus.FAILED,
        error_code="TASK_EXCEPTION",
        error_message=str(exc),
    )


@celery_app.task(bind=True, name="devops.run_image_build", max_retries=2)
@inject
def run_image_build(
    self,
    task_id: str,
    image_build_service: FromDishka[ImageBuildService],
) -> dict:
    task = _start_task(task_id)
    if task is None or task.status in {TaskStatus.CANCELLED, TaskStatus.SUCCEEDED}:
        return {}
    build = image_build_service.get_build(task.resource_id)
    if build is None:
        raise ValueError("image build not found")
    if build.status in {"Pending", "Failed", "Cancelled"}:
        build.status = "Running"
        image_build_service.repository.save_build(build)
    token = current_task_id.set(task_id)
    try:
        build = asyncio.run(image_build_service.run_build_job(build.id))
        result = {"build_id": build.id, "status": build.status}
        _finish(task_id, build.status, result)
        return result
    except (ConnectionError, TimeoutError) as exc:
        raise self.retry(exc=exc, countdown=min(120, 2 ** self.request.retries))
    except Exception as exc:
        _fail(task_id, exc)
        raise
    finally:
        current_task_id.reset(token)


@celery_app.task(bind=True, name="devops.run_deployment", max_retries=2)
@inject
def run_deployment(
    self,
    task_id: str,
    deployment_service: FromDishka[DeploymentService],
) -> dict:
    task = _start_task(task_id)
    if task is None or task.status in {TaskStatus.CANCELLED, TaskStatus.SUCCEEDED}:
        return {}
    deployment = deployment_service.get_deployment(task.resource_id)
    if deployment is None:
        raise ValueError("deployment not found")
    if deployment.status in {"Pending", "Failed", "Cancelled"}:
        deployment.status = "Running"
        deployment_service.repository.save_deployment(deployment)
    token = current_task_id.set(task_id)
    try:
        deployment = asyncio.run(deployment_service.run_deployment_job(deployment.id))
        result = {"deployment_id": deployment.id, "status": deployment.status}
        _finish(task_id, deployment.status, result)
        return result
    except (ConnectionError, TimeoutError) as exc:
        raise self.retry(exc=exc, countdown=min(120, 2 ** self.request.retries))
    except Exception as exc:
        _fail(task_id, exc)
        raise
    finally:
        current_task_id.reset(token)


@celery_app.task(bind=True, name="devops.run_build_precheck", max_retries=1)
@inject
def run_build_precheck(
    self,
    task_id: str,
    build_precheck_service: FromDishka[BuildPrecheckService],
) -> dict:
    task = _start_task(task_id)
    if task is None or task.status in {TaskStatus.CANCELLED, TaskStatus.SUCCEEDED}:
        return {}
    token = current_task_id.set(task_id)
    try:
        precheck = build_precheck_service.start(BuildPrecheckInput(**task.input))
        def persist_progress(current) -> None:
            task_repository.update_result(
                task_id,
                {
                    "precheck_id": current.id,
                    "status": current.status,
                    "groups": [asdict(group) for group in current.groups],
                },
                expected={TaskStatus.RUNNING},
            )

        precheck = asyncio.run(
            build_precheck_service.run(precheck.id, persist_progress)
        )
        result = {
            "precheck_id": precheck.id,
            "status": precheck.status,
            "groups": [asdict(group) for group in precheck.groups],
        }
        _finish(task_id, precheck.status, result)
        return result
    except Exception as exc:
        _fail(task_id, exc)
        raise
    finally:
        current_task_id.reset(token)


@celery_app.task(name="devops.sync_image_registries")
@inject
def sync_image_registries(
    image_registry_service: FromDishka[ImageRegistryService],
) -> dict:
    synced = 0
    failed = 0
    for repository in image_registry_service.list_repositories():
        try:
            image_registry_service.sync_tags(repository.id)
            synced += 1
        except Exception:
            failed += 1
    return {"synced": synced, "failed": failed}


@celery_app.task(name="devops.sample_container_resources")
@inject
def sample_container_resources(
    container_runtime_service: FromDishka[ContainerRuntimeService],
) -> None:
    asyncio.run(container_runtime_service.sample_all_running_containers())
