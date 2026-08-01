from __future__ import annotations

from typing import Any

from helioslate.pvs.policy import CACHE_LIVE, ReadQuery
from helioslate.pvs.transport import ReadOnlyPvsTransport


class FakeResponse:
    status_code = 200

    def raise_for_status(self) -> None:
        return

    def json(self) -> dict[str, Any]:
        return {"/sys/livedata/pv_p": "1.25"}


class RecordingClient:
    def __init__(self, **_: Any) -> None:
        self.trace: list[tuple[str, str]] = []

    async def get(self, path: str, **_: Any) -> FakeResponse:
        self.trace.append(("GET", path))
        return FakeResponse()

    async def aclose(self) -> None:
        return


async def test_complete_authenticated_trace_is_get_only(monkeypatch: Any) -> None:
    client = RecordingClient()

    async def pin_is_valid(*_: Any) -> None:
        return

    monkeypatch.setattr(
        "helioslate.pvs.transport.verify_certificate_pin",
        pin_is_valid,
    )
    monkeypatch.setattr(
        "helioslate.pvs.transport.pinned_ssl_context",
        lambda _: object(),
    )
    monkeypatch.setattr(
        "helioslate.pvs.transport.httpx.AsyncClient",
        lambda **_: client,
    )

    transport = ReadOnlyPvsTransport(
        "192.168.1.100",
        "ABCDE",
        "AA:BB",
        "certificate",
    )
    async with transport:
        await transport.read(ReadQuery.match("livedata", cache_id=CACHE_LIVE))

    assert client.trace == [
        ("GET", "/auth?login"),
        ("GET", "/vars?match=livedata&fmt=obj&cache=hs_live"),
        ("GET", "/auth?logout"),
    ]
    serialized = repr(client.trace).casefold()
    assert "set=" not in serialized
    assert all(method == "GET" for method, _ in client.trace)
