from __future__ import annotations

import asyncio
import base64
import json
import unittest
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.infrastructure.database import model_registry as _model_registry
from app.infrastructure.database.base import metadata
from app.modules.container_runtime.collector import ContainerStatusCollector
from app.modules.container_runtime.domain import (
    ContainerResourceUsage,
    ContainerRuntimeStatus,
    ContainerStatusCollectionError,
)
from app.modules.container_runtime.service import ContainerRuntimeService
from app.modules.container_runtime.snapshots import (
    InMemoryContainerRuntimeSnapshotStore,
    PostgresContainerRuntimeSnapshotStore,
)


class StubCollector:
    def __init__(
        self,
        status: ContainerRuntimeStatus | None = None,
        error: ContainerStatusCollectionError | None = None,
        delay_seconds: float = 0,
    ) -> None:
        self.status = status
        self.error = error
        self.delay_seconds = delay_seconds
        self.calls: list[tuple[str, str, float]] = []

    async def collect(
        self,
        agent_id: str,
        container_name: str,
        cpu_limit: float,
    ) -> ContainerRuntimeStatus:
        self.calls.append((agent_id, container_name, cpu_limit))
        if self.delay_seconds:
            await asyncio.sleep(self.delay_seconds)
        if self.error is not None:
            raise self.error
        assert self.status is not None
        return self.status


class StubBatchCollector(StubCollector):
    async def collect_many(self, agent_id: str, targets: dict[str, float]):
        self.calls.extend(
            (agent_id, container_name, cpu_limit)
            for container_name, cpu_limit in targets.items()
        )
        assert self.status is not None
        return {self.status.container_name: self.status}


class UnusedExecutor:
    async def execute(self, *_args, **_kwargs):
        raise AssertionError("executor should not be called directly")


class SuccessfulExecutor:
    def __init__(self) -> None:
        self.commands: list[str] = []

    async def execute(self, _agent_id, command, **_kwargs):
        self.commands.append(command)
        return SimpleNamespace(exit_code=0, stdout="ok\n", stderr="")


class ContainerRuntimeCacheTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        self.now = datetime(2026, 7, 29, 12, 0, tzinfo=timezone.utc)
        self.environment = SimpleNamespace(
            id="service-environment-1",
            agent_id="agent-1",
            container_name="billing_production_api",
            cpu_limit=2.0,
        )
        self.project_repository = SimpleNamespace(
            get_project=lambda project_id: SimpleNamespace(id=project_id)
        )
        self.service_repository = SimpleNamespace(
            get_service=lambda service_id: SimpleNamespace(
                id=service_id,
                project_id="project-1",
            )
        )
        self.environment_repository = SimpleNamespace(
            get_environment=lambda _service_id, _name: self.environment,
            list_all=lambda: [self.environment],
        )

    def runtime(
        self,
        *,
        store,
        collector,
        agent_online=lambda _agent_id: True,
        executor=None,
    ) -> ContainerRuntimeService:
        return ContainerRuntimeService(
            self.service_repository,
            self.project_repository,
            self.environment_repository,
            executor or UnusedExecutor(),
            agent_online=agent_online,
            snapshot_store=store,
            collector=collector,
            now=lambda: self.now,
        )

    def status(self, sampled_at: datetime, *, status: str = "running") -> ContainerRuntimeStatus:
        return ContainerRuntimeStatus(
            agent_id="agent-1",
            container_name="billing_production_api",
            exists=True,
            running=status == "running",
            status=status,
            resources=ContainerResourceUsage(cpu_percent=12.5, cpu_limit=2.0),
            sampled_at=sampled_at,
        )

    async def test_fresh_snapshot_avoids_live_collection_even_when_agent_is_offline(self) -> None:
        store = InMemoryContainerRuntimeSnapshotStore()
        await store.save(self.environment.id, self.status(self.now - timedelta(seconds=30)))
        collector = StubCollector(
            error=ContainerStatusCollectionError("must not be called")
        )
        runtime = self.runtime(
            store=store,
            collector=collector,
            agent_online=lambda _agent_id: False,
        )

        status = await runtime.get_status("project-1", "service-1", "production")

        self.assertEqual(status.data_source, "snapshot")
        self.assertFalse(status.is_stale)
        self.assertEqual(collector.calls, [])

    async def test_stale_snapshot_is_returned_when_live_refresh_fails(self) -> None:
        store = InMemoryContainerRuntimeSnapshotStore()
        await store.save(self.environment.id, self.status(self.now - timedelta(seconds=91)))
        collector = StubCollector(
            error=ContainerStatusCollectionError("docker unavailable")
        )
        runtime = self.runtime(store=store, collector=collector)

        status = await runtime.get_status("project-1", "service-1", "production")

        self.assertEqual(status.data_source, "snapshot")
        self.assertTrue(status.is_stale)
        self.assertEqual(len(collector.calls), 1)

    async def test_concurrent_cache_misses_share_one_live_collection(self) -> None:
        store = InMemoryContainerRuntimeSnapshotStore()
        collector = StubCollector(
            status=self.status(self.now),
            delay_seconds=0.01,
        )
        runtime = self.runtime(store=store, collector=collector)

        statuses = await asyncio.gather(
            runtime.get_status("project-1", "service-1", "production"),
            runtime.get_status("project-1", "service-1", "production"),
        )

        self.assertEqual(len(collector.calls), 1)
        self.assertEqual(
            {status.data_source for status in statuses},
            {"live", "snapshot"},
        )

    async def test_forced_refresh_bypasses_fresh_snapshot_and_replaces_it(self) -> None:
        store = InMemoryContainerRuntimeSnapshotStore()
        await store.save(self.environment.id, self.status(self.now - timedelta(seconds=10), status="exited"))
        live = self.status(self.now)
        collector = StubCollector(status=live)
        runtime = self.runtime(store=store, collector=collector)

        status = await runtime.refresh_status("project-1", "service-1", "production")
        cached = await store.get(self.environment.id)

        self.assertEqual(status.data_source, "live")
        self.assertFalse(status.is_stale)
        self.assertEqual(len(collector.calls), 1)
        assert cached is not None
        self.assertEqual(cached.status, "running")
        self.assertEqual(cached.sampled_at, self.now)

    async def test_forced_refresh_failure_does_not_overwrite_snapshot(self) -> None:
        store = InMemoryContainerRuntimeSnapshotStore()
        original = self.status(self.now - timedelta(seconds=10), status="exited")
        await store.save(self.environment.id, original)
        runtime = self.runtime(
            store=store,
            collector=StubCollector(
                error=ContainerStatusCollectionError("docker unavailable")
            ),
        )

        with self.assertRaisesRegex(ContainerStatusCollectionError, "docker unavailable"):
            await runtime.refresh_status("project-1", "service-1", "production")

        cached = await store.get(self.environment.id)
        assert cached is not None
        self.assertEqual(cached.status, "exited")
        self.assertEqual(cached.sampled_at, original.sampled_at)

    async def test_forced_refresh_without_running_resources_does_not_overwrite_snapshot(
        self,
    ) -> None:
        store = InMemoryContainerRuntimeSnapshotStore()
        original = self.status(self.now - timedelta(seconds=10))
        await store.save(self.environment.id, original)
        incomplete = self.status(self.now)
        incomplete.resources = None
        runtime = self.runtime(
            store=store,
            collector=StubCollector(status=incomplete),
        )

        with self.assertRaisesRegex(
            ContainerStatusCollectionError,
            "resource usage collection failed",
        ):
            await runtime.refresh_status("project-1", "service-1", "production")

        cached = await store.get(self.environment.id)
        assert cached is not None
        self.assertIsNotNone(cached.resources)
        self.assertEqual(cached.sampled_at, original.sampled_at)

    async def test_sampler_without_running_resources_preserves_complete_snapshot(
        self,
    ) -> None:
        store = InMemoryContainerRuntimeSnapshotStore()
        original = self.status(self.now - timedelta(seconds=10))
        await store.save(self.environment.id, original)
        incomplete = self.status(self.now)
        incomplete.resources = None
        runtime = self.runtime(
            store=store,
            collector=StubBatchCollector(status=incomplete),
        )

        await runtime.sample_all_containers()

        cached = await store.get(self.environment.id)
        assert cached is not None
        self.assertIsNotNone(cached.resources)
        self.assertEqual(cached.sampled_at, original.sampled_at)

    async def test_runtime_actions_invalidate_or_replace_snapshots(self) -> None:
        store = InMemoryContainerRuntimeSnapshotStore()
        await store.save(self.environment.id, self.status(self.now - timedelta(seconds=10)))
        executor = SuccessfulExecutor()
        runtime = self.runtime(
            store=store,
            collector=StubCollector(),
            executor=executor,
        )

        await runtime.stop("project-1", "service-1", "production")
        self.assertIsNone(await store.get(self.environment.id))

        await runtime.delete("project-1", "service-1", "production")
        deleted = await store.get(self.environment.id)
        assert deleted is not None
        self.assertFalse(deleted.exists)
        self.assertEqual(deleted.status, "NotFound")
        self.assertEqual(deleted.sampled_at, self.now)

class SnapshotStoreTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        self.engine = create_engine(
            "sqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        metadata.create_all(self.engine)
        self.sessions = sessionmaker(bind=self.engine)
        self.store = PostgresContainerRuntimeSnapshotStore(self.sessions)

    def tearDown(self) -> None:
        metadata.drop_all(self.engine)
        self.engine.dispose()

    async def test_round_trip_upsert_and_cleanup(self) -> None:
        sampled_at = datetime(2026, 7, 29, 12, 0, tzinfo=timezone.utc)
        first = ContainerRuntimeStatus(
            agent_id="agent-1",
            container_name="api",
            exists=True,
            running=True,
            status="running",
            resources=ContainerResourceUsage(cpu_percent=10.0),
            sampled_at=sampled_at,
        )
        await self.store.save("environment-api", first)
        first.status = "exited"
        first.running = False
        first.sampled_at = sampled_at + timedelta(seconds=30)
        await self.store.save("environment-api", first)
        await self.store.save(
            "environment-api",
            ContainerRuntimeStatus(
                agent_id="agent-1",
                container_name="api",
                exists=True,
                running=True,
                status="stale-write",
                sampled_at=sampled_at,
            )
        )
        await self.store.save(
            "environment-obsolete",
            ContainerRuntimeStatus(
                agent_id="agent-1",
                container_name="obsolete",
                exists=False,
                running=False,
                status="NotFound",
                sampled_at=sampled_at,
            )
        )

        loaded = await self.store.get("environment-api")
        assert loaded is not None
        self.assertEqual(loaded.status, "exited")
        self.assertEqual(loaded.sampled_at, sampled_at + timedelta(seconds=30))
        self.assertEqual(loaded.data_source, "snapshot")

        await self.store.delete_except({"environment-api"})
        self.assertIsNone(await self.store.get("environment-obsolete"))
        self.assertIsNotNone(await self.store.get("environment-api"))


class CollectorParsingTests(unittest.TestCase):
    def test_stats_only_receives_containers_that_inspect_successfully(self) -> None:
        collector = ContainerStatusCollector(
            UnusedExecutor(),
            now=lambda: datetime(2026, 7, 29, 12, 0, tzinfo=timezone.utc),
        )

        command = collector._build_command(["missing-api", "running-api"])

        self.assertTrue(command.startswith("set --; "))
        self.assertIn(
            'if [ "$dcp_inspect_code" -eq 0 ]; then '
            'set -- "$@" missing-api; fi',
            command,
        )
        self.assertIn(
            'if [ "$dcp_inspect_code" -eq 0 ]; then '
            'set -- "$@" running-api; fi',
            command,
        )
        self.assertIn(
            'if [ "$#" -gt 0 ]; then docker stats --no-stream '
            "--format '{{json .}}' \"$@\"; fi",
            command,
        )

    def test_invalid_container_does_not_hide_other_collected_statuses(self) -> None:
        now = datetime(2026, 7, 29, 12, 0, tzinfo=timezone.utc)
        collector = ContainerStatusCollector(UnusedExecutor(), now=lambda: now)
        valid_name = "valid-api"
        invalid_name = "broken-api"
        valid_marker = base64.urlsafe_b64encode(valid_name.encode()).decode()
        invalid_marker = base64.urlsafe_b64encode(invalid_name.encode()).decode()
        stdout = "\n".join(
            [
                "__DCP_CONTAINER__not-valid-base64!",
                f"__DCP_CONTAINER__{invalid_marker}",
                "{invalid-json",
                "__DCP_INSPECT_END__0",
                f"__DCP_CONTAINER__{valid_marker}",
                json.dumps(
                    {
                        "State": {"Status": "running", "Running": True},
                        "Config": {"Image": "valid:latest"},
                        "NetworkSettings": {"Ports": {}},
                    }
                ),
                "__DCP_INSPECT_END__0",
                "__DCP_STATS__",
                json.dumps(
                    {
                        "Name": valid_name,
                        "CPUPerc": "7.25%",
                        "MemUsage": "64MiB / 512MiB",
                        "MemPerc": "12.50%",
                        "BlockIO": "1.5MB / 2kB",
                        "NetIO": "3kB / 4B",
                    }
                ),
            ]
        )

        statuses = collector._parse_output(
            "agent-1",
            {invalid_name: 1.0, valid_name: 2.0},
            stdout,
        )

        self.assertNotIn(invalid_name, statuses)
        self.assertTrue(statuses[valid_name].running)
        resources = statuses[valid_name].resources
        assert resources is not None
        self.assertEqual(resources.cpu_limit, 2.0)
        self.assertEqual(resources.cpu_percent, 7.25)
        self.assertEqual(resources.disk_read_bytes, 1_500_000)
        self.assertEqual(resources.disk_write_bytes, 2_000)
        self.assertEqual(resources.network_rx_bytes, 3_000)
        self.assertEqual(resources.network_tx_bytes, 4)

    def test_non_not_found_inspect_error_is_not_cached(self) -> None:
        collector = ContainerStatusCollector(
            UnusedExecutor(),
            now=lambda: datetime(2026, 7, 29, 12, 0, tzinfo=timezone.utc),
        )
        name = "api"
        marker = base64.urlsafe_b64encode(name.encode()).decode()

        statuses = collector._parse_output(
            "agent-1",
            {name: 1.0},
            "\n".join(
                [
                    f"__DCP_CONTAINER__{marker}",
                    "permission denied while connecting to Docker",
                    "__DCP_INSPECT_END__1",
                    "__DCP_STATS__",
                ]
            ),
        )

        self.assertEqual(statuses, {})
