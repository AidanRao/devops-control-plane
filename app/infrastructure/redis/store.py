from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable, Protocol


class BuildNumberStore(Protocol):
    def next_build_number(self, service_id: str, restore_max: Callable[[], int]) -> int:
        raise NotImplementedError

    def claim_delivery(self, delivery_id: str, ttl_seconds: int) -> bool:
        raise NotImplementedError

    def release_delivery(self, delivery_id: str) -> None:
        raise NotImplementedError


@dataclass
class InMemoryBuildNumberStore:
    counters: dict[str, int] = field(default_factory=dict)
    deliveries: set[str] = field(default_factory=set)

    def next_build_number(self, service_id: str, restore_max: Callable[[], int]) -> int:
        if service_id not in self.counters:
            self.counters[service_id] = int(restore_max())
        self.counters[service_id] += 1
        return self.counters[service_id]

    def claim_delivery(self, delivery_id: str, ttl_seconds: int) -> bool:
        if delivery_id in self.deliveries:
            return False
        self.deliveries.add(delivery_id)
        return True

    def release_delivery(self, delivery_id: str) -> None:
        self.deliveries.discard(delivery_id)


class RedisBuildNumberStore:
    def __init__(self, client) -> None:
        self.client = client

    def next_build_number(self, service_id: str, restore_max: Callable[[], int]) -> int:
        key = self._counter_key(service_id)
        try:
            if self.client.get(key) is None:
                self.client.set(key, int(restore_max()), nx=True)
            return int(self.client.incr(key))
        except Exception as exc:
            raise RuntimeError("redis is unavailable") from exc

    def claim_delivery(self, delivery_id: str, ttl_seconds: int) -> bool:
        key = f"github-webhook:delivery:{delivery_id}"
        try:
            return bool(self.client.set(key, "1", nx=True, ex=ttl_seconds))
        except Exception as exc:
            raise RuntimeError("redis is unavailable") from exc

    def release_delivery(self, delivery_id: str) -> None:
        self.client.delete(f"github-webhook:delivery:{delivery_id}")

    def _counter_key(self, service_id: str) -> str:
        return f"image-build:service:{service_id}:counter"


class UnavailableBuildNumberStore:
    def __init__(self, reason: str) -> None:
        self.reason = reason

    def next_build_number(self, service_id: str, restore_max: Callable[[], int]) -> int:
        raise RuntimeError(self.reason)

    def claim_delivery(self, delivery_id: str, ttl_seconds: int) -> bool:
        raise RuntimeError(self.reason)

    def release_delivery(self, delivery_id: str) -> None:
        raise RuntimeError(self.reason)

