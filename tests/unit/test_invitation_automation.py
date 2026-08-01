from __future__ import annotations

import base64
import json
from urllib.parse import parse_qs, urlparse

import httpx
import pytest

from helioslate.network.access import HouseholdStore
from helioslate.network.invitations import (
    invitation_email_draft,
    mailto_url,
    onboarding_url,
)
from helioslate.network.tailscale_api import (
    TAILSCALE_OAUTH_SCOPES,
    TailscaleApiClient,
    TailscaleApiError,
)
from helioslate.pvs import credentials as credential_module
from helioslate.pvs.credentials import TailscaleOAuthCredentialStore


def test_onboarding_payload_stays_in_fragment() -> None:
    result = onboarding_url(
        "https://join.example.com",
        household="Example Household",
        invite_url="https://login.tailscale.com/admin/invite/abc",
        dashboard_url="https://host.tail.example.ts.net",
        email="family@example.com",
        expires_at="2026-08-01T00:00:00+00:00",
    )
    parsed = urlparse(result)
    assert parsed.query == ""
    assert parsed.fragment
    raw = parsed.fragment + "=" * ((4 - len(parsed.fragment) % 4) % 4)
    payload = json.loads(base64.urlsafe_b64decode(raw))
    assert payload["h"] == "Example Household"
    assert payload["e"] == "family@example.com"
    assert payload["i"].startswith("https://login.tailscale.com/")


def test_mailto_contains_guidance_and_link() -> None:
    result = mailto_url(
        "family@example.com",
        "Example Household",
        "https://join.example.com/#secret",
    )
    assert result.startswith("mailto:family%40example.com?")
    assert "HelioSlate" in result
    assert "join.example.com" in result


def test_email_draft_is_provider_neutral_and_ready_for_review() -> None:
    result = invitation_email_draft(
        "family@example.com",
        "Example Household",
        "https://join.example.com/#secret",
    )
    assert result["to"] == "family@example.com"
    assert result["subject"] == "☀ You’re invited to Example Household on HelioSlate"
    assert "https://join.example.com/#secret" in result["body"]
    assert "approve" in result["body"]
    assert "Live solar generation" in result["body"]
    assert "Powered by sunshine" in result["body"]


def test_tailscale_client_creates_single_use_device_invite() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        if request.method == "GET":
            return httpx.Response(
                200,
                json={
                    "devices": [
                        {
                            "id": "node-1",
                            "dnsName": "solar-host.tail.example.ts.net.",
                        }
                    ]
                },
            )
        return httpx.Response(
            200,
            json=[
                {
                    "id": "invite-1",
                    "inviteUrl": "https://login.tailscale.com/admin/invite/abc",
                }
            ],
        )

    client = TailscaleApiClient(
        "-".join(["tskey", "api", "test", "token"]),
        transport=httpx.MockTransport(handler),
    )
    device = client.find_device("solar-host.tail.example.ts.net")
    invitation = client.create_device_invite(str(device["id"]))
    assert invitation["id"] == "invite-1"
    assert seen[1].url.path == "/api/v2/device/node-1/device-invites"
    assert json.loads(seen[1].content) == [
        {"multiUse": False, "allowExitNode": False}
    ]


def test_tailscale_error_never_contains_token_or_response_body() -> None:
    token = "-".join(["tskey", "api", "super", "sensitive", "value"])

    def handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(401, text=f"bad token {token}")

    client = TailscaleApiClient(token, transport=httpx.MockTransport(handler))
    with pytest.raises(TailscaleApiError) as raised:
        client.list_devices()
    assert token not in str(raised.value)
    assert "bad token" not in str(raised.value)


def test_tailscale_user_owned_token_error_is_actionable() -> None:
    def handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(
            400,
            json={"message": "API access token must be user-owned"},
        )

    client = TailscaleApiClient(
        "-".join(["tskey", "api", "test", "token"]),
        transport=httpx.MockTransport(handler),
    )
    with pytest.raises(TailscaleApiError) as raised:
        client.create_device_invite("node-1")
    assert "user-owned API access token" in str(raised.value)
    assert "cannot create invitations" in str(raised.value)


def test_oauth_client_exchanges_caches_and_renews_scoped_tokens() -> None:
    now = [100.0]
    token_requests: list[httpx.Request] = []
    api_requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/v2/oauth/token":
            token_requests.append(request)
            return httpx.Response(
                200,
                json={
                    "access_token": f"oauth-access-token-{len(token_requests)}-test-only",
                    "expires_in": 120,
                    "token_type": "Bearer",
                },
            )
        api_requests.append(request)
        return httpx.Response(200, json={"devices": []})

    client = TailscaleApiClient.from_oauth(
        "oauth-client-id-test",
        "oauth-client-secret-test-only-value",
        transport=httpx.MockTransport(handler),
        clock=lambda: now[0],
    )
    client.list_devices()
    client.list_devices()
    assert len(token_requests) == 1
    assert token_requests[0].url.path == "/api/v2/oauth/token"
    form = parse_qs(token_requests[0].content.decode())
    assert form["scope"][0].split() == list(TAILSCALE_OAUTH_SCOPES)
    assert api_requests[0].headers["authorization"] == "Bearer " + "-".join(
        ["oauth", "access", "token", "1", "test", "only"]
    )

    now[0] = 161.0
    client.list_devices()
    assert len(token_requests) == 2
    assert api_requests[-1].headers["authorization"] == "Bearer " + "-".join(
        ["oauth", "access", "token", "2", "test", "only"]
    )


def test_oauth_failure_never_exposes_client_secret_or_response() -> None:
    secret = "-".join(["oauth", "client", "secret", "super", "sensitive"])

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/api/v2/oauth/token"
        return httpx.Response(401, text=f"response-body-marker {secret}")

    client = TailscaleApiClient.from_oauth(
        "oauth-client-id-test",
        secret,
        transport=httpx.MockTransport(handler),
    )
    with pytest.raises(TailscaleApiError) as raised:
        client.list_devices()
    assert secret not in str(raised.value)
    assert "response-body-marker" not in str(raised.value)


def test_oauth_client_credentials_round_trip_outside_config(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    vault: dict[tuple[str, str], str] = {}
    monkeypatch.setattr(
        credential_module.keyring,
        "set_password",
        lambda service, username, value: vault.__setitem__((service, username), value),
    )
    monkeypatch.setattr(
        credential_module.keyring,
        "get_password",
        lambda service, username: vault.get((service, username)),
    )
    monkeypatch.setattr(
        credential_module.keyring,
        "delete_password",
        lambda service, username: vault.pop((service, username)),
    )
    store = TailscaleOAuthCredentialStore()
    client_secret = "-".join(["oauth", "client", "secret", "test", "only", "value"])
    store.set("server-1", "oauth-client-id", client_secret)
    saved = store.get("server-1")
    assert saved is not None
    assert saved.client_id == "oauth-client-id"
    assert saved.client_secret == client_secret
    store.delete("server-1")
    assert store.get("server-1") is None


def test_member_retains_network_invite_for_revocation(tmp_path) -> None:
    store = HouseholdStore(tmp_path / "access.db")
    store.bind_owner("owner@example.com", "Owner")
    invitation = store.invite(
        "family@example.com",
        "Family",
        actor="owner@example.com",
    )
    store.attach_network_invite(
        str(invitation["id"]),
        tailscale_invite_id="invite-123",
        tailscale_invite_url="https://login.tailscale.com/admin/invite/abc",
        onboarding_url="https://join.example.com/#abc",
        actor="owner@example.com",
    )
    member = store.observe_identity("family@example.com", "Family")
    assert store.network_invite_for_member(str(member["id"])) == "invite-123"
