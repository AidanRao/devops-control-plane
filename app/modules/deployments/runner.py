from __future__ import annotations

import asyncio
import base64
import logging
import shlex
import uuid
from types import SimpleNamespace
from typing import Callable, Mapping, Protocol

logger = logging.getLogger(__name__)

from ...infrastructure.agent_execution import RuntimeOperationExecutor
from ..agents.domain import CommandExecutionResult
from ..services.domain import DockerService, ServiceEnvironment
from .domain import Deployment, DeploymentStep
from ...shared.utils import utcnow

class DockerDeploymentRunner:
    def __init__(self, executor: RuntimeOperationExecutor) -> None:
        self.executor = executor

    async def run(
        self,
        deployment: Deployment,
        service: DockerService,
        service_environment: ServiceEnvironment,
        registry_auth: Mapping[str, str] | None = None,
        record_progress: Callable[[Deployment], None] | None = None,
    ) -> None:
        runtime_image = self._runtime_image_reference(deployment)
        image_pull_spec = self._image_pull_spec(runtime_image, registry_auth)
        result = await self._execute_operation(
            deployment,
            "Pull image",
            "image.pull",
            image_pull_spec,
            stored_spec=self._redact_operation_spec(image_pull_spec),
            timeout_seconds=300,
            record_progress=record_progress,
        )
        if result.status != "Succeeded":
            self._fail(deployment, record_progress)
            return

        network_names = [network.docker_name for network in service_environment.networks]
        if network_names:
            for network_name in network_names:
                result = await self._execute_operation(
                    deployment,
                    f"Ensure Docker network: {network_name}",
                    "network.ensure",
                    self._network_ensure_spec(network_name),
                    record_progress=record_progress,
                )
                if result.status != "Succeeded":
                    self._fail(deployment, record_progress)
                    return
        else:
            self._add_skipped_step(deployment, "Ensure Docker network", record_progress)

        result = await self._execute_operation(
            deployment,
            "Inspect old container",
            "container.inspect",
            self._container_inspect_spec(deployment),
            record_progress=record_progress,
        )
        if result.status != "Succeeded":
            self._fail(deployment, record_progress)
            return
        old_container_exists = bool(result.details.get("exists"))

        if old_container_exists:
            result = await self._execute_operation(
                deployment,
                "Stop old container",
                "container.stop",
                self._container_stop_spec(deployment),
                record_progress=record_progress,
            )
            if result.status != "Succeeded":
                self._fail(deployment, record_progress)
                return
            result = await self._execute_operation(
                deployment,
                "Remove old container",
                "container.remove",
                self._container_remove_spec(deployment),
                record_progress=record_progress,
            )
            if result.status != "Succeeded":
                self._fail(deployment, record_progress)
                return
        else:
            self._add_skipped_step(deployment, "Stop old container", record_progress)
            self._add_skipped_step(deployment, "Remove old container", record_progress)

        result = await self._execute_operation(
            deployment,
            "Run new container",
            "container.run",
            self._container_run_spec(service_environment, runtime_image),
            record_progress=record_progress,
        )
        if result.status != "Succeeded":
            self._fail(deployment, record_progress)
            return

        for network_name in network_names[1:]:
            result = await self._execute_operation(
                deployment,
                f"Connect Docker network: {network_name}",
                "network.connect",
                self._network_connect_spec(network_name, deployment.container_name),
                record_progress=record_progress,
            )
            if result.status != "Succeeded":
                self._fail(deployment, record_progress)
                return

        result = await self._execute_operation(
            deployment,
            "Verify container running",
            "container.verifyRunning",
            self._verify_running_spec(deployment),
            record_progress=record_progress,
        )
        if result.status != "Succeeded" or not result.details.get("running", True):
            self._fail(deployment, record_progress)
            return

        if service.health_check_port > 0:
            result = await self._execute_operation(
                deployment,
                "HTTP health check",
                "health.httpCheck",
                self._health_check_spec(deployment, service),
                timeout_seconds=(
                    service.health_check_timeout_seconds * service.health_check_retries
                    + service.health_check_interval_seconds * max(service.health_check_retries - 1, 0)
                ),
                record_progress=record_progress,
            )
            deployment.status = "Succeeded" if result.status == "Succeeded" else "Failed"
        else:
            self._add_skipped_step(deployment, "HTTP health check", record_progress)
            deployment.status = "Succeeded"
        if record_progress:
            record_progress(deployment)

    async def _execute_operation(
        self,
        deployment: Deployment,
        name: str,
        operation_type: str,
        spec: dict,
        stored_spec: dict | None = None,
        timeout_seconds: int = 30,
        record_progress: Callable[[Deployment], None] | None = None,
    ):
        completed = next(
            (
                item
                for item in reversed(deployment.steps)
                if item.name == name and item.status == "Succeeded"
            ),
            None,
        )
        if completed is not None:
            return SimpleNamespace(
                operationId=completed.operation_id,
                deploymentId=deployment.id,
                stepId=completed.id,
                agentId=deployment.target_agent_id,
                status="Succeeded",
                code=completed.result_code,
                message=completed.result_message,
                details=dict(completed.result_details or {}),
            )
        step = next(
            (
                item
                for item in reversed(deployment.steps)
                if item.name == name and item.status == "Running"
            ),
            None,
        )
        if step is None:
            step = DeploymentStep(
                id=str(uuid.uuid4()),
                deployment_id=deployment.id,
                name=name,
                status="Running",
                operation_id=str(uuid.uuid4()),
                operation_type=operation_type,
                operation_spec=stored_spec if stored_spec is not None else spec,
                started_at=utcnow(),
            )
            deployment.steps.append(step)
            if record_progress:
                record_progress(deployment)
        result = await self.executor.execute(
            agent_id=deployment.target_agent_id,
            operation_id=step.operation_id,
            deployment_id=deployment.id,
            step_id=step.id,
            step_name=name,
            operation_type=operation_type,
            spec=spec,
            timeout_seconds=timeout_seconds,
        )
        self._finish_step_from_runtime_result(step, result)
        if record_progress:
            record_progress(deployment)
        await self._ack_result(result)
        return result

    def _finish_step_from_runtime_result(self, step: DeploymentStep, result) -> None:
        step.status = result.status
        step.result_code = result.code
        step.result_message = result.message
        step.result_details = dict(result.details or {})
        step.stdout = result.message if result.status == "Succeeded" else ""
        step.stderr = result.message if result.status != "Succeeded" else ""
        step.exit_code = 0 if result.status == "Succeeded" else 1
        step.finished_at = utcnow()

    def _add_skipped_step(
        self,
        deployment: Deployment,
        name: str,
        record_progress: Callable[[Deployment], None] | None = None,
    ) -> None:
        now = utcnow()
        deployment.steps.append(
            DeploymentStep(
                id=str(uuid.uuid4()),
                deployment_id=deployment.id,
                name=name,
                status="Skipped",
                started_at=now,
                finished_at=now,
            )
        )
        if record_progress:
            record_progress(deployment)

    def _fail(
        self,
        deployment: Deployment,
        record_progress: Callable[[Deployment], None] | None = None,
    ) -> None:
        deployment.status = "Failed"
        if record_progress:
            record_progress(deployment)

    async def _ack_result(self, result) -> None:
        try:
            await self.executor.ack(result)
        except Exception:
            logger.exception(
                "failed to send runtime operation ack: operation_id=%s",
                getattr(result, "operationId", ""),
            )

    def _image_pull_spec(
        self,
        image: str,
        registry_auth: Mapping[str, str] | None = None,
    ) -> dict:
        spec = {"image": image}
        if registry_auth:
            spec["registryAuth"] = dict(registry_auth)
        return spec

    @staticmethod
    def _runtime_image_reference(deployment: Deployment) -> str:
        digest = str(deployment.image_digest or "").strip()
        if not digest.startswith("sha256:"):
            raise ValueError("deployment image digest is required")
        suffix = f":{deployment.image_tag}"
        if not deployment.resolved_image.endswith(suffix):
            raise ValueError("deployment image reference does not match its tag")
        repository = deployment.resolved_image[: -len(suffix)]
        return f"{repository}@{digest}"

    def _redact_operation_spec(self, spec: dict) -> dict:
        redacted = dict(spec)
        registry_auth = redacted.get("registryAuth")
        if isinstance(registry_auth, Mapping):
            redacted["registryAuth"] = {
                **dict(registry_auth),
                "password": "***",
            }
        return redacted

    def _network_ensure_spec(self, docker_name: str) -> dict:
        return {"name": docker_name, "driver": "bridge"}

    def _container_inspect_spec(self, deployment: Deployment) -> dict:
        return {"containerName": deployment.container_name}

    def _container_stop_spec(self, deployment: Deployment) -> dict:
        return {"containerName": deployment.container_name, "timeoutSeconds": 10}

    def _container_remove_spec(self, deployment: Deployment) -> dict:
        return {"containerName": deployment.container_name, "force": False}

    def _network_connect_spec(self, network_name: str, container_name: str) -> dict:
        return {"networkName": network_name, "containerName": container_name}

    def _verify_running_spec(self, deployment: Deployment) -> dict:
        return {"containerName": deployment.container_name}

    def _health_check_spec(self, deployment: Deployment, service: DockerService) -> dict:
        return {
            "containerName": deployment.container_name,
            "url": f"http://127.0.0.1:{int(service.health_check_port)}{service.health_check_path}",
            "timeoutSeconds": int(service.health_check_timeout_seconds),
            "intervalSeconds": int(service.health_check_interval_seconds),
            "retries": int(service.health_check_retries),
        }

    def _container_run_spec(
        self,
        service_environment: ServiceEnvironment,
        resolved_image: str,
    ) -> dict:
        network_names = [network.docker_name for network in service_environment.networks]
        return {
            "containerName": service_environment.container_name,
            "image": resolved_image,
            "detach": True,
            "restartPolicy": service_environment.restart_policy,
            "ports": [
                {
                    "hostPort": int(port["host_port"]),
                    "containerPort": int(port["container_port"]),
                    "protocol": "tcp",
                }
                for port in service_environment.ports
            ],
            "env": {
                str(variable["key"]): str(variable.get("value") or "")
                for variable in service_environment.env
            },
            "volumes": [self._parse_volume(volume) for volume in service_environment.volumes],
            "networks": network_names[:1],
            "resources": {
                "memoryLimitMb": int(service_environment.memory_limit_mb),
                "cpuLimit": float(service_environment.cpu_limit),
            },
        }

    def _parse_volume(self, value: str) -> dict:
        parts = value.split(":")
        source = parts[0]
        target = parts[1] if len(parts) > 1 else ""
        mode = parts[2] if len(parts) > 2 else "rw"
        return {"source": source, "target": target, "mode": mode or "rw"}
