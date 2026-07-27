from __future__ import annotations

import unittest

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.infrastructure.database.base import metadata
from app.modules.agents.models import agents
from app.modules.tasks.models import agent_commands
from app.modules.tasks.commands import AgentCommandStore
from app.modules.tasks.domain import TaskStatus
from app.modules.tasks.repository import PostgresTaskRepository, TaskConflictError
from app.modules.agents.service import AgentPresenceRepository
from app.modules.tasks.service import TaskService, TaskSubmissionError
from sqlalchemy import select


class DurableTaskRepositoryTests(unittest.TestCase):
    def setUp(self) -> None:
        self.engine = create_engine("sqlite+pysqlite:///:memory:", future=True)
        metadata.create_all(self.engine)
        self.sessions = sessionmaker(bind=self.engine, future=True)
        self.repository = PostgresTaskRepository(self.sessions)

    def tearDown(self) -> None:
        self.engine.dispose()

    def test_task_lifecycle_is_persistent(self) -> None:
        task = self.repository.create(
            task_type="deployment",
            resource_type="deployment",
            resource_id="deployment-1",
            input={"image": "example/api:v1"},
            idempotency_key="deploy-request-1",
        )

        running = self.repository.transition(
            task.id, {TaskStatus.PENDING}, TaskStatus.RUNNING
        )
        succeeded = self.repository.transition(
            task.id,
            {TaskStatus.RUNNING},
            TaskStatus.SUCCEEDED,
            result={"deployment_id": "deployment-1"},
        )

        self.assertEqual(running.attempt, 1)
        self.assertEqual(succeeded.status, TaskStatus.SUCCEEDED)
        self.assertIsNotNone(succeeded.finished_at)
        self.assertEqual(succeeded.celery_task_id, succeeded.id)

    def test_invalid_or_concurrent_transition_is_rejected(self) -> None:
        task = self.repository.create(
            task_type="image-build",
            resource_type="image-build",
            resource_id="build-1",
            input={},
        )
        with self.assertRaises(TaskConflictError):
            self.repository.transition(
                task.id, {TaskStatus.RUNNING}, TaskStatus.SUCCEEDED
            )

    def test_running_task_result_can_be_updated_without_a_transition(self) -> None:
        task = self.repository.create(
            task_type="build-precheck",
            resource_type="build-precheck",
            resource_id="pending",
            input={},
        )
        self.repository.transition(
            task.id, {TaskStatus.PENDING}, TaskStatus.RUNNING
        )

        updated = self.repository.update_result(
            task.id,
            {"groups": [{"key": "agent", "status": "Running"}]},
            expected={TaskStatus.RUNNING},
        )

        self.assertEqual(updated.status, TaskStatus.RUNNING)
        self.assertEqual(updated.result["groups"][0]["status"], "Running")

    def test_idempotency_key_is_unique(self) -> None:
        kwargs = dict(
            task_type="deployment",
            resource_type="deployment",
            resource_id="deployment-1",
            input={},
            idempotency_key="same-request",
        )
        self.repository.create(**kwargs)
        with self.assertRaises(TaskConflictError):
            self.repository.create(**kwargs)

    def test_task_backlog_counts_active_tasks_and_groups_by_type(self) -> None:
        self.repository.create(
            task_type="deployment",
            resource_type="deployment",
            resource_id="deployment-1",
            input={},
        )
        running_deployment = self.repository.create(
            task_type="deployment",
            resource_type="deployment",
            resource_id="deployment-2",
            input={},
        )
        cancelling_build = self.repository.create(
            task_type="image-build",
            resource_type="image-build",
            resource_id="build-1",
            input={},
        )
        finished_build = self.repository.create(
            task_type="image-build",
            resource_type="image-build",
            resource_id="build-2",
            input={},
        )
        self.repository.transition(
            running_deployment.id, {TaskStatus.PENDING}, TaskStatus.RUNNING
        )
        self.repository.transition(
            cancelling_build.id, {TaskStatus.PENDING}, TaskStatus.CANCELLING
        )
        self.repository.transition(
            finished_build.id, {TaskStatus.PENDING}, TaskStatus.RUNNING
        )
        self.repository.transition(
            finished_build.id, {TaskStatus.RUNNING}, TaskStatus.SUCCEEDED
        )

        backlog = self.repository.get_backlog()

        self.assertEqual(backlog.pending, 1)
        self.assertEqual(backlog.running, 1)
        self.assertEqual(backlog.cancelling, 1)
        self.assertEqual(backlog.active, 3)
        self.assertIsNotNone(backlog.oldest_pending_at)
        self.assertEqual(
            [
                (item.type, item.pending, item.running, item.cancelling, item.active)
                for item in backlog.by_type
            ],
            [
                ("deployment", 1, 1, 0, 2),
                ("image-build", 0, 0, 1, 1),
            ],
        )

    def test_task_backlog_is_empty_when_there_are_no_active_tasks(self) -> None:
        backlog = self.repository.get_backlog()

        self.assertEqual(backlog.active, 0)
        self.assertIsNone(backlog.oldest_pending_at)
        self.assertEqual(backlog.by_type, [])

    def test_agent_command_mailbox_claim_and_result(self) -> None:
        task = self.repository.create(
            task_type="deployment",
            resource_type="deployment",
            resource_id="deployment-1",
            input={},
        )
        store = AgentCommandStore(self.sessions)
        store.enqueue(
            command_id="command-1",
            task_id=task.id,
            agent_id="agent-1",
            operation="container.inspect",
            event="runtime.operation.push",
            payload={"operationId": "command-1"},
            timeout_seconds=30,
        )

        with self.sessions() as session:
            command = session.execute(select(agent_commands)).mappings().one()
        self.assertEqual(command["status"], "Pending")
        claimed = store.claim_pending("agent-1")
        self.assertEqual([item["id"] for item in claimed], ["command-1"])
        self.assertEqual(store.get("command-1")["status"], "Delivered")

        store.record_result(
            "command-1",
            {"status": "Succeeded", "code": "OK", "details": {}},
        )
        self.assertEqual(store.get("command-1")["status"], "Succeeded")

    def test_durable_command_chunks_are_bounded_and_identify_the_store(self) -> None:
        task = self.repository.create(
            task_type="image-build",
            resource_type="image-build",
            resource_id="build-1",
            input={},
        )
        store = AgentCommandStore(self.sessions, output_max_chars=80)
        store.enqueue(
            command_id="command-output",
            task_id=task.id,
            agent_id="agent-1",
            operation="shell.command",
            event="command.push",
            payload={},
            timeout_seconds=30,
        )

        handled_first = store.append_command_chunk(
            "command-output",
            {
                "seq": 0,
                "stdoutChunk": "a" * 60,
                "stderrChunk": "",
                "isFinal": False,
            },
        )
        handled_duplicate = store.append_command_chunk(
            "command-output",
            {
                "seq": 0,
                "stdoutChunk": "must-not-be-appended",
                "stderrChunk": "",
                "isFinal": False,
            },
        )
        handled_final = store.append_command_chunk(
            "command-output",
            {
                "seq": 1,
                "stdoutChunk": "b" * 60,
                "stderrChunk": "",
                "exitCode": 0,
                "isFinal": True,
            },
        )
        handled_unknown = store.append_command_chunk(
            "legacy-command",
            {"seq": 1, "isFinal": False},
        )

        command = store.get("command-output")
        self.assertTrue(handled_first)
        self.assertTrue(handled_duplicate)
        self.assertTrue(handled_final)
        self.assertFalse(handled_unknown)
        self.assertEqual(command["status"], "Succeeded")
        self.assertLessEqual(len(command["result"]["stdout"]), 80)
        self.assertIn("truncated", command["result"]["stdout"])
        self.assertNotIn("must-not-be-appended", command["result"]["stdout"])
        self.assertTrue(command["result"]["outputTruncated"])

    def test_terminal_agent_command_closes_its_parent_task(self) -> None:
        task = self.repository.create(
            task_type="agent-command",
            resource_type="agent",
            resource_id="ad-hoc",
            input={},
        )
        self.repository.transition(task.id, {TaskStatus.PENDING}, TaskStatus.RUNNING)
        store = AgentCommandStore(self.sessions)
        store.enqueue(
            command_id="command-terminal",
            task_id=task.id,
            agent_id="agent-1",
            operation="shell.command",
            event="command.push",
            payload={},
            timeout_seconds=30,
        )

        store.record_result(
            "command-terminal",
            {"status": "Succeeded", "exitCode": 0},
        )

        parent = self.repository.get(task.id)
        self.assertEqual(parent.status, TaskStatus.SUCCEEDED)
        self.assertIsNotNone(parent.finished_at)

    def test_reconciliation_expires_commands_and_closes_stale_parents(self) -> None:
        task = self.repository.create(
            task_type="agent-command",
            resource_type="agent",
            resource_id="ad-hoc",
            input={},
        )
        self.repository.transition(task.id, {TaskStatus.PENDING}, TaskStatus.RUNNING)
        store = AgentCommandStore(self.sessions)
        store.enqueue(
            command_id="command-expired",
            task_id=task.id,
            agent_id="agent-1",
            operation="shell.command",
            event="command.push",
            payload={},
            timeout_seconds=0,
        )

        changed = store.reconcile_stale_tasks()

        self.assertEqual(changed, 1)
        self.assertEqual(store.get("command-expired")["status"], "TimedOut")
        self.assertEqual(self.repository.get(task.id).status, TaskStatus.TIMED_OUT)

    def test_reconciliation_fails_orphaned_deployment_tasks(self) -> None:
        from app.bootstrap.task_reconciliation import reconcile_persisted_tasks

        task = self.repository.create(
            task_type="deployment",
            resource_type="deployment",
            resource_id="missing-deployment",
            input={},
        )

        changed = reconcile_persisted_tasks(self.sessions)

        reconciled = self.repository.get(task.id)
        self.assertEqual(changed, 1)
        self.assertEqual(reconciled.status, TaskStatus.FAILED)
        self.assertEqual(reconciled.error_code, "RESOURCE_NOT_FOUND")

    def test_agent_presence_is_shared_and_connection_safe(self) -> None:
        with self.sessions.begin() as session:
            session.execute(agents.insert().values(device_id="agent-1"))
        presence = AgentPresenceRepository(self.sessions)
        presence.connected("agent-1", "connection-new", "gateway-1")
        presence.disconnected("agent-1", "connection-old")
        self.assertTrue(presence.is_online("agent-1"))
        presence.disconnected("agent-1", "connection-new")
        self.assertFalse(presence.is_online("agent-1"))

    def test_task_service_uses_database_id_as_celery_id(self) -> None:
        class FakeCelery:
            def __init__(self):
                self.sent = []

            def send_task(self, name, args, task_id):
                self.sent.append((name, args, task_id))

        celery = FakeCelery()
        service = TaskService(self.repository, celery)
        task = service.submit(
            celery_task_name="devops.run_deployment",
            task_type="deployment",
            resource_type="deployment",
            resource_id="deployment-1",
        )
        self.assertEqual(
            celery.sent,
            [("devops.run_deployment", [task.id], task.id)],
        )

    def test_broker_failure_marks_task_failed(self) -> None:
        class FailingCelery:
            def send_task(self, *args, **kwargs):
                raise ConnectionError("offline")

        service = TaskService(self.repository, FailingCelery())
        with self.assertRaises(TaskSubmissionError):
            service.submit(
                celery_task_name="devops.run_deployment",
                task_type="deployment",
                resource_type="deployment",
                resource_id="deployment-1",
            )
        with self.sessions() as session:
            row = session.execute(select(metadata.tables["tasks"])).mappings().one()
        self.assertEqual(row["status"], "Failed")
        self.assertEqual(row["error_code"], "BROKER_UNAVAILABLE")


if __name__ == "__main__":
    unittest.main()
