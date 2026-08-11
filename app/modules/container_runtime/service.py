from __future__ import annotations

import asyncio
import shlex
from datetime import datetime, timedelta, timezone
from typing import Callable

from ...infrastructure.agent_execution import CommandExecutor
from ..projects.repository import ProjectRepository
from ..services.repository import ServiceEnvironmentRepository, ServiceRepository
from ..services.service import slugify_name
from .collector import ContainerStatusCollector
from .domain import (
    ContainerActionResult,
    ContainerResourceHistory,
    ContainerResourceHistorySample,
    ContainerRuntimeLogs,
    ContainerRuntimeStatus,
    ContainerStatusCollectionError,
)
from .history import (
    ContainerResourceHistoryStore,
    InMemoryContainerResourceHistoryStore,
)
from .snapshots import (
    ContainerRuntimeSnapshotStore,
    InMemoryContainerRuntimeSnapshotStore,
)


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def ensure_aware_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


class ContainerRuntimeService:
    def __init__(
        self,
        service_repository: ServiceRepository,
        project_repository: ProjectRepository,
        service_environment_repository: ServiceEnvironmentRepository,
        executor: CommandExecutor,
        agent_online: Callable[[str], bool],
        history_store: ContainerResourceHistoryStore | None = None,
        snapshot_store: ContainerRuntimeSnapshotStore | None = None,
        collector: ContainerStatusCollector | None = None,
        now: Callable[[], datetime] = utcnow,
        snapshot_freshness: timedelta = timedelta(seconds=90),
    ) -> None:
        self.service_repository = service_repository
        self.project_repository = project_repository
        self.service_environment_repository = service_environment_repository
        self.executor = executor
        self.agent_online = agent_online
        self.history_store = history_store or InMemoryContainerResourceHistoryStore()
        self.snapshot_store = snapshot_store or InMemoryContainerRuntimeSnapshotStore()
        self.now = now
        self.collector = collector or ContainerStatusCollector(executor, now)
        self.snapshot_freshness = snapshot_freshness
        self._refresh_locks: dict[tuple[str, str], asyncio.Lock] = {}

    async def get_status(
        self,
        project_id: str,
        service_id: str,
        environment_name: str | None = None,
    ) -> ContainerRuntimeStatus:
        environment = self._require_service_environment(project_id, service_id, environment_name)
        snapshot = await self.snapshot_store.get(environment.id)
        if snapshot is not None and self._snapshot_is_fresh(snapshot):
            snapshot.data_source = "snapshot"
            snapshot.is_stale = False
            return snapshot
        async with self._refresh_lock(environment.agent_id, environment.container_name):
            latest = await self.snapshot_store.get(environment.id)
            if latest is not None and self._snapshot_is_fresh(latest):
                latest.data_source = "snapshot"
                latest.is_stale = False
                return latest
            try:
                return await self._refresh_environment_status(environment)
            except ContainerStatusCollectionError:
                fallback = latest or snapshot
                if fallback is None:
                    raise
                fallback.data_source = "snapshot"
                fallback.is_stale = True
                return fallback

    async def refresh_status(
        self,
        project_id: str,
        service_id: str,
        environment_name: str | None = None,
    ) -> ContainerRuntimeStatus:
        environment = self._require_service_environment(project_id, service_id, environment_name)
        async with self._refresh_lock(environment.agent_id, environment.container_name):
            return await self._refresh_environment_status(environment)

    async def _refresh_environment_status(self, environment) -> ContainerRuntimeStatus:
        self._require_agent_online(environment.agent_id)
        status = await self.collector.collect(
            environment.agent_id,
            environment.container_name,
            float(environment.cpu_limit),
        )
        if status.running and status.resources is None:
            raise ContainerStatusCollectionError(
                "container resource usage collection failed"
            )
        status.data_source = "live"
        status.is_stale = False
        await self.snapshot_store.save(environment.id, status)
        return status

    def _snapshot_is_fresh(self, snapshot: ContainerRuntimeStatus) -> bool:
        if snapshot.sampled_at is None:
            return False
        age = ensure_aware_utc(self.now()) - ensure_aware_utc(snapshot.sampled_at)
        return timedelta(0) <= age <= self.snapshot_freshness

    def _refresh_lock(self, agent_id: str, container_name: str) -> asyncio.Lock:
        key = (agent_id, container_name)
        lock = self._refresh_locks.get(key)
        if lock is None:
            lock = asyncio.Lock()
            self._refresh_locks[key] = lock
        return lock

    async def get_logs(
        self,
        project_id: str,
        service_id: str,
        environment_name: str | None = None,
    ) -> ContainerRuntimeLogs:
        environment = self._require_service_environment(project_id, service_id, environment_name)
        self._require_agent_online(environment.agent_id)
        return ContainerRuntimeLogs(
            agent_id=environment.agent_id,
            container_name=environment.container_name,
            logs=await self._read_logs(environment.agent_id, environment.container_name),
        )

    async def get_resource_history(
        self,
        project_id: str,
        service_id: str,
        environment_name: str | None = None,
    ) -> ContainerResourceHistory:
        environment = self._require_service_environment(project_id, service_id, environment_name)
        return await self.history_store.list(
            environment.id,
            environment.agent_id,
            environment.container_name,
            now=self.now(),
        )

    async def sample_all_containers(self) -> None:
        containers_by_agent: dict[str, dict[str, float]] = {}
        environment_by_target = {}
        configured_environment_ids: set[str] = set()
        for environment in self.service_environment_repository.list_all():
            if not environment.agent_id or not environment.container_name:
                continue
            configured_environment_ids.add(environment.id)
            environment_by_target[(environment.agent_id, environment.container_name)] = environment
            containers_by_agent.setdefault(environment.agent_id, {})[
                environment.container_name
            ] = float(environment.cpu_limit)

        agent_ids = [
            agent_id
            for agent_id in containers_by_agent
            if self.agent_online(agent_id)
        ]
        results = await asyncio.gather(
            *(
                self.collector.collect_many(
                    agent_id,
                    containers_by_agent[agent_id],
                )
                for agent_id in agent_ids
            ),
            return_exceptions=True,
        )
        for agent_id, result in zip(agent_ids, results):
            if isinstance(result, BaseException):
                if not isinstance(result, Exception):
                    raise result
                continue
            for container_name, status in result.items():
                environment = environment_by_target[(agent_id, container_name)]
                if status.running and status.resources is None:
                    continue
                await self.snapshot_store.save(environment.id, status)
                resources = status.resources
                if resources is None:
                    continue
                sample = ContainerResourceHistorySample(
                    sampled_at=status.sampled_at or self.now(),
                    cpu_percent=resources.cpu_percent,
                    memory_usage=resources.memory_usage,
                    memory_limit=resources.memory_limit,
                    memory_percent=resources.memory_percent,
                    disk_read_bytes=resources.disk_read_bytes,
                    disk_write_bytes=resources.disk_write_bytes,
                    network_rx_bytes=resources.network_rx_bytes,
                    network_tx_bytes=resources.network_tx_bytes,
                )
                await self.history_store.append(
                    environment.id,
                    sample,
                    now=self.now(),
                )
        await self.history_store.prune(now=self.now())
        await self.snapshot_store.delete_except(configured_environment_ids)

    async def start(
        self,
        project_id: str,
        service_id: str,
        environment_name: str | None = None,
    ) -> ContainerActionResult:
        return await self._run_action(project_id, service_id, "start", timeout_seconds=30, environment_name=environment_name)

    async def stop(
        self,
        project_id: str,
        service_id: str,
        environment_name: str | None = None,
    ) -> ContainerActionResult:
        return await self._run_action(project_id, service_id, "stop", timeout_seconds=30, environment_name=environment_name)

    async def restart(
        self,
        project_id: str,
        service_id: str,
        environment_name: str | None = None,
    ) -> ContainerActionResult:
        return await self._run_action(project_id, service_id, "restart", timeout_seconds=45, environment_name=environment_name)

    async def delete(
        self,
        project_id: str,
        service_id: str,
        environment_name: str | None = None,
    ) -> ContainerActionResult:
        return await self._run_action(
            project_id,
            service_id,
            "delete",
            timeout_seconds=30,
            environment_name=environment_name,
            command_action="rm -f",
        )

    async def _run_action(
        self,
        project_id: str,
        service_id: str,
        action: str,
        timeout_seconds: int,
        environment_name: str | None = None,
        command_action: str | None = None,
    ) -> ContainerActionResult:
        environment = self._require_service_environment(project_id, service_id, environment_name)
        self._require_agent_online(environment.agent_id)
        docker_action = command_action or action
        result = await self.executor.execute(
            environment.agent_id,
            f"docker {docker_action} {shlex.quote(environment.container_name)}",
            timeout_seconds=timeout_seconds,
        )
        message = (result.stdout or result.stderr or "").strip()
        if result.exit_code != 0:
            raise ValueError(message or f"docker {docker_action} failed")
        if action == "delete":
            await self.snapshot_store.save(
                environment.id,
                ContainerRuntimeStatus(
                    agent_id=environment.agent_id,
                    container_name=environment.container_name,
                    exists=False,
                    running=False,
                    status="NotFound",
                    sampled_at=self.now(),
                    data_source="live",
                )
            )
        else:
            await self.snapshot_store.invalidate(environment.id)
        return ContainerActionResult(
            action=action,
            agent_id=environment.agent_id,
            container_name=environment.container_name,
            ok=True,
            message=message,
        )

    async def _read_logs(self, agent_id: str, container_name: str) -> str:
        result = await self.executor.execute(
            agent_id,
            f"docker logs --tail 200 --timestamps {shlex.quote(container_name)}",
            timeout_seconds=10,
        )
        if result.exit_code != 0:
            return result.stderr or result.stdout or ""
        return (result.stdout or "") + (result.stderr or "")

    def _require_service(self, project_id: str, service_id: str):
        if self.project_repository.get_project(project_id) is None:
            raise KeyError("project not found")
        service = self.service_repository.get_service(service_id)
        if service is None or service.project_id != project_id:
            raise KeyError("service not found")
        return service

    def _require_service_environment(
        self,
        project_id: str,
        service_id: str,
        environment_name: str | None,
    ):
        service = self._require_service(project_id, service_id)
        if environment_name:
            clean_environment_name = slugify_name(environment_name)
        else:
            clean_environment_name = "production"
        environment = self.service_environment_repository.get_environment(
            service.id,
            clean_environment_name,
        )
        if environment is None:
            raise ValueError("service environment does not exist")
        return environment

    def _require_agent_online(self, agent_id: str) -> None:
        if not self.agent_online(agent_id):
            raise ContainerStatusCollectionError("agent is offline")
