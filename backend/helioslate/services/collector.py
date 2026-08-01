from __future__ import annotations

import asyncio
import logging
from datetime import UTC, datetime

from helioslate.config import ConfigStore, default_data_dir
from helioslate.domain.models import Freshness, Snapshot
from helioslate.pvs.credentials import WindowsCredentialStore
from helioslate.services.adapters import FixtureAdapter, LiveAdapter, SnapshotAdapter
from helioslate.storage.history import HistoryStore

logger = logging.getLogger(__name__)


class Collector:
    def __init__(
        self,
        config_store: ConfigStore,
        history: HistoryStore | None = None,
    ) -> None:
        self.config_store = config_store
        self.credentials = WindowsCredentialStore()
        self.history = history or HistoryStore(default_data_dir() / "history.db")
        self.latest: Snapshot | None = None
        self.last_error: str | None = None
        self._task: asyncio.Task[None] | None = None
        self._subscribers: set[asyncio.Queue[Snapshot]] = set()
        self._stopped = asyncio.Event()
        self.paused = False

    def adapter(self) -> SnapshotAdapter:
        config = self.config_store.load()
        if config.adapter_mode == "live":
            return LiveAdapter(config, self.credentials)
        return FixtureAdapter(config.pvs_host)

    async def start(self) -> None:
        if self._task is None:
            self._stopped.clear()
            self._task = asyncio.create_task(self._run(), name="helioslate-collector")

    async def stop(self) -> None:
        self._stopped.set()
        if self._task:
            self._task.cancel()
            await asyncio.gather(self._task, return_exceptions=True)
            self._task = None

    async def refresh(self) -> Snapshot:
        try:
            snapshot = await self.adapter().snapshot()
            if self.config_store.load().history_enabled:
                await asyncio.to_thread(self.history.record, snapshot)
            await asyncio.to_thread(self.history.hydrate_inverters, snapshot)
            self.latest = snapshot
            self.last_error = None
            for queue in list(self._subscribers):
                if queue.full():
                    try:
                        queue.get_nowait()
                    except asyncio.QueueEmpty:
                        pass
                queue.put_nowait(snapshot)
            return snapshot
        except Exception as exc:
            self.last_error = str(exc)
            if self.latest:
                age = datetime.now(UTC) - self.latest.generated_at
                freshness = Freshness.STALE if age.total_seconds() < 120 else Freshness.OFFLINE
                for item in (
                    self.latest.flow.solar_w,
                    self.latest.flow.home_w,
                    self.latest.flow.grid_import_w,
                    self.latest.flow.grid_export_w,
                    self.latest.flow.self_consumed_w,
                ):
                    item.freshness = freshness
                self.latest.connection.state = freshness.value
                self.latest.connection.message = self.last_error
                return self.latest
            raise

    def pause(self) -> None:
        self.paused = True

    def resume(self) -> None:
        self.paused = False

    async def _run(self) -> None:
        while not self._stopped.is_set():
            if not self.paused:
                try:
                    await self.refresh()
                except Exception as exc:
                    logger.warning("Collection attempt failed: %s", exc)
            seconds = self.config_store.load().poll_seconds
            try:
                await asyncio.wait_for(self._stopped.wait(), timeout=seconds)
            except TimeoutError:
                continue

    def subscribe(self) -> asyncio.Queue[Snapshot]:
        queue: asyncio.Queue[Snapshot] = asyncio.Queue(maxsize=1)
        self._subscribers.add(queue)
        return queue

    def unsubscribe(self, queue: asyncio.Queue[Snapshot]) -> None:
        self._subscribers.discard(queue)
