from __future__ import annotations

import asyncio
import time
from datetime import datetime, timezone
from typing import Callable, Dict, Optional

from .schemas import (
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
        command_store=None,
        now_ms: Callable[[], int] | None = None,
    ) -> None:
        self.manager = manager
        self.command_store = command_store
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
        if self.command_store is not None:
            task_id = self.command_store.task_id_for_resource(deployment_id)
            self.command_store.enqueue(
                command_id=operation_id,
                task_id=task_id,
                agent_id=agent_id,
                operation=operation_type,
                event="runtime.operation.push",
                payload=payload.model_dump(),
                timeout_seconds=timeout_seconds,
            )
            row = await self.command_store.wait(operation_id, timeout_seconds)
            result = dict(row.get("result") or {})
            self.command_store.finish_ad_hoc_task(
                task_id,
                row.get("status") == "Succeeded",
                result,
            )
            if row.get("status") == "TimedOut":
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
            return RuntimeOperationResultPayload.model_validate(result)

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
        if self.command_store is not None:
            await asyncio.to_thread(
                self.command_store.mark_accepted,
                payload.operationId,
            )
            return
        self._accepted[payload.operationId] = payload

    async def handle_progress(self, payload: RuntimeOperationProgressPayload) -> None:
        if self.command_store is not None:
            await asyncio.to_thread(
                self.command_store.record_progress,
                payload.operationId,
                payload.model_dump(),
            )
            return
        self._progress[payload.operationId] = payload

    async def handle_result(self, payload: RuntimeOperationResultPayload) -> None:
        if self.command_store is not None:
            await asyncio.to_thread(
                self.command_store.record_result,
                payload.operationId,
                payload.model_dump(),
            )
            return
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
        from .connection_manager import manager

        return manager
