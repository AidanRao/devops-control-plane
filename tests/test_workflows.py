from __future__ import annotations

import asyncio
import base64
from dataclasses import dataclass
from types import SimpleNamespace

import pytest
from sqlalchemy import create_engine, select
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
from app.modules.workflows.models import workflow_dispatch_outbox
from app.modules.workflows.registry import WorkflowRegistry
from app.modules.workflows.repository import (
    PostgresWorkflowRepository,
    WorkflowConflictError,
)
from app.modules.workflows.service import WorkflowLauncher
from app.bootstrap.workflow_resources import PostgresWorkflowResourceLinker
from app.modules.deliveries.domain import ImageDeliverySource
from app.modules.deliveries.repository import DeliveryRepository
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
