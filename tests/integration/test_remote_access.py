from pathlib import Path

from fastapi.testclient import TestClient

from helioslate.config import ConfigStore
from helioslate.main import create_app

IDENTITY_HEADERS = {
    "Tailscale-User-Login": "viewer@example.com",
    "Tailscale-User-Name": "Family Viewer",
}
DEVICE_HEADERS = {
    "X-HelioSlate-Device-Id": "0cfeb797-207a-42df-966a-bfef55ccbe57",
    "X-HelioSlate-Device-Label": "iPhone - Safari",
}


def remote_app(tmp_path: Path):
    return create_app(
        config_store=ConfigStore(tmp_path / "config.json"),
        data_dir=tmp_path,
        static_dir=tmp_path / "missing-static",
        run_collector=False,
        force_remote_portal=True,
    )


def test_remote_portal_returns_no_telemetry_before_owner_approval(
    tmp_path: Path,
) -> None:
    app = remote_app(tmp_path)
    app.state.household.bind_owner("owner@example.com", "Owner")
    app.state.household.invite(
        "viewer@example.com",
        "Family Viewer",
        actor="owner@example.com",
    )

    with TestClient(app) as client:
        missing_identity = client.get("/api/v1/remote/session")
        assert missing_identity.status_code == 401

        session = client.get("/api/v1/remote/session", headers=IDENTITY_HEADERS)
        assert session.status_code == 200
        assert session.json()["status"] == "pending"

        snapshot = client.get("/api/v1/snapshot", headers=IDENTITY_HEADERS)
        assert snapshot.status_code == 403
        assert "solar_w" not in snapshot.text


def test_approved_remote_identity_is_read_only_and_revocation_is_immediate(
    tmp_path: Path,
) -> None:
    app = remote_app(tmp_path)
    app.state.household.bind_owner("owner@example.com", "Owner")
    pending = app.state.household.observe_identity(
        "viewer@example.com",
        "Family Viewer",
    )
    assert app.state.household.decide(
        pending["id"],
        approve=True,
        actor="owner@example.com",
    )

    with TestClient(app) as client:
        snapshot = client.get("/api/v1/snapshot", headers=IDENTITY_HEADERS)
        assert snapshot.status_code == 200
        panels = client.get("/api/v1/panels", headers=IDENTITY_HEADERS)
        assert panels.status_code == 200
        panel_series = client.get(
            "/api/v1/panels/series?period=day",
            headers=IDENTITY_HEADERS,
        )
        assert panel_series.status_code == 200
        household = client.get("/api/v1/household/access", headers=IDENTITY_HEADERS)
        assert household.status_code == 403

        mutation = client.post(
            "/api/v1/collection/pause",
            headers=IDENTITY_HEADERS,
        )
        assert mutation.status_code == 403

        assert app.state.household.revoke(
            pending["id"],
            actor="owner@example.com",
        )
        revoked = client.get("/api/v1/snapshot", headers=IDENTITY_HEADERS)
        assert revoked.status_code == 403


def test_owner_phone_is_recorded_as_a_connected_dashboard(tmp_path: Path) -> None:
    app = remote_app(tmp_path)
    app.state.household.bind_owner("owner@example.com", "Solar Owner")
    headers = {
        "Tailscale-User-Login": "owner@example.com",
        "Tailscale-User-Name": "Solar Owner",
        **DEVICE_HEADERS,
    }

    with TestClient(app) as client:
        response = client.get("/api/v1/remote/session", headers=headers)

    assert response.status_code == 200
    assert response.json()["dashboard_session"]["device_label"] == "iPhone - Safari"
    dashboards = app.state.household.dashboard_sessions()
    assert len(dashboards) == 1
    assert dashboards[0]["login"] == "owner@example.com"
    assert dashboards[0]["role"] == "owner"
    assert dashboards[0]["active"] is True


def test_tailscale_identity_headers_are_ignored_outside_remote_portal(
    tmp_path: Path,
) -> None:
    app = create_app(
        config_store=ConfigStore(tmp_path / "config.json"),
        data_dir=tmp_path,
        static_dir=tmp_path / "missing-static",
        run_collector=False,
    )
    app.state.household.bind_owner("owner@example.com", "Owner")
    pending = app.state.household.observe_identity(
        "viewer@example.com",
        "Family Viewer",
    )
    assert app.state.household.decide(
        pending["id"],
        approve=True,
        actor="owner@example.com",
    )

    with TestClient(app, client=("192.168.50.20", 50000)) as client:
        response = client.get("/api/v1/snapshot", headers=IDENTITY_HEADERS)
        assert response.status_code == 401


def test_cgnat_source_does_not_bypass_lan_policy(tmp_path: Path) -> None:
    app = create_app(
        config_store=ConfigStore(tmp_path / "config.json"),
        data_dir=tmp_path,
        static_dir=tmp_path / "missing-static",
        run_collector=False,
    )
    with TestClient(app, client=("100.64.10.20", 50000)) as client:
        response = client.get("/api/v1/snapshot", headers=IDENTITY_HEADERS)
        assert response.status_code == 403
