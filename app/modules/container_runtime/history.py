from __future__ import annotations

import asyncio
from dataclasses import asdict
from datetime import datetime, timedelta, timezone
from typing import Protocol

from sqlalchemy import delete, select

from .domain import ContainerResourceHistory, ContainerResourceHistorySample
from .models import container_resource_samples


class ContainerResourceHistoryStore(Protocol):
    async def append(
        self,
        agent_id: str,
        container_name: str,
        sample: ContainerResourceHistorySample,
        now: datetime | None = None,
    ) -> None:
        ...

    async def list(
        self,
        agent_id: str,
        container_name: str,
        now: datetime | None = None,
    ) -> ContainerResourceHistory:
        ...

    async def prune(self, now: datetime | None = None) -> None:
        ...


class InMemoryContainerResourceHistoryStore:
    def __init__(self, retention: timedelta = timedelta(hours=6)) -> None:
        self.retention = retention
        self._samples: dict[
            tuple[str, str],
            list[ContainerResourceHistorySample],
        ] = {}
        self._lock = asyncio.Lock()

    async def append(
        self,
        agent_id: str,
        container_name: str,
        sample: ContainerResourceHistorySample,
        now: datetime | None = None,
    ) -> None:
        cutoff_now = now or _utcnow()
        key = (agent_id, container_name)
        async with self._lock:
            items = self._samples.setdefault(key, [])
            items.append(sample)
            self._samples[key] = self._compact(items, cutoff_now)

    async def list(
        self,
        agent_id: str,
        container_name: str,
        now: datetime | None = None,
    ) -> ContainerResourceHistory:
        cutoff_now = now or _utcnow()
        key = (agent_id, container_name)
        async with self._lock:
            items = self._compact(list(self._samples.get(key, [])), cutoff_now)
            self._samples[key] = items
            return ContainerResourceHistory(
                agent_id=agent_id,
                container_name=container_name,
                items=list(items),
            )

    async def prune(self, now: datetime | None = None) -> None:
        cutoff_now = now or _utcnow()
        async with self._lock:
            self._samples = {
                key: compacted
                for key, items in self._samples.items()
                if (compacted := self._compact(items, cutoff_now))
            }

    def _compact(
        self,
        items: list[ContainerResourceHistorySample],
        now: datetime,
    ) -> list[ContainerResourceHistorySample]:
        cutoff_now = _aware_utc(now)
        cutoff = cutoff_now - self.retention
        buckets: dict[tuple[str, int], ContainerResourceHistorySample] = {}
        for item in items:
            sampled_at = _aware_utc(item.sampled_at)
            if sampled_at < cutoff or sampled_at > cutoff_now:
                continue
            age = cutoff_now - sampled_at
            bucket_seconds = self._bucket_seconds(age)
            bucket_index = int(age.total_seconds()) // bucket_seconds
            bucket_key = (self._bucket_name(age), bucket_index)
            current = buckets.get(bucket_key)
            normalized = ContainerResourceHistorySample(
                **{**asdict(item), "sampled_at": sampled_at}
            )
            if current is None or normalized.sampled_at >= current.sampled_at:
                buckets[bucket_key] = normalized
        return sorted(buckets.values(), key=lambda item: item.sampled_at)

    @staticmethod
    def _bucket_name(age: timedelta) -> str:
        if age <= timedelta(minutes=15):
            return "recent"
        if age <= timedelta(hours=1):
            return "middle"
        return "old"

    @staticmethod
    def _bucket_seconds(age: timedelta) -> int:
        if age <= timedelta(minutes=15):
            return 30
        if age <= timedelta(hours=1):
            return 120
        return 600


class PostgresContainerResourceHistoryStore:
    def __init__(
        self,
        session_factory,
        retention: timedelta = timedelta(hours=6),
    ) -> None:
        self.session_factory = session_factory
        self.retention = retention

    async def append(
        self,
        agent_id: str,
        container_name: str,
        sample: ContainerResourceHistorySample,
        now: datetime | None = None,
    ) -> None:
        values = {
            "agent_id": agent_id,
            "container_name": container_name,
            **asdict(sample),
        }

        def save() -> None:
            with self.session_factory.begin() as session:
                session.execute(container_resource_samples.insert().values(**values))

        await asyncio.to_thread(save)

    async def list(
        self,
        agent_id: str,
        container_name: str,
        now: datetime | None = None,
    ) -> ContainerResourceHistory:
        cutoff_now = _aware_utc(now or _utcnow())

        def load():
            with self.session_factory() as session:
                return (
                    session.execute(
                        select(container_resource_samples)
                        .where(container_resource_samples.c.agent_id == agent_id)
                        .where(
                            container_resource_samples.c.container_name
                            == container_name
                        )
                        .where(
                            container_resource_samples.c.sampled_at
                            >= cutoff_now - self.retention
                        )
                        .where(
                            container_resource_samples.c.sampled_at <= cutoff_now
                        )
                        .order_by(container_resource_samples.c.sampled_at)
                    )
                    .mappings()
                    .all()
                )

        rows = await asyncio.to_thread(load)
        return ContainerResourceHistory(
            agent_id=agent_id,
            container_name=container_name,
            items=[
                ContainerResourceHistorySample(
                    sampled_at=row["sampled_at"],
                    cpu_percent=row["cpu_percent"],
                    memory_usage=row["memory_usage"],
                    memory_limit=row["memory_limit"],
                    memory_percent=row["memory_percent"],
                    disk_read_bytes=row["disk_read_bytes"],
                    disk_write_bytes=row["disk_write_bytes"],
                    network_rx_bytes=row["network_rx_bytes"],
                    network_tx_bytes=row["network_tx_bytes"],
                )
                for row in rows
            ],
        )

    async def prune(self, now: datetime | None = None) -> None:
        cutoff = _aware_utc(now or _utcnow()) - self.retention

        def remove() -> None:
            with self.session_factory.begin() as session:
                session.execute(
                    delete(container_resource_samples).where(
                        container_resource_samples.c.sampled_at < cutoff
                    )
                )

        await asyncio.to_thread(remove)


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _aware_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)
