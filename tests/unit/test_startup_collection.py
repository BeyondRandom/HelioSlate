from __future__ import annotations

import asyncio
from types import SimpleNamespace
from typing import Any

import pytest

from helioslate.services import adapters as adapters_module
from helioslate.services.adapters import FixtureAdapter, LiveAdapter
from helioslate.services.collector import Collector


class FakeConfigStore:
    def load(self) -> SimpleNamespace:
        return SimpleNamespace(history_enabled=True, poll_seconds=300)


class RecordingHistory:
    def __init__(self) -> None:
        self.recorded = 0
        self.hydrated = 0

    def record(self, _snapshot: object) -> None:
        self.recorded += 1

    def hydrate_inverters(self, _snapshot: object) -> None:
        self.hydrated += 1


class LiveFixtureAdapter:
    def __init__(self) -> None:
        self.calls = 0

    async def snapshot(self) -> object:
        self.calls += 1
        snapshot = await FixtureAdapter("192.168.1.100").snapshot()
        snapshot.connection.mode = "live"
        snapshot.connection.state = "live"
        return snapshot


@pytest.mark.asyncio
async def test_collector_loads_panel_inventory_immediately_on_startup() -> None:
    history = RecordingHistory()
    adapter = LiveFixtureAdapter()
    collector = Collector(FakeConfigStore(), history=history)  # type: ignore[arg-type]
    collector.adapter = lambda: adapter  # type: ignore[method-assign,assignment]

    await collector.start()
    for _ in range(100):
        if collector.latest is not None:
            break
        await asyncio.sleep(0.01)
    await collector.stop()

    assert collector.latest is not None
    assert collector.latest.inverters
    assert adapter.calls == 1
    assert history.recorded == 1
    assert history.hydrated == 1


class FakeCredentialStore:
    def get(self, host: str) -> str:
        assert host == "192.168.1.100"
        return "ABCDE"


class RecordingTransport:
    instances: list[RecordingTransport] = []

    def __init__(self, *_args: object, **_kwargs: object) -> None:
        self.queries: list[str] = []
        self.instances.append(self)

    async def __aenter__(self) -> RecordingTransport:
        return self

    async def __aexit__(self, *_args: object) -> None:
        return None

    async def read(self, query: Any) -> dict[str, Any]:
        encoded = query.encoded()
        self.queries.append(encoded)
        if "livedata" in encoded:
            return {
                "/sys/livedata/pv_p": "0.6",
                "/sys/livedata/site_load_p": "0.4",
                "/sys/livedata/net_p": "-0.2",
            }
        return {"/sys/info/model": "SunPower PVS6"}

    async def read_optional_match(self, query: Any) -> dict[str, Any]:
        encoded = query.encoded()
        self.queries.append(encoded)
        if "inverter" in encoded:
            return {
                "/sys/devices/inverter/1/pmppt1kw": "0.300",
                "/sys/devices/inverter/1/sn": "EXAMPLE0001",
            }
        return {}


@pytest.mark.asyncio
async def test_live_snapshot_uses_a_fresh_session_to_load_inverters(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    RecordingTransport.instances = []
    monkeypatch.setattr(adapters_module, "ReadOnlyPvsTransport", RecordingTransport)
    config = SimpleNamespace(
        pvs_host="192.168.1.100",
        approved_fingerprint="approved-fingerprint",
        approved_certificate_pem="approved-certificate",
    )

    snapshot = await LiveAdapter(config, FakeCredentialStore()).snapshot()  # type: ignore[arg-type]

    assert len(RecordingTransport.instances) == 2
    assert snapshot.inverters[0].power_w == 300
    assert any(
        "match=inverter" in query
        for transport in RecordingTransport.instances
        for query in transport.queries
    )
