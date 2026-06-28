from __future__ import annotations

import asyncio
import time
from typing import Callable, Dict, Optional

from ..schemas.ws import (
    RuntimeOperationAcceptedPayload,
    RuntimeOperationAckPayload,
    RuntimeOperationProgressPayload,
    RuntimeOperationPushPayload,
    RuntimeOperationResultPayload,
)


class RuntimeOperationService:
    def __init__(
        self,
        manager=None,
        now_ms: Callable[[], int] | None = None,
    ) -> None:
        self.manager = manager
        self.now_ms = now_ms or (lambda: int(time.time() * 1000))
        self._pending: Dict[str, asyncio.Future[RuntimeOperationResultPayload]] = {}
        self._accepted: Dict[str, RuntimeOperationAcceptedPayload] = {}
        self._progress: Dict[str, RuntimeOperationProgressPayload] = {}

    async def execute(
        self,
        *,
        agent_id: str,
        operation_id: str,
        deployment_id: str,
        step_id: str,
        step_name: str,
        operation_type: str,
        spec: dict,
        timeout_seconds: int,
    ) -> RuntimeOperationResultPayload:
        payload = RuntimeOperationPushPayload(
            protocolVersion=1,
            operationId=operation_id,
            deploymentId=deployment_id,
            stepId=step_id,
            stepName=step_name,
            runtime="docker",
            type=operation_type,
            timeoutSeconds=timeout_seconds,
            spec=spec,
            requestedAt=self.now_ms(),
        )
        loop = asyncio.get_running_loop()
        future: asyncio.Future[RuntimeOperationResultPayload] = loop.create_future()
        self._pending[operation_id] = future
        await self._manager().send_event(agent_id, "runtime.operation.push", payload.model_dump())
        try:
            result = await asyncio.wait_for(future, timeout=max(timeout_seconds, 0.001))
            return result
        except asyncio.TimeoutError:
            return RuntimeOperationResultPayload(
                operationId=operation_id,
                deploymentId=deployment_id,
                stepId=step_id,
                agentId=agent_id,
                status="TimedOut",
                code="OPERATION_TIMEOUT",
                message=f"runtime operation timed out after {timeout_seconds} seconds",
                details={},
                startedAt=self.now_ms(),
                finishedAt=self.now_ms(),
                sentAt=self.now_ms(),
            )
        finally:
            self._pending.pop(operation_id, None)
            self._accepted.pop(operation_id, None)
            self._progress.pop(operation_id, None)

    async def handle_accepted(self, payload: RuntimeOperationAcceptedPayload) -> None:
        self._accepted[payload.operationId] = payload

    async def handle_progress(self, payload: RuntimeOperationProgressPayload) -> None:
        self._progress[payload.operationId] = payload

    async def handle_result(self, payload: RuntimeOperationResultPayload) -> None:
        future = self._pending.get(payload.operationId)
        if future is not None and not future.done():
            future.set_result(payload)

    def latest_progress(self, operation_id: str) -> Optional[RuntimeOperationProgressPayload]:
        return self._progress.get(operation_id)

    async def ack(self, payload: RuntimeOperationResultPayload) -> None:
        ack = RuntimeOperationAckPayload(
            operationId=payload.operationId,
            deploymentId=payload.deploymentId,
            stepId=payload.stepId,
            agentId=payload.agentId,
            receivedAt=self.now_ms(),
        )
        await self._manager().send_event(payload.agentId, "runtime.operation.ack", ack.model_dump())

    def _manager(self):
        if self.manager is not None:
            return self.manager
        from ..ws.manager import manager

        return manager


runtime_operation_service = RuntimeOperationService()
