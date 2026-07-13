from __future__ import annotations

import asyncio
import json
import shlex
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Callable, Dict, List, Optional
from sqlalchemy import delete, select
from .models import container_resource_samples

from ..projects.repository import ProjectEnvironmentRepository, ProjectRepository
from ..services.repository import ServiceEnvironmentRepository, ServiceRepository
from ...infrastructure.agent_execution import CommandExecutor
from ..services.service import slugify_name


@dataclass
class ContainerPortMapping:
    private_port: str
    type: str
    public_address: str = ""
    public_port: str = ""


@dataclass
class ContainerResourceUsage:
    cpu_percent: Optional[float] = None
    cpu_limit: Optional[float] = None
    memory_usage: str = ""
    memory_limit: str = ""
    memory_percent: Optional[float] = None
    disk_read_bytes: Optional[int] = None
    disk_write_bytes: Optional[int] = None
    network_rx_bytes: Optional[int] = None
    network_tx_bytes: Optional[int] = None


@dataclass
class ContainerImageBuildMetadata:
    git_branch: str = ""
    commit_sha: str = ""
    commit_info: str = ""


@dataclass(frozen=True)
class ContainerResourceHistorySample:
    sampled_at: datetime
    cpu_percent: Optional[float] = None
    memory_usage: str = ""
    memory_limit: str = ""
    memory_percent: Optional[float] = None
    disk_read_bytes: Optional[int] = None
    disk_write_bytes: Optional[int] = None
    network_rx_bytes: Optional[int] = None
    network_tx_bytes: Optional[int] = None


@dataclass(frozen=True)
class ContainerResourceHistory:
    agent_id: str
    container_name: str
    items: List[ContainerResourceHistorySample] = field(default_factory=list)


@dataclass
class ContainerRuntimeStatus:
    agent_id: str
    container_name: str
    exists: bool
    running: bool
    status: str
    image: str = ""
    command: str = ""
    started_at: str = ""
    finished_at: str = ""
    restart_count: int = 0
    env: Dict[str, str] = field(default_factory=dict)
    ports: List[ContainerPortMapping] = field(default_factory=list)
    resources: Optional[ContainerResourceUsage] = None
    image_build: Optional[ContainerImageBuildMetadata] = None


@dataclass
class ContainerRuntimeLogs:
    agent_id: str
    container_name: str
    logs: str = ""


@dataclass
class ContainerActionResult:
    action: str
    agent_id: str
    container_name: str
    ok: bool
    message: str = ""


class InMemoryContainerResourceHistoryStore:
    def __init__(self, retention: timedelta = timedelta(hours=6)) -> None:
        self.retention = retention
        self._samples: dict[tuple[str, str], List[ContainerResourceHistorySample]] = {}
        self._lock = asyncio.Lock()

    async def append(
        self,
        agent_id: str,
        container_name: str,
        sample: ContainerResourceHistorySample,
        now: Optional[datetime] = None,
    ) -> None:
        cutoff_now = now or utcnow()
        key = (agent_id, container_name)
        async with self._lock:
            items = self._samples.setdefault(key, [])
            items.append(sample)
            self._samples[key] = self._compact(items, cutoff_now)

    async def list(
        self,
        agent_id: str,
        container_name: str,
        now: Optional[datetime] = None,
    ) -> ContainerResourceHistory:
        cutoff_now = now or utcnow()
        key = (agent_id, container_name)
        async with self._lock:
            items = self._compact(list(self._samples.get(key, [])), cutoff_now)
            self._samples[key] = items
            return ContainerResourceHistory(
                agent_id=agent_id,
                container_name=container_name,
                items=list(items),
            )

    def _compact(
        self,
        items: List[ContainerResourceHistorySample],
        now: datetime,
    ) -> List[ContainerResourceHistorySample]:
        cutoff_now = ensure_aware_utc(now)
        cutoff = cutoff_now - self.retention
        buckets: dict[tuple[str, int], ContainerResourceHistorySample] = {}
        for item in items:
            sampled_at = ensure_aware_utc(item.sampled_at)
            if sampled_at < cutoff or sampled_at > cutoff_now:
                continue
            age = cutoff_now - sampled_at
            bucket_seconds = self._bucket_seconds(age)
            bucket_index = int(age.total_seconds()) // bucket_seconds
            bucket_key = (self._bucket_name(age), bucket_index)
            current = buckets.get(bucket_key)
            normalized = ContainerResourceHistorySample(
                sampled_at=sampled_at,
                cpu_percent=item.cpu_percent,
                memory_usage=item.memory_usage,
                memory_limit=item.memory_limit,
                memory_percent=item.memory_percent,
                disk_read_bytes=item.disk_read_bytes,
                disk_write_bytes=item.disk_write_bytes,
                network_rx_bytes=item.network_rx_bytes,
                network_tx_bytes=item.network_tx_bytes,
            )
            if current is None or normalized.sampled_at >= current.sampled_at:
                buckets[bucket_key] = normalized
        return sorted(buckets.values(), key=lambda item: item.sampled_at)

    def _bucket_name(self, age: timedelta) -> str:
        if age <= timedelta(minutes=15):
            return "recent"
        if age <= timedelta(hours=1):
            return "middle"
        return "old"

    def _bucket_seconds(self, age: timedelta) -> int:
        if age <= timedelta(minutes=15):
            return 30
        if age <= timedelta(hours=1):
            return 120
        return 600


class PostgresContainerResourceHistoryStore:
    def __init__(self, session_factory, retention: timedelta = timedelta(hours=6)) -> None:
        self.session_factory = session_factory
        self.retention = retention

    async def append(
        self,
        agent_id: str,
        container_name: str,
        sample: ContainerResourceHistorySample,
        now: Optional[datetime] = None,
    ) -> None:
        cutoff_now = ensure_aware_utc(now or utcnow())
        values = {
            "agent_id": agent_id,
            "container_name": container_name,
            **vars(sample),
        }
        def save() -> None:
            with self.session_factory.begin() as session:
                session.execute(container_resource_samples.insert().values(**values))
                session.execute(
                    delete(container_resource_samples).where(
                        container_resource_samples.c.sampled_at < cutoff_now - self.retention
                    )
                )
        await asyncio.to_thread(save)

    async def list(
        self,
        agent_id: str,
        container_name: str,
        now: Optional[datetime] = None,
    ) -> ContainerResourceHistory:
        cutoff_now = ensure_aware_utc(now or utcnow())
        def load():
            with self.session_factory() as session:
                return session.execute(
                    select(container_resource_samples)
                    .where(container_resource_samples.c.agent_id == agent_id)
                    .where(container_resource_samples.c.container_name == container_name)
                    .where(container_resource_samples.c.sampled_at >= cutoff_now - self.retention)
                    .where(container_resource_samples.c.sampled_at <= cutoff_now)
                    .order_by(container_resource_samples.c.sampled_at)
                ).mappings().all()
        rows = await asyncio.to_thread(load)
        return ContainerResourceHistory(
            agent_id=agent_id,
            container_name=container_name,
            items=[
                ContainerResourceHistorySample(
                    sampled_at=row["sampled_at"],
                    cpu_percent=row["cpu_percent"],
                    memory_usage=row["memory_usage"],
                    memory_limit=row["memory_limit"],
                    memory_percent=row["memory_percent"],
                    disk_read_bytes=row["disk_read_bytes"],
                    disk_write_bytes=row["disk_write_bytes"],
                    network_rx_bytes=row["network_rx_bytes"],
                    network_tx_bytes=row["network_tx_bytes"],
                )
                for row in rows
            ],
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
        project_environment_repository: ProjectEnvironmentRepository,
        executor: CommandExecutor,
        agent_online: Callable[[str], bool],
        history_store: Optional[InMemoryContainerResourceHistoryStore] = None,
        now: Callable[[], datetime] = utcnow,
        sampler_interval_seconds: float = 30,
    ) -> None:
        self.service_repository = service_repository
        self.project_repository = project_repository
        self.service_environment_repository = service_environment_repository
        self.project_environment_repository = project_environment_repository
        self.executor = executor
        self.agent_online = agent_online
        self.history_store = history_store or InMemoryContainerResourceHistoryStore()
        self.now = now
        self.sampler_interval_seconds = sampler_interval_seconds
        self._sampler_task: Optional[asyncio.Task] = None

    async def get_status(
        self,
        project_id: str,
        service_id: str,
        environment_name: Optional[str] = None,
    ) -> ContainerRuntimeStatus:
        environment = self._require_service_environment(project_id, service_id, environment_name)
        self._require_agent_online(environment.agent_id)

        container_name = environment.container_name
        inspect_result = await self.executor.execute(
            environment.agent_id,
            f"docker inspect --format '{{{{json .}}}}' {shlex.quote(container_name)}",
            timeout_seconds=10,
        )
        if inspect_result.exit_code != 0:
            return ContainerRuntimeStatus(
                agent_id=environment.agent_id,
                container_name=container_name,
                exists=False,
                running=False,
                status="NotFound",
            )

        payload = self._parse_inspect(inspect_result.stdout)
        state = payload.get("State") or {}
        running = bool(state.get("Running"))
        resources = await self._read_resources(environment.agent_id, container_name) if running else None
        if resources is not None:
            resources.cpu_limit = float(environment.cpu_limit)

        return ContainerRuntimeStatus(
            agent_id=environment.agent_id,
            container_name=container_name,
            exists=True,
            running=running,
            status=str(state.get("Status") or ("running" if running else "unknown")),
            image=str((payload.get("Config") or {}).get("Image") or ""),
            command=self._parse_command(payload.get("Config") or {}),
            started_at=str(state.get("StartedAt") or ""),
            finished_at=str(state.get("FinishedAt") or ""),
            restart_count=int(state.get("RestartCount") or 0),
            env=self._parse_env((payload.get("Config") or {}).get("Env") or []),
            ports=self._parse_ports((payload.get("NetworkSettings") or {}).get("Ports") or {}),
            resources=resources,
            image_build=self._parse_image_build((payload.get("Config") or {}).get("Labels") or {}),
        )

    async def get_logs(
        self,
        project_id: str,
        service_id: str,
        environment_name: Optional[str] = None,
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
        environment_name: Optional[str] = None,
    ) -> ContainerResourceHistory:
        environment = self._require_service_environment(project_id, service_id, environment_name)
        return await self.history_store.list(
            environment.agent_id,
            environment.container_name,
            now=self.now(),
        )

    async def sample_all_running_containers(self) -> None:
        containers_by_agent: dict[str, set[str]] = {}
        for environment in self.service_environment_repository.list_enabled():
            if not environment.agent_id or not environment.container_name:
                continue
            containers_by_agent.setdefault(environment.agent_id, set()).add(
                environment.container_name
            )

        agent_ids = [
            agent_id
            for agent_id in containers_by_agent
            if self.agent_online(agent_id)
        ]
        results = await asyncio.gather(
            *(
                self._sample_agent_container_resources(
                    agent_id,
                    sorted(containers_by_agent[agent_id]),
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
            for container_name, sample in result.items():
                await self.history_store.append(
                    agent_id,
                    container_name,
                    sample,
                    now=self.now(),
                )

    def start_resource_history_sampler(self) -> None:
        if self._sampler_task is not None and not self._sampler_task.done():
            return
        self._sampler_task = asyncio.create_task(self._run_resource_history_sampler())

    async def stop_resource_history_sampler(self) -> None:
        if self._sampler_task is None:
            return
        task = self._sampler_task
        self._sampler_task = None
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass

    async def _run_resource_history_sampler(self) -> None:
        while True:
            await self.sample_all_running_containers()
            await asyncio.sleep(self.sampler_interval_seconds)

    async def start(
        self,
        project_id: str,
        service_id: str,
        environment_name: Optional[str] = None,
    ) -> ContainerActionResult:
        return await self._run_action(project_id, service_id, "start", timeout_seconds=30, environment_name=environment_name)

    async def stop(
        self,
        project_id: str,
        service_id: str,
        environment_name: Optional[str] = None,
    ) -> ContainerActionResult:
        return await self._run_action(project_id, service_id, "stop", timeout_seconds=30, environment_name=environment_name)

    async def restart(
        self,
        project_id: str,
        service_id: str,
        environment_name: Optional[str] = None,
    ) -> ContainerActionResult:
        return await self._run_action(project_id, service_id, "restart", timeout_seconds=45, environment_name=environment_name)

    async def delete(
        self,
        project_id: str,
        service_id: str,
        environment_name: Optional[str] = None,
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
        environment_name: Optional[str] = None,
        command_action: Optional[str] = None,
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

    async def _read_resources(
        self,
        agent_id: str,
        container_name: str,
    ) -> Optional[ContainerResourceUsage]:
        result = await self.executor.execute(
            agent_id,
            f"docker stats --no-stream --format '{{{{json .}}}}' {shlex.quote(container_name)}",
            timeout_seconds=10,
        )
        if result.exit_code != 0 or not result.stdout.strip():
            return None
        try:
            payload = json.loads(result.stdout.strip().splitlines()[-1])
        except json.JSONDecodeError:
            return None
        return self._parse_resource_usage(payload)

    def _parse_resource_usage(self, payload: dict) -> ContainerResourceUsage:
        memory_usage, memory_limit = self._split_memory_usage(str(payload.get("MemUsage") or ""))
        disk_read_bytes, disk_write_bytes = self._split_io_bytes(str(payload.get("BlockIO") or ""))
        network_rx_bytes, network_tx_bytes = self._split_io_bytes(str(payload.get("NetIO") or ""))
        return ContainerResourceUsage(
            cpu_percent=self._parse_percent(payload.get("CPUPerc")),
            memory_usage=memory_usage,
            memory_limit=memory_limit,
            memory_percent=self._parse_percent(payload.get("MemPerc")),
            disk_read_bytes=disk_read_bytes,
            disk_write_bytes=disk_write_bytes,
            network_rx_bytes=network_rx_bytes,
            network_tx_bytes=network_tx_bytes,
        )

    async def _sample_agent_container_resources(
        self,
        agent_id: str,
        container_names: List[str],
    ) -> dict[str, ContainerResourceHistorySample]:
        if not container_names:
            return {}
        result = await self.executor.execute(
            agent_id,
            "docker stats --no-stream --format '{{json .}}' "
            + " ".join(shlex.quote(container_name) for container_name in container_names),
            timeout_seconds=10,
        )
        if result.exit_code != 0 or not result.stdout.strip():
            return {}

        expected_names = set(container_names)
        sampled_at = self.now()
        samples: dict[str, ContainerResourceHistorySample] = {}
        for line in result.stdout.splitlines():
            try:
                payload = json.loads(line)
            except json.JSONDecodeError:
                continue
            container_name = str(payload.get("Name") or "")
            if container_name not in expected_names:
                continue
            resources = self._parse_resource_usage(payload)
            samples[container_name] = ContainerResourceHistorySample(
                sampled_at=sampled_at,
                cpu_percent=resources.cpu_percent,
                memory_usage=resources.memory_usage,
                memory_limit=resources.memory_limit,
                memory_percent=resources.memory_percent,
                disk_read_bytes=resources.disk_read_bytes,
                disk_write_bytes=resources.disk_write_bytes,
                network_rx_bytes=resources.network_rx_bytes,
                network_tx_bytes=resources.network_tx_bytes,
            )
        return samples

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
        environment_name: Optional[str],
    ):
        service = self._require_service(project_id, service_id)
        if environment_name:
            clean_environment_name = slugify_name(environment_name)
        else:
            default_environment = self.project_environment_repository.get_default_environment(project_id)
            if default_environment is None:
                raise ValueError("project default environment is required")
            clean_environment_name = default_environment.name
        environment = self.service_environment_repository.get_environment(
            service.id,
            clean_environment_name,
        )
        if environment is None or not environment.enabled:
            raise ValueError("service environment is not enabled")
        return environment

    def _require_agent_online(self, agent_id: str) -> None:
        if not self.agent_online(agent_id):
            raise ValueError("agent is offline")

    def _parse_inspect(self, stdout: str) -> dict:
        parsed = json.loads(stdout.strip())
        if isinstance(parsed, list):
            return parsed[0] if parsed else {}
        if isinstance(parsed, dict):
            return parsed
        return {}

    def _parse_env(self, values: List[str]) -> Dict[str, str]:
        env: Dict[str, str] = {}
        for item in values:
            if "=" not in item:
                continue
            key, value = item.split("=", 1)
            env[key] = value
        return env

    def _parse_ports(self, values: dict) -> List[ContainerPortMapping]:
        ports: List[ContainerPortMapping] = []
        for private, bindings in values.items():
            private_port, _, protocol = str(private).partition("/")
            if not bindings:
                ports.append(ContainerPortMapping(private_port=private_port, type=protocol or "tcp"))
                continue
            for binding in bindings:
                ports.append(
                    ContainerPortMapping(
                        private_port=private_port,
                        type=protocol or "tcp",
                        public_address=str(binding.get("HostIp") or ""),
                        public_port=str(binding.get("HostPort") or ""),
                    )
                )
        return ports

    def _parse_command(self, config: dict) -> str:
        parts = self._shell_parts(config.get("Entrypoint")) + self._shell_parts(config.get("Cmd"))
        return shlex.join(parts) if parts else ""

    def _shell_parts(self, value: object) -> List[str]:
        if value is None:
            return []
        if isinstance(value, list):
            return [str(item) for item in value if str(item)]
        text = str(value).strip()
        return [text] if text else []

    def _parse_image_build(self, labels: dict) -> Optional[ContainerImageBuildMetadata]:
        git_branch = str(labels.get("devops-control-plane.git.branch") or "")
        commit_sha = str(
            labels.get("devops-control-plane.git.commit")
            or labels.get("org.opencontainers.image.revision")
            or ""
        )
        commit_info = str(labels.get("devops-control-plane.git.commit_info") or "")
        if not any([git_branch, commit_sha, commit_info]):
            return None
        return ContainerImageBuildMetadata(
            git_branch=git_branch,
            commit_sha=commit_sha,
            commit_info=commit_info,
        )

    def _parse_percent(self, value: object) -> Optional[float]:
        if value is None:
            return None
        text = str(value).strip().rstrip("%")
        if not text:
            return None
        try:
            return float(text)
        except ValueError:
            return None

    def _split_memory_usage(self, value: str) -> tuple[str, str]:
        if " / " not in value:
            return value.strip(), ""
        used, limit = value.split(" / ", 1)
        return used.strip(), limit.strip()

    def _split_io_bytes(self, value: str) -> tuple[Optional[int], Optional[int]]:
        if " / " not in value:
            parsed = self._parse_byte_value(value)
            return parsed, None
        first, second = value.split(" / ", 1)
        return self._parse_byte_value(first), self._parse_byte_value(second)

    def _parse_byte_value(self, value: str) -> Optional[int]:
        text = value.strip()
        if not text:
            return None
        number = ""
        unit = ""
        for character in text:
            if character.isdigit() or character == ".":
                number += character
            elif not character.isspace():
                unit += character
        if not number:
            return None
        try:
            amount = float(number)
        except ValueError:
            return None
        unit_multipliers = {
            "B": 1,
            "KB": 1000,
            "KIB": 1024,
            "MB": 1000**2,
            "MIB": 1024**2,
            "GB": 1000**3,
            "GIB": 1024**3,
            "TB": 1000**4,
            "TIB": 1024**4,
        }
        multiplier = unit_multipliers.get(unit.upper(), 1)
        return int(amount * multiplier)
