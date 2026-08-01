from typing import Any

import pytest

from helioslate.pvs import transport as transport_module
from helioslate.pvs.errors import PvsError
from helioslate.pvs.transport import PublicPvsProbe


class FakeResponse:
    headers = {"content-type": "application/json"}

    def __init__(self, payload: dict[str, Any]) -> None:
        self.payload = payload

    def raise_for_status(self) -> None:
        return None

    def json(self) -> dict[str, Any]:
        return self.payload


class FakeClient:
    def __init__(self, response: FakeResponse) -> None:
        self.response = response
        self.requested_url: str | None = None

    async def __aenter__(self) -> "FakeClient":
        return self

    async def __aexit__(self, *_args: object) -> None:
        return None

    async def get(self, url: str) -> FakeResponse:
        self.requested_url = url
        return self.response


@pytest.mark.asyncio
async def test_public_probe_derives_only_the_serial_suffix(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    response = FakeResponse(
        {
            "values": [
                {
                    "name": "/sys/info/serialnum",
                    "value": "ZT123456789012A4321",
                }
            ]
        }
    )
    client = FakeClient(response)

    async def fake_verify(host: str, fingerprint: str) -> None:
        assert (host, fingerprint) == ("192.168.1.100", "approved")

    monkeypatch.setattr(transport_module, "verify_certificate_pin", fake_verify)
    monkeypatch.setattr(
        transport_module,
        "pinned_ssl_context",
        lambda pem: f"context:{pem}",
    )
    monkeypatch.setattr(
        transport_module.httpx,
        "AsyncClient",
        lambda **_kwargs: client,
    )

    credential = await PublicPvsProbe("192.168.1.100").owner_credential(
        "approved",
        "approved-pem",
    )

    assert credential == "A4321"
    assert client.requested_url == "/vars?name=/sys/info/serialnum"
    assert "ZT123456789012A4321" not in repr(credential)


@pytest.mark.asyncio
async def test_public_probe_rejects_missing_or_malformed_serial(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client = FakeClient(
        FakeResponse(
            {
                "values": [
                    {"name": "/sys/info/serialnum", "value": "../../not-a-serial"}
                ]
            }
        )
    )

    async def fake_verify(_host: str, _fingerprint: str) -> None:
        return None

    monkeypatch.setattr(transport_module, "verify_certificate_pin", fake_verify)
    monkeypatch.setattr(transport_module, "pinned_ssl_context", lambda _pem: object())
    monkeypatch.setattr(
        transport_module.httpx,
        "AsyncClient",
        lambda **_kwargs: client,
    )

    with pytest.raises(PvsError, match="serial is not available"):
        await PublicPvsProbe("192.168.1.100").owner_credential(
            "approved",
            "approved-pem",
        )
