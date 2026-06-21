from __future__ import annotations

import json
import shlex
from dataclasses import dataclass, field
from typing import Callable, Dict, List, Optional

from .repositories import ProjectRepository, ServiceRepository
from .runner import CommandExecutor


@dataclass
class ContainerPortMapping:
    private_port: str
    type: str
    public_address: str = ""
    public_port: str = ""


@dataclass
class ContainerResourceUsage:
    cpu_percent: Optional[float] = None
    memory_usage: str = ""
    memory_limit: str = ""
    memory_percent: Optional[float] = None


@dataclass
class ContainerRuntimeStatus:
    agent_id: str
    container_name: str
    exists: bool
    running: bool
    status: str
    image: str = ""
    started_at: str = ""
    finished_at: str = ""
    restart_count: int = 0
    env: Dict[str, str] = field(default_factory=dict)
    ports: List[ContainerPortMapping] = field(default_factory=list)
    resources: Optional[ContainerResourceUsage] = None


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


class ContainerRuntimeService:
    def __init__(
        self,
        service_repository: ServiceRepository,
        project_repository: ProjectRepository,
        executor: CommandExecutor,
        agent_online: Callable[[str], bool],
    ) -> None:
        self.service_repository = service_repository
        self.project_repository = project_repository
        self.executor = executor
        self.agent_online = agent_online

    async def get_status(self, project_id: str, service_id: str) -> ContainerRuntimeStatus:
        service = self._require_service(project_id, service_id)
        self._require_agent_online(service.default_agent_id)

        container_name = service.container_name
        inspect_result = await self.executor.execute(
            service.default_agent_id,
            f"docker inspect --format '{{{{json .}}}}' {shlex.quote(container_name)}",
            timeout_seconds=10,
        )
        if inspect_result.exit_code != 0:
            return ContainerRuntimeStatus(
                agent_id=service.default_agent_id,
                container_name=container_name,
                exists=False,
                running=False,
                status="NotFound",
            )

        payload = self._parse_inspect(inspect_result.stdout)
        state = payload.get("State") or {}
        running = bool(state.get("Running"))
        resources = await self._read_resources(service.default_agent_id, container_name) if running else None

        return ContainerRuntimeStatus(
            agent_id=service.default_agent_id,
            container_name=container_name,
            exists=True,
            running=running,
            status=str(state.get("Status") or ("running" if running else "unknown")),
            image=str((payload.get("Config") or {}).get("Image") or ""),
            started_at=str(state.get("StartedAt") or ""),
            finished_at=str(state.get("FinishedAt") or ""),
            restart_count=int(state.get("RestartCount") or 0),
            env=self._parse_env((payload.get("Config") or {}).get("Env") or []),
            ports=self._parse_ports((payload.get("NetworkSettings") or {}).get("Ports") or {}),
            resources=resources,
        )

    async def get_logs(self, project_id: str, service_id: str) -> ContainerRuntimeLogs:
        service = self._require_service(project_id, service_id)
        self._require_agent_online(service.default_agent_id)
        return ContainerRuntimeLogs(
            agent_id=service.default_agent_id,
            container_name=service.container_name,
            logs=await self._read_logs(service.default_agent_id, service.container_name),
        )

    async def start(self, project_id: str, service_id: str) -> ContainerActionResult:
        return await self._run_action(project_id, service_id, "start", timeout_seconds=30)

    async def stop(self, project_id: str, service_id: str) -> ContainerActionResult:
        return await self._run_action(project_id, service_id, "stop", timeout_seconds=30)

    async def restart(self, project_id: str, service_id: str) -> ContainerActionResult:
        return await self._run_action(project_id, service_id, "restart", timeout_seconds=45)

    async def delete(self, project_id: str, service_id: str) -> ContainerActionResult:
        return await self._run_action(
            project_id,
            service_id,
            "delete",
            timeout_seconds=30,
            command_action="rm -f",
        )

    async def _run_action(
        self,
        project_id: str,
        service_id: str,
        action: str,
        timeout_seconds: int,
        command_action: Optional[str] = None,
    ) -> ContainerActionResult:
        service = self._require_service(project_id, service_id)
        self._require_agent_online(service.default_agent_id)
        docker_action = command_action or action
        result = await self.executor.execute(
            service.default_agent_id,
            f"docker {docker_action} {shlex.quote(service.container_name)}",
            timeout_seconds=timeout_seconds,
        )
        message = (result.stdout or result.stderr or "").strip()
        if result.exit_code != 0:
            raise ValueError(message or f"docker {docker_action} failed")
        return ContainerActionResult(
            action=action,
            agent_id=service.default_agent_id,
            container_name=service.container_name,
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
        memory_usage, memory_limit = self._split_memory_usage(str(payload.get("MemUsage") or ""))
        return ContainerResourceUsage(
            cpu_percent=self._parse_percent(payload.get("CPUPerc")),
            memory_usage=memory_usage,
            memory_limit=memory_limit,
            memory_percent=self._parse_percent(payload.get("MemPerc")),
        )

    def _require_service(self, project_id: str, service_id: str):
        if self.project_repository.get_project(project_id) is None:
            raise KeyError("project not found")
        service = self.service_repository.get_service(service_id)
        if service is None or service.project_id != project_id:
            raise KeyError("service not found")
        return service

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
