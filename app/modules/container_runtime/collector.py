from __future__ import annotations

import base64
import binascii
import json
import shlex
from datetime import datetime
from typing import Callable

from ...infrastructure.agent_execution import CommandExecutor
from .domain import (
    ContainerImageBuildMetadata,
    ContainerPortMapping,
    ContainerResourceUsage,
    ContainerRuntimeStatus,
    ContainerStatusCollectionError,
)


_CONTAINER_MARKER = "__DCP_CONTAINER__"
_INSPECT_END_MARKER = "__DCP_INSPECT_END__"
_STATS_MARKER = "__DCP_STATS__"


class ContainerStatusCollector:
    """Collect normalized Docker status with one remote command per agent."""

    def __init__(self, executor: CommandExecutor, now: Callable[[], datetime]) -> None:
        self.executor = executor
        self.now = now

    async def collect(
        self,
        agent_id: str,
        container_name: str,
        cpu_limit: float,
    ) -> ContainerRuntimeStatus:
        statuses = await self.collect_many(
            agent_id,
            {container_name: cpu_limit},
        )
        status = statuses.get(container_name)
        if status is None:
            raise ContainerStatusCollectionError("failed to collect container status")
        return status

    async def collect_many(
        self,
        agent_id: str,
        targets: dict[str, float],
    ) -> dict[str, ContainerRuntimeStatus]:
        if not targets:
            return {}
        try:
            result = await self.executor.execute(
                agent_id,
                self._build_command(sorted(targets)),
                timeout_seconds=10,
            )
        except Exception as exc:
            raise ContainerStatusCollectionError(
                "container status collection failed"
            ) from exc
        if result.exit_code != 0:
            message = (result.stderr or result.stdout or "").strip()
            raise ContainerStatusCollectionError(
                message or "container status collection failed"
            )
        return self._parse_output(
            agent_id,
            targets,
            result.stdout or "",
        )

    def _build_command(self, container_names: list[str]) -> str:
        # Build the stats argument list from successful inspect calls. Docker
        # stats aborts the whole batch when even one configured container no
        # longer exists, which would otherwise hide resource data for every
        # healthy container on the same agent.
        parts: list[str] = ["set --"]
        for container_name in container_names:
            encoded_name = base64.urlsafe_b64encode(container_name.encode()).decode()
            parts.extend(
                [
                    f"printf '%s\\n' '{_CONTAINER_MARKER}{encoded_name}'",
                    (
                        "docker inspect --format '{{json .}}' "
                        f"{shlex.quote(container_name)} 2>&1"
                    ),
                    "dcp_inspect_code=$?",
                    (
                        'if [ "$dcp_inspect_code" -eq 0 ]; then '
                        f'set -- "$@" {shlex.quote(container_name)}; fi'
                    ),
                    f"printf '%s%s\\n' '{_INSPECT_END_MARKER}' \"$dcp_inspect_code\"",
                ]
            )
        parts.append(f"printf '%s\\n' '{_STATS_MARKER}'")
        parts.append(
            'if [ "$#" -gt 0 ]; then '
            "docker stats --no-stream --format '{{json .}}' \"$@\"; fi"
        )
        parts.append("true")
        return "; ".join(parts)

    def _parse_output(
        self,
        agent_id: str,
        targets: dict[str, float],
        stdout: str,
    ) -> dict[str, ContainerRuntimeStatus]:
        inspect_payloads: dict[str, dict | None] = {}
        stats_payloads: dict[str, dict] = {}
        current_name: str | None = None
        current_lines: list[str] = []
        reading_stats = False

        for raw_line in stdout.splitlines():
            line = raw_line.strip()
            if line == _STATS_MARKER:
                current_name = None
                current_lines = []
                reading_stats = True
                continue
            if reading_stats:
                try:
                    payload = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if not isinstance(payload, dict):
                    continue
                name = str(payload.get("Name") or "")
                if name:
                    stats_payloads[name] = payload
                continue
            if line.startswith(_CONTAINER_MARKER):
                try:
                    current_name = self._decode_name(
                        line.removeprefix(_CONTAINER_MARKER)
                    )
                except ContainerStatusCollectionError:
                    current_name = None
                current_lines = []
                continue
            if line.startswith(_INSPECT_END_MARKER) and current_name is not None:
                exit_code = self._parse_exit_code(line.removeprefix(_INSPECT_END_MARKER))
                if exit_code == 0:
                    try:
                        inspect_payloads[current_name] = self._parse_inspect(
                            "\n".join(current_lines)
                        )
                    except ValueError:
                        pass
                elif self._is_not_found_error(current_lines):
                    inspect_payloads[current_name] = None
                current_name = None
                current_lines = []
                continue
            if current_name is not None:
                current_lines.append(raw_line)

        sampled_at = self.now()
        statuses: dict[str, ContainerRuntimeStatus] = {}
        for container_name, cpu_limit in targets.items():
            if container_name not in inspect_payloads:
                continue
            payload = inspect_payloads[container_name]
            if payload is None:
                statuses[container_name] = ContainerRuntimeStatus(
                    agent_id=agent_id,
                    container_name=container_name,
                    exists=False,
                    running=False,
                    status="NotFound",
                    sampled_at=sampled_at,
                    data_source="live",
                )
                continue
            resources_payload = stats_payloads.get(container_name)
            statuses[container_name] = self._status_from_inspect(
                agent_id,
                container_name,
                payload,
                resources_payload,
                cpu_limit,
                sampled_at,
            )
        return statuses

    def _status_from_inspect(
        self,
        agent_id: str,
        container_name: str,
        payload: dict,
        resources_payload: dict | None,
        cpu_limit: float,
        sampled_at: datetime,
    ) -> ContainerRuntimeStatus:
        state = payload.get("State") or {}
        config = payload.get("Config") or {}
        running = bool(state.get("Running"))
        resources = (
            self._parse_resource_usage(resources_payload)
            if running and resources_payload is not None
            else None
        )
        if resources is not None:
            resources.cpu_limit = float(cpu_limit)
        return ContainerRuntimeStatus(
            agent_id=agent_id,
            container_name=container_name,
            exists=True,
            running=running,
            status=str(state.get("Status") or ("running" if running else "unknown")),
            image=str(config.get("Image") or ""),
            command=self._parse_command(config),
            started_at=str(state.get("StartedAt") or ""),
            finished_at=str(state.get("FinishedAt") or ""),
            restart_count=int(state.get("RestartCount") or 0),
            env=self._parse_env(config.get("Env") or []),
            ports=self._parse_ports((payload.get("NetworkSettings") or {}).get("Ports") or {}),
            resources=resources,
            image_build=self._parse_image_build(config.get("Labels") or {}),
            sampled_at=sampled_at,
            data_source="live",
        )

    def _parse_inspect(self, stdout: str) -> dict:
        try:
            parsed = json.loads(stdout.strip())
        except json.JSONDecodeError as exc:
            raise ContainerStatusCollectionError(
                "invalid docker inspect response"
            ) from exc
        if isinstance(parsed, list):
            parsed = parsed[0] if parsed else None
        if (
            isinstance(parsed, dict)
            and isinstance(parsed.get("State"), dict)
            and isinstance(parsed.get("Config"), dict)
        ):
            return parsed
        raise ContainerStatusCollectionError("invalid docker inspect response")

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

    def _parse_env(self, values: list[str]) -> dict[str, str]:
        env: dict[str, str] = {}
        for item in values:
            if "=" in item:
                key, value = item.split("=", 1)
                env[key] = value
        return env

    def _parse_ports(self, values: dict) -> list[ContainerPortMapping]:
        ports: list[ContainerPortMapping] = []
        for private, bindings in values.items():
            private_port, _, protocol = str(private).partition("/")
            if not bindings:
                ports.append(
                    ContainerPortMapping(private_port=private_port, type=protocol or "tcp")
                )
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

    def _shell_parts(self, value: object) -> list[str]:
        if value is None:
            return []
        if isinstance(value, list):
            return [str(item) for item in value if str(item)]
        text = str(value).strip()
        return [text] if text else []

    def _parse_image_build(self, labels: dict) -> ContainerImageBuildMetadata | None:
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

    def _parse_percent(self, value: object) -> float | None:
        text = str(value or "").strip().rstrip("%")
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

    def _split_io_bytes(self, value: str) -> tuple[int | None, int | None]:
        if " / " not in value:
            return self._parse_byte_value(value), None
        first, second = value.split(" / ", 1)
        return self._parse_byte_value(first), self._parse_byte_value(second)

    def _parse_byte_value(self, value: str) -> int | None:
        text = value.strip()
        if not text:
            return None
        number = "".join(character for character in text if character.isdigit() or character == ".")
        unit = "".join(
            character for character in text if not character.isdigit() and character != "." and not character.isspace()
        )
        if not number:
            return None
        try:
            amount = float(number)
        except ValueError:
            return None
        multipliers = {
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
        multiplier = multipliers.get(unit.upper())
        return int(amount * multiplier) if multiplier is not None else None

    def _decode_name(self, value: str) -> str:
        try:
            decoded = base64.b64decode(
                value.encode(),
                altchars=b"-_",
                validate=True,
            ).decode()
            if not decoded:
                raise ValueError("empty container marker")
            return decoded
        except (binascii.Error, ValueError, UnicodeDecodeError) as exc:
            raise ContainerStatusCollectionError("invalid container marker") from exc

    def _is_not_found_error(self, lines: list[str]) -> bool:
        message = " ".join(lines).casefold()
        return "no such object" in message or "no such container" in message

    def _parse_exit_code(self, value: str) -> int:
        try:
            return int(value)
        except ValueError:
            return 1
