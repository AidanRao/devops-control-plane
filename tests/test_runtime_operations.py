import unittest
import asyncio
import threading
from unittest.mock import patch


class RuntimeOperationSchemaTests(unittest.TestCase):
    def test_push_payload_accepts_operation_spec(self) -> None:
        from app.modules.agents.schemas import RuntimeOperationPushPayload

        payload = RuntimeOperationPushPayload.model_validate(
            {
                "protocolVersion": 1,
                "operationId": "op-1",
                "deploymentId": "dep-1",
                "stepId": "step-1",
                "stepName": "Run new container",
                "runtime": "docker",
                "type": "container.run",
                "timeoutSeconds": 30,
                "spec": {
                    "containerName": "billing-api",
                    "image": "registry.example.com/billing/api:20260628",
                    "detach": True,
                    "restartPolicy": "unless-stopped",
                    "ports": [],
                    "env": {},
                    "volumes": [],
                    "networks": [],
                    "resources": {"memoryLimitMb": 0, "cpuLimit": 0},
                },
                "requestedAt": 1780000000000,
            }
        )

        self.assertEqual(payload.protocolVersion, 1)
        self.assertEqual(payload.type, "container.run")
        self.assertEqual(payload.spec["containerName"], "billing-api")

    def test_result_payload_requires_structured_result_fields(self) -> None:
        from app.modules.agents.schemas import RuntimeOperationResultPayload

        payload = RuntimeOperationResultPayload.model_validate(
            {
                "operationId": "op-1",
                "deploymentId": "dep-1",
                "stepId": "step-1",
                "agentId": "agent-1",
                "status": "Failed",
                "code": "CONTAINER_RUN_FAILED",
                "message": "container create failed",
                "details": {"dockerError": "name is already in use"},
                "startedAt": 1780000000100,
                "finishedAt": 1780000000200,
                "sentAt": 1780000000210,
            }
        )

        self.assertEqual(payload.operationId, "op-1")
        self.assertEqual(payload.status, "Failed")
        self.assertEqual(payload.details["dockerError"], "name is already in use")


class FakeWebSocketManager:
    def __init__(self) -> None:
        self.events: list[tuple[str, str, dict]] = []

    async def send_event(self, agent_id: str, event: str, payload: dict) -> None:
        self.events.append((agent_id, event, payload))


class RuntimeOperationServiceTests(unittest.IsolatedAsyncioTestCase):
    async def test_execute_sends_push_and_returns_matching_result(self) -> None:
        from app.modules.agents.schemas import RuntimeOperationResultPayload
        from app.modules.agents.runtime_operations import RuntimeOperationService

        manager = FakeWebSocketManager()
        service = RuntimeOperationService(manager=manager, now_ms=lambda: 1780000000000)

        async def finish_operation() -> None:
            await asyncio.sleep(0)
            await service.handle_result(
                RuntimeOperationResultPayload(
                    operationId="op-1",
                    deploymentId="dep-1",
                    stepId="step-1",
                    agentId="agent-1",
                    status="Succeeded",
                    code="OK",
                    message="",
                    details={"imageId": "sha256:abc"},
                    startedAt=1780000000100,
                    finishedAt=1780000000200,
                    sentAt=1780000000210,
                )
            )

        waiter = asyncio.create_task(
            service.execute(
                agent_id="agent-1",
                operation_id="op-1",
                deployment_id="dep-1",
                step_id="step-1",
                step_name="Pull image",
                operation_type="image.pull",
                spec={"image": "registry.example.com/billing/api:20260628"},
                timeout_seconds=30,
            )
        )
        finisher = asyncio.create_task(finish_operation())
        result = await waiter
        await finisher

        self.assertEqual(result.status, "Succeeded")
        self.assertEqual(result.code, "OK")
        self.assertEqual(manager.events[0][0], "agent-1")
        self.assertEqual(manager.events[0][1], "runtime.operation.push")
        self.assertEqual(manager.events[0][2]["type"], "image.pull")
        self.assertEqual(len(manager.events), 1)

        await service.ack(result)

        self.assertEqual(manager.events[-1][1], "runtime.operation.ack")

    async def test_execute_returns_timeout_when_agent_never_finishes(self) -> None:
        from app.modules.agents.runtime_operations import RuntimeOperationService

        manager = FakeWebSocketManager()
        service = RuntimeOperationService(manager=manager, now_ms=lambda: 1780000000000)

        result = await service.execute(
            agent_id="agent-1",
            operation_id="op-timeout",
            deployment_id="dep-1",
            step_id="step-1",
            step_name="Pull image",
            operation_type="image.pull",
            spec={"image": "registry.example.com/billing/api:20260628"},
            timeout_seconds=0,
        )

        self.assertEqual(result.status, "TimedOut")
        self.assertEqual(result.code, "OPERATION_TIMEOUT")
        self.assertEqual(manager.events[0][1], "runtime.operation.push")

    async def test_ws_runtime_result_handler_resolves_pending_operation(self) -> None:
        from app.modules.agents.schemas import RuntimeOperationResultPayload
        from app.modules.agents.runtime_operations import RuntimeOperationService
        import app.modules.agents.websocket as routes

        manager = FakeWebSocketManager()
        service = RuntimeOperationService(manager=manager, now_ms=lambda: 1780000000000)
        original_service = getattr(routes, "runtime_operation_service", None)
        routes.runtime_operation_service = service
        try:
            waiter = asyncio.create_task(
                service.execute(
                    agent_id="agent-1",
                    operation_id="op-1",
                    deployment_id="dep-1",
                    step_id="step-1",
                    step_name="Pull image",
                    operation_type="image.pull",
                    spec={"image": "registry.example.com/billing/api:20260628"},
                    timeout_seconds=30,
                )
            )
            await asyncio.sleep(0)
            await routes._handle_incoming_event(
                "agent-1",
                {
                    "type": "event",
                    "event": "runtime.operation.result",
                    "payload": RuntimeOperationResultPayload(
                        operationId="op-1",
                        deploymentId="dep-1",
                        stepId="step-1",
                        agentId="agent-1",
                        status="Succeeded",
                        code="OK",
                        message="",
                        details={},
                        startedAt=1780000000100,
                        finishedAt=1780000000200,
                        sentAt=1780000000210,
                    ).model_dump(),
                },
            )
            result = await waiter
            await service.ack(result)
        finally:
            if original_service is None:
                delattr(routes, "runtime_operation_service")
            else:
                routes.runtime_operation_service = original_service

        self.assertEqual(result.status, "Succeeded")
        self.assertEqual(manager.events[-1][1], "runtime.operation.ack")


class AgentWebSocketResultTests(unittest.IsolatedAsyncioTestCase):
    async def test_durable_result_write_does_not_block_the_event_loop(self) -> None:
        import app.modules.agents.websocket as routes
        import app.modules.agents.commands as command_routes

        write_started = threading.Event()
        release_write = threading.Event()
        acknowledgements = []

        class BlockingDurableStore:
            def __init__(self, _session_factory) -> None:
                pass

            def append_command_chunk(self, _command_id, _payload) -> bool:
                write_started.set()
                release_write.wait(timeout=1)
                return True

        async def record_ack(device_id: str, message: dict) -> None:
            acknowledgements.append((device_id, message))

        payload = {
            "type": "event",
            "event": "result.chunk",
            "payload": {
                "task_uuid": "command-1",
                "correlationId": "command-1",
                "agentId": "agent-1",
                "seq": 1,
                "stdoutChunk": "build output",
                "stderrChunk": "",
                "exitCode": 0,
                "isFinal": True,
            },
        }

        with (
            patch.object(command_routes, "DurableAgentCommandStore", BlockingDurableStore),
            patch.object(routes.manager, "send_json", record_ack),
            patch.object(
                routes,
                "update_result",
                side_effect=AssertionError("durable output must not be duplicated"),
            ),
        ):
            handler = asyncio.create_task(
                routes._handle_incoming_event("agent-1", payload)
            )
            for _ in range(50):
                if write_started.is_set():
                    break
                await asyncio.sleep(0.002)

            self.assertTrue(write_started.is_set())
            # This coroutine can only resume here while the database write is
            # pending when that synchronous write runs outside the event loop.
            await asyncio.sleep(0)
            self.assertFalse(handler.done())
            release_write.set()
            await handler

        self.assertEqual(acknowledgements[0][0], "agent-1")
        self.assertEqual(acknowledgements[0][1]["event"], "result.ack")
