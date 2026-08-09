from __future__ import annotations

import asyncio
import base64
import json
from dataclasses import dataclass
from datetime import timedelta
from types import SimpleNamespace

import pytest
from sqlalchemy import create_engine, func, select, update
from sqlalchemy.orm import sessionmaker

from app.infrastructure.database.base import metadata
from app.infrastructure.database import model_registry as _model_registry
from app.modules.agents.commands import AgentCommandStore
from app.modules.agents.models import agent_commands
from app.modules.image_builds.workflow import ImageBuildWorkflowHandler
from app.modules.workflows.activities import AgentActivityLauncher
from app.modules.workflows.dispatcher import WorkflowOutboxDispatcher
from app.modules.workflows.domain import (
    ActivityNode,
    CompleteNode,
    FailNode,
    FailureCategory,
    NodeExecutionContext,
    NodeStatus,
    RetryPolicy,
    StartChildWorkflow,
    WaitExternal,
    WaitNode,
    WorkflowFailure,
    WorkflowGraph,
    WorkflowOutcome,
    WorkflowStatus,
)
from app.modules.workflows.engine import WorkflowEngine
from app.modules.workflows.models import (
    workflow_dispatch_outbox,
    workflow_node_attempts,
)
from app.modules.workflows.registry import WorkflowRegistry
from app.modules.workflows.repository import (
    PostgresWorkflowRepository,
    WorkflowClaimLostError,
    WorkflowConflictError,
)
from app.modules.workflows.service import WorkflowLauncher
from app.bootstrap.workflow_resources import PostgresWorkflowResourceLinker
from app.modules.deliveries.domain import ImageDeliverySource
from app.modules.deliveries.repository import DeliveryRepository
from app.modules.deliveries.workflow import (
    DeliveryWorkflowDefinition,
    DeliveryWorkflowHandler,
)
from app.modules.workflows.state_machine import (
    InvalidStateTransition,
    ensure_node_transition,
    ensure_workflow_transition,
)
from app.shared.utils import utcnow
from app.shared.transaction_context import transaction_scope


@dataclass
class Definition:
    type: str = "test"
    version: int = 1
    retry_policy: RetryPolicy = RetryPolicy(max_attempts=3, initial_delay_seconds=0)

    def build_graph(self, workflow_input):
        return WorkflowGraph(
            (
                ActivityNode(key="first", handler="test.step", retry_policy=self.retry_policy),
                ActivityNode(
                    key="second",
                    handler="test.step",
                    dependencies=("first",),
                    retry_policy=self.retry_policy,
                ),
            )
        )

    def aggregate(self, workflow_input, node_outputs):
        return WorkflowOutcome(code="TEST_SUCCEEDED", output=node_outputs["second"])


class CompletingHandler:
    async def execute(self, context: NodeExecutionContext):
        return CompleteNode({"node": context.node_key})


@pytest.fixture
def workflow_components():
    engine = create_engine("sqlite+pysqlite:///:memory:", future=True)
    metadata.create_all(engine)
    sessions = sessionmaker(bind=engine, future=True)
    repository = PostgresWorkflowRepository(sessions, log_max_chars=10)
    registry = WorkflowRegistry()
    registry.register_definition(Definition())
    registry.register_handler("test.step", CompletingHandler())
    launcher = WorkflowLauncher(repository, registry)
    yield sessions, repository, registry, launcher, WorkflowEngine(repository, registry, launcher)
    engine.dispose()


def test_state_machine_rejects_illegal_terminal_transitions():
    ensure_workflow_transition(WorkflowStatus.QUEUED, WorkflowStatus.RUNNING)
    ensure_node_transition(NodeStatus.RUNNING, NodeStatus.WAITING_EXTERNAL)
    with pytest.raises(InvalidStateTransition):
        ensure_workflow_transition(WorkflowStatus.SUCCEEDED, WorkflowStatus.RUNNING)
    with pytest.raises(InvalidStateTransition):
        ensure_node_transition(NodeStatus.SUCCEEDED, NodeStatus.READY)


def test_graph_rejects_dependency_cycles():
    with pytest.raises(ValueError, match="dependency cycle"):
        WorkflowGraph(
            (
                ActivityNode(key="first", handler="test.step", dependencies=("second",)),
                ActivityNode(key="second", handler="test.step", dependencies=("first",)),
            )
        )


def test_nested_transaction_scopes_reuse_the_outer_session(workflow_components):
    sessions, _repository, _registry, _launcher, _engine = workflow_components

    with transaction_scope(sessions) as outer:
        with transaction_scope(sessions) as inner:
            assert inner is outer


def test_launcher_is_idempotent_and_persists_graph_and_outbox(workflow_components):
    sessions, repository, _registry, launcher, _engine = workflow_components
    first = launcher.start(
        workflow_type="test",
        workflow_input={"value": 1},
        resource_type="thing",
        resource_id="thing-1",
        idempotency_key="request-1",
    )
    duplicate = launcher.start(
        workflow_type="test",
        workflow_input={"value": 1},
        resource_type="thing",
        resource_id="thing-1",
        idempotency_key="request-1",
    )

    assert duplicate.id == first.id
    assert [node.node_key for node in repository.list_nodes(first.id)] == ["first", "second"]
    with sessions() as session:
        events = session.execute(select(workflow_dispatch_outbox)).mappings().all()
    assert len(events) == 1
    assert events[0]["workflow_run_id"] == first.id


def test_business_resource_workflow_and_outbox_share_one_transaction(
    workflow_components,
):
    sessions, repository, registry, _launcher, _engine = workflow_components
    launcher = WorkflowLauncher(
        repository,
        registry,
        PostgresWorkflowResourceLinker(sessions),
    )
    deliveries = DeliveryRepository(sessions)

    with pytest.raises(RuntimeError, match="rollback"):
        with launcher.unit_of_work():
            delivery, _ = deliveries.create(
                project_id="project-1",
                service_id="service-1",
                trigger_id="atomic-1",
                source=ImageDeliverySource(
                    repository_id="repository-1",
                    repository="registry.example/api",
                    tag="latest",
                    digest="sha256:" + ("a" * 64),
                ),
                trigger_payload={},
                environment_names=["production"],
            )
            launcher.start(
                workflow_type="test",
                workflow_input={},
                resource_type="delivery-run",
                resource_id=delivery.id,
            )
            raise RuntimeError("rollback")

    assert deliveries.find_by_trigger("atomic-1", "service-1") is None
    with sessions() as session:
        assert session.scalar(select(workflow_dispatch_outbox.c.id)) is None


def test_tick_advances_only_one_node_and_settles_on_followup_tick(workflow_components):
    _sessions, repository, _registry, launcher, engine = workflow_components
    run = launcher.start(
        workflow_type="test",
        workflow_input={},
        resource_type="thing",
        resource_id="thing-1",
    )

    asyncio.run(engine.tick(run.id))
    assert [node.status for node in repository.list_nodes(run.id)] == [
        NodeStatus.SUCCEEDED,
        NodeStatus.BLOCKED,
    ]
    asyncio.run(engine.tick(run.id))
    asyncio.run(engine.tick(run.id))

    finished = repository.get(run.id)
    assert finished is not None
    assert finished.status == WorkflowStatus.SUCCEEDED
    assert finished.output["code"] == "TEST_SUCCEEDED"


def test_parallel_ready_nodes_create_an_additional_wakeup(workflow_components):
    sessions, repository, registry, launcher, engine = workflow_components

    @dataclass
    class ParallelDefinition:
        type: str = "parallel"
        version: int = 1

        def build_graph(self, workflow_input):
            return WorkflowGraph(
                (
                    ActivityNode(key="first", handler="test.step"),
                    ActivityNode(key="second", handler="test.step"),
                )
            )

        def aggregate(self, workflow_input, node_outputs):
            return WorkflowOutcome(code="PARALLEL_SUCCEEDED")

    registry.register_definition(ParallelDefinition())
    run = launcher.start(
        workflow_type="parallel",
        workflow_input={},
        resource_type="thing",
        resource_id="parallel-1",
    )

    asyncio.run(engine.tick(run.id))

    with sessions() as session:
        wakeups = session.scalar(
            select(func.count())
            .select_from(workflow_dispatch_outbox)
            .where(workflow_dispatch_outbox.c.workflow_run_id == run.id)
        )
    assert wakeups == 3


def test_expired_running_attempt_is_retried(workflow_components):
    sessions, repository, _registry, launcher, engine = workflow_components
    run = launcher.start(
        workflow_type="test",
        workflow_input={},
        resource_type="thing",
        resource_id="lease-1",
    )
    _run, node, attempt = repository.start_next_node(run.id)
    with sessions.begin() as session:
        session.execute(
            update(workflow_node_attempts)
            .where(workflow_node_attempts.c.id == attempt.id)
            .values(lease_expires_at=utcnow() - timedelta(seconds=1))
        )

    assert repository.expire_stale_attempts() == 1
    expired = repository.get_attempt(attempt.id)
    waiting = repository.get_node(node.id)
    assert expired is not None
    assert expired.status.value == "TimedOut"
    assert expired.error_code == "WORKFLOW_ATTEMPT_LEASE_EXPIRED"
    assert waiting is not None
    assert waiting.status == NodeStatus.WAITING_RETRY

    asyncio.run(engine.tick(run.id))
    assert repository.get_node(node.id).status == NodeStatus.SUCCEEDED


def test_lost_claim_rolls_back_handler_side_effects(workflow_components):
    sessions, repository, _registry, launcher, _engine = workflow_components
    run = launcher.start(
        workflow_type="test",
        workflow_input={},
        resource_type="thing",
        resource_id="lease-rollback-1",
    )
    _run, node, attempt = repository.start_next_node(run.id)
    with sessions.begin() as session:
        session.execute(
            update(workflow_node_attempts)
            .where(workflow_node_attempts.c.id == attempt.id)
            .values(lease_expires_at=utcnow() - timedelta(seconds=1))
        )
    assert repository.expire_stale_attempts() == 1

    with pytest.raises(WorkflowClaimLostError):
        with launcher.unit_of_work():
            repository.add_dynamic_node(
                run_id=run.id,
                node_key="must-roll-back",
                node_kind="Activity",
                handler="test.step",
                dependencies=[],
                node_input={},
            )
            repository.complete_node(node.id, attempt.id, {})

    assert "must-roll-back" not in {
        item.node_key for item in repository.list_nodes(run.id)
    }


def test_transient_failure_creates_new_attempt_but_waiting_does_not(workflow_components):
    _sessions, repository, registry, launcher, engine = workflow_components

    class RetryThenWait:
        calls = 0

        async def execute(self, context):
            self.calls += 1
            if self.calls == 1:
                return FailNode(
                    WorkflowFailure(
                        code="NETWORK_TIMEOUT",
                        category=FailureCategory.TRANSIENT,
                        message="retry me",
                        retryable=True,
                    )
                )
            if self.calls == 2:
                return WaitNode("lease busy", utcnow())
            return CompleteNode({})

    registry._handlers["test.step"] = RetryThenWait()
    run = launcher.start(
        workflow_type="test", workflow_input={}, resource_type="thing", resource_id="1"
    )
    asyncio.run(engine.tick(run.id))
    node = repository.list_nodes(run.id)[0]
    assert node.status == NodeStatus.WAITING_RETRY
    assert len(repository.list_attempts(node.id)) == 1

    asyncio.run(engine.tick(run.id))
    node = repository.list_nodes(run.id)[0]
    assert node.current_attempt == 1
    assert len(repository.list_attempts(node.id)) == 1

    asyncio.run(engine.tick(run.id))
    node = repository.list_nodes(run.id)[0]
    assert node.status == NodeStatus.SUCCEEDED
    assert [item.attempt for item in repository.list_attempts(node.id)] == [1, 2]


def test_terminal_node_failure_enqueues_settlement_tick(workflow_components):
    sessions, repository, registry, launcher, engine = workflow_components

    class PermanentFailure:
        async def execute(self, _context):
            return FailNode(
                WorkflowFailure(
                    code="INVALID_CONFIGURATION",
                    category=FailureCategory.PERMANENT,
                    message="configuration is invalid",
                )
            )

    registry._handlers["test.step"] = PermanentFailure()
    run = launcher.start(
        workflow_type="test", workflow_input={}, resource_type="thing", resource_id="1"
    )
    asyncio.run(engine.tick(run.id))

    with sessions() as session:
        wakeups = session.execute(
            select(workflow_dispatch_outbox).where(
                workflow_dispatch_outbox.c.workflow_run_id == run.id
            )
        ).mappings().all()
    assert len(wakeups) == 2

    asyncio.run(engine.tick(run.id))
    failed = repository.get(run.id)
    assert failed is not None
    assert failed.status == WorkflowStatus.FAILED
    assert failed.error_code == "INVALID_CONFIGURATION"


def test_external_agent_result_completes_attempt_once_and_wakes_workflow(workflow_components):
    sessions, repository, registry, launcher, engine = workflow_components
    store = AgentCommandStore(sessions)

    class ExternalHandler:
        async def execute(self, context):
            store.enqueue(
                command_id=f"command:{context.node_run_id}",
                agent_id="agent-1",
                operation="shell.command",
                event="command.push",
                payload={"commandId": f"command:{context.node_run_id}"},
                timeout_seconds=30,
            )
            return WaitExternal(f"command:{context.node_run_id}")

    registry._handlers["test.step"] = ExternalHandler()
    run = launcher.start(
        workflow_type="test", workflow_input={}, resource_type="thing", resource_id="1"
    )
    asyncio.run(engine.tick(run.id))
    node = repository.list_nodes(run.id)[0]
    attempt = repository.list_attempts(node.id)[0]
    assert node.status == NodeStatus.WAITING_EXTERNAL

    store.record_result(f"command:{node.id}", {"status": "Succeeded", "digest": "sha256:abc"})
    store.record_result(f"command:{node.id}", {"status": "Failed"})

    node = repository.get_node(node.id)
    assert node is not None
    assert node.status == NodeStatus.SUCCEEDED
    assert node.output["digest"] == "sha256:abc"
    assert repository.list_attempts(node.id)[0].status.value == "Succeeded"


def test_agent_timeout_and_workflow_failure_roll_back_together(
    workflow_components,
    monkeypatch,
):
    sessions, repository, _registry, launcher, _engine = workflow_components
    store = AgentCommandStore(sessions)
    run = launcher.start(
        workflow_type="test",
        workflow_input={},
        resource_type="thing",
        resource_id="timeout-1",
    )
    _run, node, attempt = repository.start_next_node(run.id)
    stream_id = store.enqueue(
        command_id="timeout-command",
        agent_id="agent-1",
        operation="shell.command",
        event="command.push",
        payload={},
        timeout_seconds=30,
        workflow_node_attempt_id=attempt.id,
        log_stream_id=attempt.log_stream_id,
    )
    repository.wait_external(node.id, attempt.id, "timeout-command", stream_id)
    with sessions.begin() as session:
        session.execute(
            update(agent_commands)
            .where(agent_commands.c.id == "timeout-command")
            .values(deadline=utcnow() - timedelta(seconds=1))
        )

    def fail_transition(*_args, **_kwargs):
        raise RuntimeError("transition failed")

    monkeypatch.setattr(
        store.workflow_repository,
        "fail_external_attempt",
        fail_transition,
    )
    with pytest.raises(RuntimeError, match="transition failed"):
        store.reconcile_stale_commands()
    assert store.get("timeout-command")["status"] == "Pending"

    assert AgentCommandStore(sessions).reconcile_stale_commands() == 1
    assert store.get("timeout-command")["status"] == "TimedOut"
    assert repository.get_node(node.id).status == NodeStatus.WAITING_RETRY


def test_agent_activity_dispatch_is_nonblocking_and_payload_is_encrypted(
    workflow_components,
):
    sessions, repository, registry, launcher, engine = workflow_components
    key = base64.b64encode(b"k" * 32).decode("ascii")
    store = AgentCommandStore(sessions, payload_encryption_key=key)
    activities = AgentActivityLauncher(store)

    class ExternalHandler:
        async def execute(self, context):
            return activities.start_shell(
                context,
                agent_id="agent-1",
                command="printf %s super-secret",
                display_command="run redacted command",
                timeout_seconds=30,
            )

    registry._handlers["test.step"] = ExternalHandler()
    run = launcher.start(
        workflow_type="test",
        workflow_input={},
        resource_type="thing",
        resource_id="1",
    )

    asyncio.run(engine.tick(run.id))

    node = repository.list_nodes(run.id)[0]
    assert node.status == NodeStatus.WAITING_EXTERNAL
    with sessions() as session:
        command = session.execute(select(agent_commands)).mappings().one()
    assert command["payload"]["displayCommand"] == "run redacted command"
    assert "super-secret" not in str(command["payload"])
    assert "super-secret" not in str(command["encrypted_payload"])

    claimed = store.claim_pending("agent-1")
    assert claimed[0]["payload"]["command"] == "printf %s super-secret"
    assert "encrypted_payload" not in claimed[0]


def test_agent_activity_projects_digest_across_chunks_before_log_truncation(
    workflow_components,
):
    sessions, repository, registry, launcher, engine = workflow_components
    store = AgentCommandStore(sessions)
    activities = AgentActivityLauncher(store)

    class DigestHandler:
        async def execute(self, context):
            return activities.start_shell(
                context,
                agent_id="agent-1",
                command="inspect image digest",
                display_command="inspect image digest",
                timeout_seconds=30,
                output_projection={
                    "type": "sha256_digest",
                    "field": "image_digest",
                },
            )

    registry._handlers["test.step"] = DigestHandler()
    run = launcher.start(
        workflow_type="test",
        workflow_input={},
        resource_type="thing",
        resource_id="1",
    )
    asyncio.run(engine.tick(run.id))

    node = repository.list_nodes(run.id)[0]
    attempt = repository.list_attempts(node.id)[0]
    command_id = AgentActivityLauncher.execution_id(
        NodeExecutionContext(
            workflow_run_id=run.id,
            node_run_id=node.id,
            attempt_id=attempt.id,
            node_key=node.node_key,
            workflow_input={},
            node_input={},
            dependency_outputs={},
        )
    )
    digest = "sha256:" + ("a" * 64)
    assert store.append_command_chunk(
        command_id,
        {"seq": 1, "stdoutChunk": digest[:35], "isFinal": False},
    )
    assert store.append_command_chunk(
        command_id,
        {
            "seq": 2,
            "stdoutChunk": digest[35:] + "\n",
            "isFinal": True,
            "exitCode": 0,
        },
    )

    completed = repository.get_node(node.id)
    assert completed is not None
    assert completed.status == NodeStatus.SUCCEEDED
    assert completed.output["image_digest"] == digest
    assert "_projectionBuffer" not in completed.output
    command = store.get(command_id)
    assert command is not None
    assert command["result"]["image_digest"] == digest
    assert "_projectionBuffer" not in command["result"]


def test_image_build_complete_consumes_structured_digest_not_stdout():
    digest = "sha256:" + ("b" * 64)
    build = SimpleNamespace(
        id="build-1",
        agent_id="agent-1",
        resolved_image="registry.example/app:1",
        image_tag="1",
        image_digest="",
        image_repository_id="repository-1",
    )

    class Repository:
        saved = None

        def save_build(self, value):
            self.saved = value

    repository = Repository()
    service = SimpleNamespace(
        get_build=lambda build_id: build if build_id == build.id else None,
        repository=repository,
    )
    handler = ImageBuildWorkflowHandler(service, activities=None)
    context = NodeExecutionContext(
        workflow_run_id="workflow-1",
        node_run_id="node-1",
        attempt_id="attempt-1",
        node_key="complete",
        workflow_input={"build_id": build.id},
        node_input={},
        dependency_outputs={
            "resolve_image_digest": {
                "image_digest": digest,
                "stdout": "this field must not be parsed",
            }
        },
    )

    decision = asyncio.run(handler.execute(context))

    assert isinstance(decision, CompleteNode)
    assert decision.output["image_digest"] == digest
    assert build.image_digest == digest
    assert repository.saved is build


def test_agent_failure_codes_classify_infrastructure_only_as_retryable():
    assert AgentCommandStore._is_retryable_failure("Failed", "AGENT_OFFLINE")
    assert AgentCommandStore._is_retryable_failure(
        "Failed", "REGISTRY_UNAVAILABLE_TEMPORARILY"
    )
    assert not AgentCommandStore._is_retryable_failure(
        "Failed", "REGISTRY_AUTHENTICATION_FAILED"
    )
    assert not AgentCommandStore._is_retryable_failure(
        "Failed", "INVALID_CONFIGURATION"
    )


def test_log_cursor_deduplicates_producer_sequence_and_reports_truncation(workflow_components):
    _sessions, repository, _registry, launcher, _engine = workflow_components
    run = launcher.start(
        workflow_type="test", workflow_input={}, resource_type="thing", resource_id="1"
    )
    _run, _node, attempt = repository.start_next_node(run.id)
    stream_id = attempt.log_stream_id
    assert stream_id

    assert repository.append_log_event(stream_id, producer_seq=1, channel="stdout", data="123456")
    assert repository.append_log_event(stream_id, producer_seq=1, channel="stdout", data="duplicate")
    assert repository.append_log_event(stream_id, producer_seq=2, channel="stderr", data="abcdef")
    result = repository.read_log_events(stream_id, after_cursor=-1, limit=10)

    assert result is not None
    assert [item["producer_seq"] for item in result["items"]] == [2]
    assert result["truncated_before_cursor"] == 0
    assert result["reset_required"] is True


def test_duplicate_command_chunk_does_not_abort_outer_transaction(workflow_components):
    sessions, _repository, _registry, _launcher, _engine = workflow_components
    store = AgentCommandStore(sessions)
    store.enqueue(
        command_id="deduplicated-command",
        agent_id="agent-1",
        operation="shell.command",
        event="command.push",
        payload={},
        timeout_seconds=30,
    )

    assert store.append_command_chunk(
        "deduplicated-command", {"seq": 1, "stdoutChunk": "first"}
    )
    assert store.append_command_chunk(
        "deduplicated-command", {"seq": 1, "stdoutChunk": "duplicate"}
    )
    assert store.append_command_chunk(
        "deduplicated-command", {"seq": 2, "stdoutChunk": "second"}
    )

    output = store.get_command_output("deduplicated-command")
    assert output is not None
    assert "".join(item["stdout"] for item in output["items"]) == "firstsecond"


def test_manual_retry_creates_new_run_relationship(workflow_components):
    _sessions, repository, _registry, launcher, _engine = workflow_components
    failed = launcher.start(
        workflow_type="test", workflow_input={}, resource_type="thing", resource_id="1"
    )
    repository.fail_run(failed.id, "FAILED", "boom")

    retried = launcher.retry(failed.id)

    assert retried.id != failed.id
    assert retried.retry_of_run_id == failed.id
    assert retried.root_run_id == failed.root_run_id
    with pytest.raises(WorkflowConflictError):
        launcher.retry(retried.id)


def test_outbox_dispatcher_retains_broker_failures(workflow_components):
    sessions, repository, _registry, launcher, _engine = workflow_components
    run = launcher.start(
        workflow_type="test", workflow_input={}, resource_type="thing", resource_id="1"
    )

    class OfflineCelery:
        def send_task(self, *_args, **_kwargs):
            raise ConnectionError("offline")

    assert WorkflowOutboxDispatcher(repository, OfflineCelery()).dispatch_once() == 0
    with sessions() as session:
        event = session.execute(
            select(workflow_dispatch_outbox).where(
                workflow_dispatch_outbox.c.workflow_run_id == run.id
            )
        ).mappings().one()
    assert event["status"] == "Pending"
    assert event["delivery_attempts"] == 1
    assert event["last_error"] == "offline"


def test_parent_child_workflow_completes_without_holding_a_worker(workflow_components):
    _sessions, repository, registry, launcher, engine = workflow_components

    @dataclass
    class ParentDefinition:
        type: str = "parent"
        version: int = 1

        def build_graph(self, workflow_input):
            return WorkflowGraph((ActivityNode(key="child", handler="parent.child"),))

        def aggregate(self, workflow_input, node_outputs):
            return WorkflowOutcome(code="PARENT_SUCCEEDED", output=node_outputs["child"])

    class ChildHandler:
        async def execute(self, context):
            return StartChildWorkflow(
                workflow_type="test",
                workflow_input={},
                resource_type="thing",
                resource_id="child",
                idempotency_key=f"child:{context.workflow_run_id}",
            )

    registry.register_definition(ParentDefinition())
    registry.register_handler("parent.child", ChildHandler())
    parent = launcher.start(
        workflow_type="parent", workflow_input={}, resource_type="thing", resource_id="parent"
    )

    asyncio.run(engine.tick(parent.id))
    parent_node = repository.list_nodes(parent.id)[0]
    child_id = parent_node.child_workflow_run_id
    assert parent_node.status == NodeStatus.WAITING_CHILD
    assert child_id

    asyncio.run(engine.tick(child_id))
    asyncio.run(engine.tick(child_id))
    asyncio.run(engine.tick(child_id))
    asyncio.run(engine.tick(parent.id))

    assert repository.get(child_id).status == WorkflowStatus.SUCCEEDED
    assert repository.get(parent.id).status == WorkflowStatus.SUCCEEDED


def test_cancellation_waits_for_child_workflow_convergence(workflow_components):
    _sessions, repository, registry, launcher, engine = workflow_components

    @dataclass
    class ParentDefinition:
        type: str = "cancellable-parent"
        version: int = 1

        def build_graph(self, workflow_input):
            return WorkflowGraph((ActivityNode(key="child", handler="cancellable.child"),))

        def aggregate(self, workflow_input, node_outputs):
            return WorkflowOutcome(code="UNREACHABLE")

    class ChildHandler:
        async def execute(self, context):
            return StartChildWorkflow(
                workflow_type="test",
                workflow_input={},
                resource_type="thing",
                resource_id="child",
            )

    registry.register_definition(ParentDefinition())
    registry.register_handler("cancellable.child", ChildHandler())
    parent = launcher.start(
        workflow_type="cancellable-parent",
        workflow_input={},
        resource_type="thing",
        resource_id="parent",
    )
    asyncio.run(engine.tick(parent.id))
    child_id = repository.list_nodes(parent.id)[0].child_workflow_run_id
    assert child_id

    launcher.cancel(parent.id, reason="Superseded")
    assert repository.get(parent.id).cancellation_reason == "Superseded"
    asyncio.run(engine.tick(parent.id))
    assert repository.get(parent.id).status == WorkflowStatus.CANCELLING
    assert repository.get(child_id).status == WorkflowStatus.CANCELLING

    asyncio.run(engine.tick(child_id))
    asyncio.run(engine.tick(parent.id))
    assert repository.get(child_id).status == WorkflowStatus.CANCELLED
    assert repository.get(parent.id).status == WorkflowStatus.CANCELLED


def test_cancellation_closes_active_attempt_log_stream(workflow_components):
    _sessions, repository, registry, launcher, engine = workflow_components

    class ExternalHandler:
        async def execute(self, context):
            return WaitExternal(f"external:{context.attempt_id}")

    registry._handlers["test.step"] = ExternalHandler()
    run = launcher.start(
        workflow_type="test",
        workflow_input={},
        resource_type="thing",
        resource_id="cancel-logs-1",
    )
    asyncio.run(engine.tick(run.id))
    node = repository.list_nodes(run.id)[0]
    attempt = repository.list_attempts(node.id)[0]

    launcher.cancel(run.id)
    asyncio.run(engine.tick(run.id))

    logs = repository.read_log_events(attempt.log_stream_id)
    assert logs is not None
    assert logs["complete"] is True


def test_rollback_workflow_uses_durable_runtime_preflight():
    graph = DeliveryWorkflowDefinition().build_graph({"trigger": "rollback"})
    nodes = {node.key: node for node in graph.nodes}
    assert nodes["inspect_rollback_runtime"].dependencies == ("resolve_source",)
    assert nodes["validate_rollback_runtime"].dependencies == (
        "inspect_rollback_runtime",
    )
    assert nodes["acquire_delivery_lease"].dependencies == (
        "validate_rollback_runtime",
    )
    assert nodes["resolve_image"].dependencies == ("acquire_delivery_lease",)

    source_record = SimpleNamespace(
        run=SimpleNamespace(project_id="project-1", service_id="service-1"),
        target=SimpleNamespace(id="source-target", environment_name="production"),
    )
    current_record = SimpleNamespace(target=SimpleNamespace(id="current-target"))
    run = SimpleNamespace(
        id="rollback-run",
        service_id="service-1",
        trigger_payload={
            "rollback": {
                "source_delivery_target_id": "source-target",
                "current_delivery_target_id": "",
            }
        },
    )

    class FakeRepository:
        def __init__(self):
            self.saved = []

        def get_record(self, target_id):
            assert target_id == "source-target"
            return source_record

        def find_current_record(self, *_args, **kwargs):
            assert kwargs["runtime_image"] == (
                "registry.example/api@sha256:" + ("c" * 64)
            )
            assert kwargs["commit_sha"] == "commit-current"
            return current_record

        def save(self, value):
            self.saved.append(value)
            return value

    class FakeActivities:
        def __init__(self):
            self.calls = []

        def start_shell(self, context, **kwargs):
            self.calls.append(kwargs)
            return WaitExternal("inspection-1", "stream-1")

    repository = FakeRepository()
    activities = FakeActivities()
    environment = SimpleNamespace(
        agent_id="agent-1",
        container_name="project_production_api",
    )
    service = SimpleNamespace(
        get_run=lambda _run_id: run,
        repository=repository,
        service_environment_repository=SimpleNamespace(
            get_environment=lambda *_args: environment
        ),
        container_runtime_service=SimpleNamespace(agent_online=lambda _agent: True),
    )
    handler = DeliveryWorkflowHandler(
        service,
        SimpleNamespace(),
        activities,
    )

    inspect = asyncio.run(
        handler.execute(
            NodeExecutionContext(
                workflow_run_id="workflow-1",
                node_run_id="node-inspect",
                attempt_id="attempt-inspect",
                node_key="inspect_rollback_runtime",
                workflow_input={"delivery_run_id": run.id},
                node_input={},
                dependency_outputs={},
            )
        )
    )
    assert isinstance(inspect, WaitExternal)
    assert activities.calls[0]["timeout_seconds"] == 30
    assert "docker inspect" in activities.calls[0]["command"]
    assert "docker stats" not in activities.calls[0]["command"]

    inspect_payload = "\t".join(
        json.dumps(value)
        for value in (
            True,
            "registry.example/api@sha256:" + ("c" * 64),
            "commit-current",
            "",
        )
    )
    validated = asyncio.run(
        handler.execute(
            NodeExecutionContext(
                workflow_run_id="workflow-1",
                node_run_id="node-validate",
                attempt_id="attempt-validate",
                node_key="validate_rollback_runtime",
                workflow_input={"delivery_run_id": run.id},
                node_input={},
                dependency_outputs={
                    "inspect_rollback_runtime": {
                        "stdout": inspect_payload
                    }
                },
            )
        )
    )
    assert isinstance(validated, CompleteNode)
    assert validated.output["current_delivery_target_id"] == "current-target"
    assert run.trigger_payload["rollback"]["current_delivery_target_id"] == (
        "current-target"
    )
    assert repository.saved == [run]


def test_workflow_terminal_finalizer_runs_after_completion(workflow_components):
    _sessions, repository, registry, launcher, _engine = workflow_components
    finalized = []
    engine = WorkflowEngine(
        repository,
        registry,
        launcher,
        terminal_finalizer=lambda run: finalized.append(run.id),
    )
    run = launcher.start(
        workflow_type="test",
        workflow_input={},
        resource_type="thing",
        resource_id="finalizer-1",
    )

    asyncio.run(engine.tick(run.id))
    asyncio.run(engine.tick(run.id))
    asyncio.run(engine.tick(run.id))

    assert finalized == [run.id]


def test_workflow_terminal_finalizer_runs_after_cancellation(workflow_components):
    _sessions, repository, registry, launcher, _engine = workflow_components
    finalized = []
    engine = WorkflowEngine(
        repository,
        registry,
        launcher,
        terminal_finalizer=lambda run: finalized.append(run.id),
    )
    run = launcher.start(
        workflow_type="test",
        workflow_input={},
        resource_type="thing",
        resource_id="finalizer-cancel-1",
    )

    launcher.cancel(run.id)
    asyncio.run(engine.tick(run.id))

    assert repository.get(run.id).status == WorkflowStatus.CANCELLED
    assert finalized == [run.id]


def test_workflow_terminal_finalizer_runs_after_failure(workflow_components):
    _sessions, repository, registry, launcher, _engine = workflow_components

    class FailingHandler:
        async def execute(self, _context):
            return FailNode(
                WorkflowFailure(
                    code="PREFLIGHT_FAILED",
                    category=FailureCategory.PERMANENT,
                    message="preflight failed",
                )
            )

    registry._handlers["test.step"] = FailingHandler()
    finalized = []
    engine = WorkflowEngine(
        repository,
        registry,
        launcher,
        terminal_finalizer=lambda run: finalized.append(run.id),
    )
    run = launcher.start(
        workflow_type="test",
        workflow_input={},
        resource_type="thing",
        resource_id="finalizer-failure-1",
    )

    asyncio.run(engine.tick(run.id))
    asyncio.run(engine.tick(run.id))

    assert repository.get(run.id).status == WorkflowStatus.FAILED
    assert finalized == [run.id]
