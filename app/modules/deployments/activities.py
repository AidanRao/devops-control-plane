from __future__ import annotations

import shlex
from typing import Mapping

from ..services.domain import DockerService, ServiceEnvironment
from .domain import Deployment


class DeploymentOperationFactory:
    """Builds idempotent Docker runtime operation specifications."""

    @staticmethod
    def runtime_image_reference(deployment: Deployment) -> str:
        digest = str(deployment.image_digest or "").strip()
        if not digest.startswith("sha256:"):
            raise ValueError("deployment image digest is required")
        suffix = f":{deployment.image_tag}"
        if not deployment.resolved_image.endswith(suffix):
            raise ValueError("deployment image reference does not match its tag")
        return f"{deployment.resolved_image[:-len(suffix)]}@{digest}"

    def image_pull(
        self,
        deployment: Deployment,
        registry_auth: Mapping[str, str] | None,
    ) -> tuple[str, dict, dict, int]:
        spec = {"image": self.runtime_image_reference(deployment)}
        persisted = dict(spec)
        if registry_auth:
            spec["registryAuth"] = dict(registry_auth)
            persisted["registryAuth"] = {
                **dict(registry_auth),
                "password": "***",
            }
        return "image.pull", spec, persisted, 300

    @staticmethod
    def ensure_networks(
        environment: ServiceEnvironment,
    ) -> tuple[str, str, int] | None:
        names = [item.docker_name for item in environment.networks]
        if not names:
            return None
        commands = [
            "docker network inspect {name} >/dev/null 2>&1 || "
            "docker network create --driver bridge {name}".format(
                name=shlex.quote(name)
            )
            for name in names
        ]
        return " && ".join(commands), "ensure configured Docker networks", 300

    @staticmethod
    def inspect(deployment: Deployment) -> tuple[str, dict, dict, int]:
        spec = {"containerName": deployment.container_name}
        return "container.inspect", spec, spec, 60

    @staticmethod
    def stop(deployment: Deployment) -> tuple[str, dict, dict, int]:
        spec = {"containerName": deployment.container_name, "timeoutSeconds": 10}
        return "container.stop", spec, spec, 60

    @staticmethod
    def remove(deployment: Deployment) -> tuple[str, dict, dict, int]:
        spec = {"containerName": deployment.container_name, "force": False}
        return "container.remove", spec, spec, 60

    def run(
        self, deployment: Deployment, environment: ServiceEnvironment
    ) -> tuple[str, dict, dict, int]:
        network_names = [item.docker_name for item in environment.networks]
        spec = {
            "containerName": environment.container_name,
            "image": self.runtime_image_reference(deployment),
            "detach": True,
            "restartPolicy": environment.restart_policy,
            "ports": [
                {
                    "hostPort": int(port["host_port"]),
                    "containerPort": int(port["container_port"]),
                    "protocol": "tcp",
                }
                for port in environment.ports
            ],
            "env": {
                str(variable["key"]): str(variable.get("value") or "")
                for variable in environment.env
            },
            "volumes": [self._parse_volume(value) for value in environment.volumes],
            "networks": network_names[:1],
            "resources": {
                "memoryLimitMb": int(environment.memory_limit_mb),
                "cpuLimit": float(environment.cpu_limit),
            },
        }
        persisted = {**spec, "env": {key: "***" for key in spec["env"]}}
        return "container.run", spec, persisted, 300

    @staticmethod
    def connect_networks(
        deployment: Deployment, environment: ServiceEnvironment
    ) -> tuple[str, str, int] | None:
        names = [item.docker_name for item in environment.networks][1:]
        if not names:
            return None
        commands = [
            "docker network connect {network} {container} 2>/dev/null || "
            "docker network inspect {network} --format "
            "'{{{{json .Containers}}}}' | grep -q {container}".format(
                network=shlex.quote(name),
                container=shlex.quote(deployment.container_name),
            )
            for name in names
        ]
        return " && ".join(commands), "connect additional Docker networks", 300

    @staticmethod
    def verify_running(deployment: Deployment) -> tuple[str, dict, dict, int]:
        spec = {"containerName": deployment.container_name}
        return "container.verifyRunning", spec, spec, 60

    @staticmethod
    def health_check(
        deployment: Deployment, service: DockerService
    ) -> tuple[str, dict, dict, int] | None:
        if service.health_check_port <= 0:
            return None
        spec = {
            "containerName": deployment.container_name,
            "url": f"http://127.0.0.1:{int(service.health_check_port)}{service.health_check_path}",
            "timeoutSeconds": int(service.health_check_timeout_seconds),
            "intervalSeconds": int(service.health_check_interval_seconds),
            "retries": int(service.health_check_retries),
        }
        timeout = (
            service.health_check_timeout_seconds * service.health_check_retries
            + service.health_check_interval_seconds
            * max(service.health_check_retries - 1, 0)
        )
        return "health.httpCheck", spec, spec, max(1, timeout)

    @staticmethod
    def _parse_volume(value: str) -> dict:
        parts = value.split(":")
        return {
            "source": parts[0],
            "target": parts[1] if len(parts) > 1 else "",
            "mode": (parts[2] if len(parts) > 2 else "rw") or "rw",
        }
