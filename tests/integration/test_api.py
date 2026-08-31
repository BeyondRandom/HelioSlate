from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from helioslate import main as main_module
from helioslate.config import ConfigStore
from helioslate.main import create_app
from helioslate.pvs.credentials import TailscaleOAuthCredentials


def test_loopback_api_exposes_fixture_snapshot_without_secrets(tmp_path: Path) -> None:
    app = create_app(
        config_store=ConfigStore(tmp_path / "config.json"),
        data_dir=tmp_path,
        static_dir=tmp_path / "missing-static",
        run_collector=False,
    )
    with TestClient(app) as client:
        response = client.get("/api/v1/snapshot")
        assert response.status_code == 200
        payload = response.json()
        assert payload["connection"]["mode"] == "fixture"
        assert payload["connection"]["needs_setup"] is True
        assert "credential" not in response.text.casefold()
        assert "authorization" not in response.text.casefold()


def test_cross_origin_mutation_is_rejected(tmp_path: Path) -> None:
    app = create_app(
        config_store=ConfigStore(tmp_path / "config.json"),
        data_dir=tmp_path,
        static_dir=tmp_path / "missing-static",
        run_collector=False,
    )
    with TestClient(app) as client:
        response = client.post(
            "/api/v1/setup/host",
            headers={
                "Origin": "http://attacker.invalid",
                "Host": "attacker.invalid",
            },
            json={"host": "192.168.1.100"},
        )
        assert response.status_code == 403


def test_setup_discovery_returns_only_scanner_candidates(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def fake_discover(host: str) -> list[dict[str, str]]:
        assert host == "192.168.1.100"
        return [{"host": host, "firmware": "2025.01.01.10000"}]

    monkeypatch.setattr(main_module, "discover_pvs", fake_discover)
    app = create_app(
        config_store=ConfigStore(tmp_path / "config.json"),
        data_dir=tmp_path,
        static_dir=tmp_path / "missing-static",
        run_collector=False,
    )
    with TestClient(app) as client:
        response = client.post("/api/v1/setup/discover")
    assert response.status_code == 200
    assert response.json() == {
        "candidates": [
            {"host": "192.168.1.100", "firmware": "2025.01.01.10000"}
        ]
    }


def test_automatic_gateway_credential_is_verified_and_never_returned(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    stored: dict[str, str] = {}

    class FakePublicProbe:
        def __init__(self, host: str) -> None:
            assert host == "192.168.1.100"

        async def owner_credential(self, fingerprint: str, pem: str) -> str:
            assert fingerprint == "approved"
            assert pem == "approved-pem"
            return "A4321"

    class FakeReadOnlyTransport:
        def __init__(self, host: str, credential: str, fingerprint: str, pem: str) -> None:
            assert (host, credential, fingerprint, pem) == (
                "192.168.1.100",
                "A4321",
                "approved",
                "approved-pem",
            )

        async def __aenter__(self) -> "FakeReadOnlyTransport":
            return self

        async def __aexit__(self, *_args: object) -> None:
            return None

        async def read(self, _query: object) -> dict[str, object]:
            return {"values": [{"name": "/sys/info/sw_rev", "value": "61846"}]}

    monkeypatch.setattr(main_module, "PublicPvsProbe", FakePublicProbe)
    monkeypatch.setattr(main_module, "ReadOnlyPvsTransport", FakeReadOnlyTransport)
    monkeypatch.setattr(
        main_module.WindowsCredentialStore,
        "get",
        lambda _self, host: stored.get(host),
    )
    monkeypatch.setattr(
        main_module.WindowsCredentialStore,
        "set",
        lambda _self, host, value: stored.__setitem__(host, value),
    )

    store = ConfigStore(tmp_path / "config.json")
    config = store.load()
    config.approved_fingerprint = "approved"
    config.approved_certificate_pem = "approved-pem"
    store.save(config)
    app = create_app(
        config_store=store,
        data_dir=tmp_path,
        static_dir=tmp_path / "missing-static",
        run_collector=False,
    )
    with TestClient(app) as client:
        response = client.post("/api/v1/setup/credential/automatic")

    assert response.status_code == 200
    assert response.json()["stored"] is True
    assert response.json()["automatic"] is True
    assert stored == {"192.168.1.100": "A4321"}
    assert "A4321" not in response.text
    assert "serial" not in response.text.casefold()


def test_manual_gateway_credential_is_not_stored_until_verified(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    stored: dict[str, str] = {}

    class RejectingTransport:
        def __init__(self, *_args: object) -> None:
            pass

        async def __aenter__(self) -> "RejectingTransport":
            raise RuntimeError("authentication rejected")

        async def __aexit__(self, *_args: object) -> None:
            return None

    monkeypatch.setattr(main_module, "ReadOnlyPvsTransport", RejectingTransport)
    monkeypatch.setattr(
        main_module.WindowsCredentialStore,
        "get",
        lambda _self, host: stored.get(host),
    )
    monkeypatch.setattr(
        main_module.WindowsCredentialStore,
        "set",
        lambda _self, host, value: stored.__setitem__(host, value),
    )

    store = ConfigStore(tmp_path / "config.json")
    config = store.load()
    config.approved_fingerprint = "approved"
    config.approved_certificate_pem = "approved-pem"
    store.save(config)
    app = create_app(
        config_store=store,
        data_dir=tmp_path,
        static_dir=tmp_path / "missing-static",
        run_collector=False,
    )
    with TestClient(app) as client:
        response = client.post(
            "/api/v1/setup/credential",
            json={"credential": "A4321"},
        )

    assert response.status_code == 401
    assert stored == {}
    assert "A4321" not in response.text


def test_tariff_round_trip_is_explicit_and_local(tmp_path: Path) -> None:
    store = ConfigStore(tmp_path / "config.json")
    app = create_app(
        config_store=store,
        data_dir=tmp_path,
        static_dir=tmp_path / "missing-static",
        run_collector=False,
    )
    with TestClient(app) as client:
        response = client.post(
            "/api/v1/settings/tariff",
            json={
                "export_credit_per_kwh": 0.30,
                "import_cost_per_kwh": 0.24,
            },
        )
        assert response.status_code == 200
        assert response.json() == {
            "export_credit_per_kwh": 0.30,
            "import_cost_per_kwh": 0.24,
        }
        assert client.get("/api/v1/settings/tariff").json() == response.json()
    assert store.load().export_credit_per_kwh == 0.30
    assert store.load().import_cost_per_kwh == 0.24


def test_invite_prerequisites_are_checked_before_audit_record(tmp_path: Path) -> None:
    app = create_app(
        config_store=ConfigStore(tmp_path / "config.json"),
        data_dir=tmp_path,
        static_dir=tmp_path / "missing-static",
        run_collector=False,
    )
    app.state.household.bind_owner("owner@example.com", "Owner")
    with TestClient(app) as client:
        response = client.post(
            "/api/v1/household/invitations",
            json={"email": "family@example.com", "display_name": "Family"},
        )
    assert response.status_code == 409
    assert "Paste a Tailscale machine share link" in response.json()["detail"]
    events = [row["event"] for row in app.state.household.audit()]
    assert "invitation_created" not in events
    assert "invitation_cancelled" not in events


def test_scoped_oauth_configuration_replaces_legacy_token(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    oauth_values: dict[str, TailscaleOAuthCredentials] = {}
    legacy_values = {"server": "-".join(["tskey", "api", "legacy", "test"])}

    monkeypatch.setattr(
        main_module.TailscaleOAuthCredentialStore,
        "get",
        lambda _self, server_id: oauth_values.get(server_id),
    )
    monkeypatch.setattr(
        main_module.TailscaleOAuthCredentialStore,
        "set",
        lambda _self, server_id, client_id, client_secret: oauth_values.__setitem__(
            server_id,
            TailscaleOAuthCredentials(client_id.strip(), client_secret.strip()),
        ),
    )
    monkeypatch.setattr(
        main_module.TailscaleOAuthCredentialStore,
        "delete",
        lambda _self, server_id: oauth_values.pop(server_id, None),
    )
    monkeypatch.setattr(
        main_module.TailscaleCredentialStore,
        "get",
        lambda _self, server_id: legacy_values.get(server_id),
    )
    monkeypatch.setattr(
        main_module.TailscaleCredentialStore,
        "delete",
        lambda _self, server_id: legacy_values.pop(server_id, None),
    )

    class FakeOAuthClient:
        def find_device(self, hostname: str) -> dict[str, str]:
            assert hostname == "helioslate.example.ts.net"
            return {"id": "node-oauth-1"}

    def fake_from_oauth(
        _cls: type[Any],
        client_id: str,
        client_secret: str,
        **_kwargs: Any,
    ) -> FakeOAuthClient:
        assert client_id == "oauth-client-id"
        assert client_secret == "-".join(
            ["oauth", "client", "secret", "test", "only", "value"]
        )
        return FakeOAuthClient()

    monkeypatch.setattr(
        main_module.TailscaleApiClient,
        "from_oauth",
        classmethod(fake_from_oauth),
    )

    store = ConfigStore(tmp_path / "config.json")
    config = store.load()
    config.server_id = "server"
    config.tailscale_remote_url = "https://helioslate.example.ts.net"
    store.save(config)
    app = create_app(
        config_store=store,
        data_dir=tmp_path,
        static_dir=tmp_path / "missing-static",
        run_collector=False,
    )
    with TestClient(app) as client:
        response = client.post(
            "/api/v1/integrations/tailscale/oauth",
            json={
                "client_id": "oauth-client-id",
                "client_secret": "oauth-client-secret-test-only-value",
            },
        )
        assert response.status_code == 200
        assert response.json()["auth_method"] == "oauth"
        status = client.get("/api/v1/integrations").json()
    assert status["tailscale_auth_method"] == "oauth"
    assert status["tailscale_api_configured"] is True
    assert status["tailscale_invitation_configured"] is False
    assert legacy_values == {}
    assert store.load().tailscale_device_id == "node-oauth-1"


def test_manual_tailscale_share_creates_invitation_without_api_token(
    tmp_path: Path,
) -> None:
    store = ConfigStore(tmp_path / "config.json")
    config = store.load()
    config.tailscale_remote_url = "https://helioslate.example.ts.net"
    config.onboarding_base_url = "https://join.example.com"
    store.save(config)
    app = create_app(
        config_store=store,
        data_dir=tmp_path,
        static_dir=tmp_path / "missing-static",
        run_collector=False,
    )
    app.state.household.bind_owner("owner@example.com", "Owner")
    with TestClient(app) as client:
        response = client.post(
            "/api/v1/household/invitations",
            json={
                "email": "family@example.com",
                "display_name": "Family",
                "tailscale_share_url": (
                    "https://login.tailscale.com/admin/invite/manual-test"
                ),
            },
        )
    assert response.status_code == 200
    payload = response.json()
    assert payload["invitation"]["network_status"] == "invited"
    assert "https://join.example.com/" in payload["email_draft"]["body"]


def test_host_enables_funnel_and_uses_its_per_host_invitation_url(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    public_url = "https://solar-host.example.ts.net:8443"
    monkeypatch.setattr(
        main_module,
        "enable_onboarding_funnel",
        lambda: {
            "supported": True,
            "enabled": True,
            "dns_name": "solar-host.example.ts.net",
            "url": public_url,
            "local_port": 8767,
            "public_port": 8443,
        },
    )
    store = ConfigStore(tmp_path / "config.json")
    config = store.load()
    config.remote_access_enabled = True
    config.tailscale_remote_url = "https://solar-host.example.ts.net"
    store.save(config)
    app = create_app(
        config_store=store,
        data_dir=tmp_path,
        static_dir=tmp_path / "missing-static",
        run_collector=False,
    )

    with TestClient(app) as client:
        response = client.post("/api/v1/remote/funnel")

    assert response.status_code == 200
    assert response.json()["enabled"] is True
    assert response.json()["url"] == public_url
    saved = store.load()
    assert saved.onboarding_funnel_enabled is True
    assert saved.onboarding_funnel_url == public_url
    assert saved.onboarding_base_url == public_url


def test_funnel_requires_private_host_access_first(tmp_path: Path) -> None:
    app = create_app(
        config_store=ConfigStore(tmp_path / "config.json"),
        data_dir=tmp_path,
        static_dir=tmp_path / "missing-static",
        run_collector=False,
    )
    with TestClient(app) as client:
        response = client.post("/api/v1/remote/funnel")

    assert response.status_code == 409
    assert "private Tailscale dashboard" in response.json()["detail"]


def test_history_series_supports_documented_ranges(tmp_path: Path) -> None:
    app = create_app(
        config_store=ConfigStore(tmp_path / "config.json"),
        data_dir=tmp_path,
        static_dir=tmp_path / "missing-static",
        run_collector=False,
    )
    with TestClient(app) as client:
        for period, bucket_seconds in {
            "day": 60,
            "week": 3600,
            "month": 86400,
            "year": 604800,
        }.items():
            response = client.get(
                "/api/v1/history/series",
                params={"period": period},
            )
            assert response.status_code == 200
            assert response.json()["period"] == period
            assert response.json()["bucket_seconds"] == bucket_seconds

        invalid = client.get(
            "/api/v1/history/series",
            params={"period": "decade"},
        )
        assert invalid.status_code == 422


def test_history_summary_reports_complete_collection(tmp_path: Path) -> None:
    app = create_app(
        config_store=ConfigStore(tmp_path / "config.json"),
        data_dir=tmp_path,
        static_dir=tmp_path / "missing-static",
        run_collector=False,
    )
    with TestClient(app) as client:
        response = client.get("/api/v1/history/summary")

    assert response.status_code == 200
    assert response.json() == {
        "sample_minutes": 0,
        "first_observed_at": None,
        "last_observed_at": None,
    }


def test_history_csv_export_is_downloadable(tmp_path: Path) -> None:
    app = create_app(
        config_store=ConfigStore(tmp_path / "config.json"),
        data_dir=tmp_path,
        static_dir=tmp_path / "missing-static",
        run_collector=False,
    )
    with TestClient(app) as client:
        response = client.get(
            "/api/v1/history/export.csv",
            params={"period": "day"},
        )
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/csv")
    assert "attachment;" in response.headers["content-disposition"]
    assert response.text.startswith("record_type,range,interval_start_local")


def test_host_creates_single_use_pairing_code_and_read_only_client(
    tmp_path: Path,
) -> None:
    app = create_app(
        config_store=ConfigStore(tmp_path / "config.json"),
        data_dir=tmp_path,
        static_dir=tmp_path / "missing-static",
        run_collector=False,
    )
    with TestClient(app) as client:
        status = client.get("/api/v1/node/status")
        assert status.status_code == 200
        assert status.json()["mode"] == "host"

        pairing = client.post("/api/v1/pairing/code")
        assert pairing.status_code == 200
        code = pairing.json()["pairing_code"]

        claim = client.post(
            "/api/v1/pairing/claim",
            json={"pairing_code": code, "client_name": "Family laptop"},
        )
        assert claim.status_code == 202
        request_id = claim.json()["request_id"]
        request_secret = claim.json()["request_secret"]
        access = client.get("/api/v1/household/access").json()
        assert access["requests"][0]["client_name"] == "Family laptop"
        approved = client.post(
            f"/api/v1/household/requests/{request_id}/approve"
        )
        assert approved.status_code == 200
        status = client.get(
            f"/api/v1/pairing/requests/{request_id}/status",
            headers={"X-HelioSlate-Claim": request_secret},
        )
        assert status.status_code == 200
        assert len(status.json()["access_token"]) >= 32
        invalid_status = client.get(
            f"/api/v1/pairing/requests/{request_id}/status",
            headers={"X-HelioSlate-Claim": "wrong-secret"},
        )
        assert invalid_status.status_code == 404

        reused = client.post(
            "/api/v1/pairing/claim",
            json={"pairing_code": code, "client_name": "Impostor"},
        )
        assert reused.status_code == 401
        clients = client.get("/api/v1/node/status").json()["paired_clients"]
        assert clients[0]["name"] == "Family laptop"
        assert "access_token" not in clients[0]
