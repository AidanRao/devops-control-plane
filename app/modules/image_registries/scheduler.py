from __future__ import annotations

import asyncio
from typing import Optional


class ImageRegistrySyncScheduler:
    def __init__(
        self,
        service,
        interval_seconds: float = 600,
        max_concurrency: int = 4,
    ) -> None:
        self.service = service
        self.interval_seconds = interval_seconds
        self.max_concurrency = max(1, max_concurrency)
        self._task: Optional[asyncio.Task] = None

    def start(self) -> None:
        if self._task is not None and not self._task.done():
            return
        self._task = asyncio.create_task(self._run())

    async def stop(self) -> None:
        if self._task is None:
            return
        task = self._task
        self._task = None
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass

    async def run_once(self) -> None:
        semaphore = asyncio.Semaphore(self.max_concurrency)

        async def sync(repository_id: str) -> None:
            async with semaphore:
                try:
                    await asyncio.to_thread(
                        self.service.sync_tags,
                        repository_id,
                    )
                except Exception:
                    return

        await asyncio.gather(
            *[
                sync(repository.id)
                for repository in self.service.list_repositories()
            ]
        )

    async def _run(self) -> None:
        while True:
            await self.run_once()
            await asyncio.sleep(self.interval_seconds)

