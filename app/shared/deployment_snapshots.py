from __future__ import annotations

import base64
from copy import deepcopy
from datetime import datetime
from typing import Any

from nacl.exceptions import CryptoError
from nacl.secret import SecretBox
from nacl.utils import random as random_bytes

from .utils import utcnow
from ..modules.projects.domain import ProjectNetwork
from ..modules.services.domain import BranchTracking, DockerService, ServiceEnvironment


SNAPSHOT_VERSION = 1
MASKED_SECRET = "••••••••"


class SnapshotEncryptionError(RuntimeError):
    pass


class DeploymentSnapshotCodec:
    def __init__(self, encoded_key: str) -> None:
        try:
            key = base64.b64decode(str(encoded_key or ""), validate=True)
        except (ValueError, TypeError) as exc:
            raise SnapshotEncryptionError(
                "DEPLOYMENT_SNAPSHOT_ENCRYPTION_KEY must be valid base64"
            ) from exc
        if len(key) != SecretBox.KEY_SIZE:
            raise SnapshotEncryptionError(
                "DEPLOYMENT_SNAPSHOT_ENCRYPTION_KEY must decode to 32 bytes"
            )
        self._box = SecretBox(key)

    def service_snapshot(
        self,
        service: DockerService,
        *,
        image_repository: str,
        captured_at: datetime | None = None,
    ) -> dict[str, Any]:
        captured = captured_at or utcnow()
        return {
            "snapshot_version": SNAPSHOT_VERSION,
            "captured_at": captured.isoformat(),
            "service": {
                "id": service.id,
                "project_id": service.project_id,
                "name": service.name,
                "image_repository_id": service.image_repository_id,
                "image_repository": image_repository,
                "build": {
                    "enabled": service.build_enabled,
                    "agent_id": service.build_agent_id,
                    "github_installation_id": service.github_installation_id,
                    "github_repository_id": service.github_repository_id,
                    "github_repository_full_name": service.github_repository_full_name,
                    "dockerfile_path": service.dockerfile_path,
                    "context_dir": service.build_context_dir,
                    "multi_platform_enabled": service.multi_platform_build_enabled,
                    "platforms": list(service.build_platforms),
                    "timeout_minutes": service.build_timeout_minutes,
                },
                "health_check": {
                    "port": service.health_check_port,
                    "path": service.health_check_path,
                    "timeout_seconds": service.health_check_timeout_seconds,
                    "interval_seconds": service.health_check_interval_seconds,
                    "retries": service.health_check_retries,
                },
                "network_ids": list(service.network_ids),
                "networks": [self._network_snapshot(item) for item in service.networks],
            },
        }

    def environment_snapshot(
        self,
        environment: ServiceEnvironment,
        *,
        captured_at: datetime | None = None,
    ) -> dict[str, Any]:
        captured = captured_at or utcnow()
        variables: list[dict[str, Any]] = []
        for raw in environment.env:
            variable = dict(raw)
            value = str(variable.pop("value", "") or "")
            if bool(variable.get("sensitive")):
                variable["encrypted_value"] = self._encrypt(value)
                variable["has_value"] = bool(value)
            else:
                variable["value"] = value
            variables.append(variable)
        return {
            "snapshot_version": SNAPSHOT_VERSION,
            "captured_at": captured.isoformat(),
            "environment": {
                "id": environment.id,
                "project_id": environment.project_id,
                "service_id": environment.service_id,
                "environment_name": environment.environment_name,
                "agent_id": environment.agent_id,
                "container_base_name": environment.container_base_name,
                "container_name": environment.container_name,
                "remark": environment.remark,
                "ports": deepcopy(environment.ports),
                "env": variables,
                "volumes": list(environment.volumes),
                "memory_limit_mb": environment.memory_limit_mb,
                "cpu_limit": environment.cpu_limit,
                "restart_policy": environment.restart_policy,
                "network_ids": list(environment.network_ids),
                "networks": [
                    self._network_snapshot(item) for item in environment.networks
                ],
                "branch_tracking": {
                    "enabled": environment.branch_tracking.enabled,
                    "operator": environment.branch_tracking.operator,
                    "branches": list(environment.branch_tracking.branches),
                },
            },
        }

    def restore_service(self, snapshot: dict[str, Any]) -> DockerService:
        value = dict(snapshot.get("service") or {})
        build = dict(value.get("build") or {})
        health = dict(value.get("health_check") or {})
        networks = [self._restore_network(item) for item in value.get("networks") or []]
        return DockerService(
            id=str(value.get("id") or ""),
            project_id=str(value.get("project_id") or ""),
            name=str(value.get("name") or ""),
            image_repository_id=str(value.get("image_repository_id") or ""),
            image_repository=str(value.get("image_repository") or ""),
            build_enabled=bool(build.get("enabled")),
            build_agent_id=str(build.get("agent_id") or ""),
            github_installation_id=int(build.get("github_installation_id") or 0),
            github_repository_id=int(build.get("github_repository_id") or 0),
            github_repository_full_name=str(
                build.get("github_repository_full_name") or ""
            ),
            dockerfile_path=str(build.get("dockerfile_path") or "Dockerfile"),
            build_context_dir=str(build.get("context_dir") or "."),
            multi_platform_build_enabled=bool(build.get("multi_platform_enabled")),
            build_platforms=list(build.get("platforms") or []),
            build_timeout_minutes=int(build.get("timeout_minutes") or 10),
            network_ids=list(value.get("network_ids") or []),
            networks=networks,
            health_check_port=int(health.get("port") or 0),
            health_check_path=str(health.get("path") or "/"),
            health_check_timeout_seconds=int(health.get("timeout_seconds") or 5),
            health_check_interval_seconds=int(health.get("interval_seconds") or 2),
            health_check_retries=int(health.get("retries") or 5),
        )

    def restore_environment(self, snapshot: dict[str, Any]) -> ServiceEnvironment:
        value = dict(snapshot.get("environment") or {})
        tracking = dict(value.get("branch_tracking") or {})
        variables: list[dict[str, Any]] = []
        for raw in value.get("env") or []:
            variable = dict(raw)
            encrypted = variable.pop("encrypted_value", None)
            variable.pop("has_value", None)
            if encrypted is not None:
                variable["value"] = self._decrypt(dict(encrypted))
            else:
                variable["value"] = str(variable.get("value") or "")
            variables.append(variable)
        networks = [self._restore_network(item) for item in value.get("networks") or []]
        return ServiceEnvironment(
            id=str(value.get("id") or ""),
            project_id=str(value.get("project_id") or ""),
            service_id=str(value.get("service_id") or ""),
            environment_name=str(value.get("environment_name") or ""),
            agent_id=str(value.get("agent_id") or ""),
            container_base_name=str(value.get("container_base_name") or ""),
            container_name=str(value.get("container_name") or ""),
            remark=str(value.get("remark") or ""),
            ports=deepcopy(value.get("ports") or []),
            env=variables,
            volumes=list(value.get("volumes") or []),
            network_ids=list(value.get("network_ids") or []),
            networks=networks,
            memory_limit_mb=int(value.get("memory_limit_mb") or 0),
            cpu_limit=float(value.get("cpu_limit") or 0),
            restart_policy=str(value.get("restart_policy") or "unless-stopped"),
            branch_tracking=BranchTracking(
                enabled=bool(tracking.get("enabled")),
                operator=str(tracking.get("operator") or "is"),
                branches=list(tracking.get("branches") or []),
            ),
        )

    @staticmethod
    def public_snapshot(
        service_snapshot: dict[str, Any],
        environment_snapshot: dict[str, Any],
    ) -> dict[str, Any]:
        service_copy = deepcopy(service_snapshot)
        environment_copy = deepcopy(environment_snapshot)
        environment = dict(environment_copy.get("environment") or {})
        public_variables: list[dict[str, Any]] = []
        for raw in environment.get("env") or []:
            variable = dict(raw)
            encrypted = variable.pop("encrypted_value", None)
            if encrypted is not None:
                variable["value"] = MASKED_SECRET
            variable.pop("has_value", None)
            public_variables.append(variable)
        environment["env"] = public_variables
        environment_copy["environment"] = environment
        return {
            "snapshot_version": int(
                service_copy.get("snapshot_version")
                or environment_copy.get("snapshot_version")
                or SNAPSHOT_VERSION
            ),
            "captured_at": service_copy.get("captured_at")
            or environment_copy.get("captured_at"),
            "service": service_copy.get("service") or {},
            "environment": environment_copy.get("environment") or {},
        }

    def _encrypt(self, value: str) -> dict[str, str]:
        nonce = random_bytes(SecretBox.NONCE_SIZE)
        encrypted = self._box.encrypt(value.encode("utf-8"), nonce)
        return {
            "algorithm": "secretbox-v1",
            "nonce": base64.b64encode(nonce).decode("ascii"),
            "ciphertext": base64.b64encode(encrypted.ciphertext).decode("ascii"),
        }

    def _decrypt(self, payload: dict[str, Any]) -> str:
        try:
            nonce = base64.b64decode(str(payload.get("nonce") or ""), validate=True)
            ciphertext = base64.b64decode(
                str(payload.get("ciphertext") or ""), validate=True
            )
            return self._box.decrypt(ciphertext, nonce).decode("utf-8")
        except (ValueError, TypeError, CryptoError, UnicodeDecodeError) as exc:
            raise SnapshotEncryptionError("deployment snapshot cannot be decrypted") from exc

    @staticmethod
    def _network_snapshot(network: ProjectNetwork) -> dict[str, Any]:
        return {
            "id": network.id,
            "project_id": network.project_id,
            "environment_name": network.environment_name,
            "name": network.name,
            "docker_name": network.docker_name,
            "driver": network.driver,
        }

    @staticmethod
    def _restore_network(value: dict[str, Any]) -> ProjectNetwork:
        return ProjectNetwork(
            id=str(value.get("id") or ""),
            project_id=str(value.get("project_id") or ""),
            environment_name=str(value.get("environment_name") or "production"),
            name=str(value.get("name") or ""),
            docker_name=str(value.get("docker_name") or ""),
            driver=str(value.get("driver") or "bridge"),
        )
