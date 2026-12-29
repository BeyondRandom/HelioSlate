from pathlib import Path
from unittest.mock import patch
from urllib.parse import urlsplit

from fastapi.testclient import TestClient

from helioslate import __version__
from helioslate.config import ConfigStore
from helioslate.main import create_app

OWNER = "owner@example.org"
LOGIN = "viewer@example.org"
PORTAL = "https://solar.example.ts.net"
HEADERS = {"Tailscale-User-Login": LOGIN}


def new_app(path: Path, remote: bool = False):
    return create_app(
        config_store=ConfigStore(path / "config.json"),
        data_dir=path,
        static_dir=path / "site",
        run_collector=False,
        force_remote_portal=remote,
    )


def host(path: Path):
    site = path / "site"
    site.mkdir()
    (site / "index.html").write_text("current dashboard")
    (site / "sw.js").write_text("// current worker")
    app = new_app(path)
    store = app.state.config_store
    config = store.load()
    config.remote_access_enabled = True
    config.tailscale_remote_url = PORTAL
    store.save(config)
    app.state.household.bind_owner(OWNER, "Owner")
    viewer = app.state.household.observe_identity(LOGIN, "Viewer")
    assert app.state.household.decide(viewer["id"], approve=True, actor=OWNER)
    return app, f"/api/v1/household/members/{viewer['id']}/update"


def test_private_links_bypass_stale_pages_but_never_grant_access(tmp_path: Path):
    app, route = host(tmp_path)
    with TestClient(app) as pc, TestClient(new_app(tmp_path, True)) as remote:
        first = pc.post(route, json={"action": "link"}).json()
        second = pc.post(route, json={"action": "link"}).json()
        assert first["url"] != second["url"]
        assert first["url"].startswith(f"{PORTAL}/refresh/{__version__}/")
        assert "@" not in first["url"] and "?" not in first["url"]
        assert first["draft"]["to"] == LOGIN
        assert first["url"] in first["draft"]["body"]
        path = urlsplit(first["url"]).path
        for address in [path, "/", "/sw.js"]:
            response = remote.get(address)
            assert response.status_code == 200
            assert response.headers["cache-control"] == "no-store"
        assert remote.get(path).text == "current dashboard"
        assert remote.get("/api/v1/snapshot").status_code == 401
        assert remote.get("/api/v1/snapshot", headers=HEADERS).status_code == 200
        assert app.state.household.invitations() == []
        for action in ["link", "refresh", "email"]:
            assert remote.post(route, json={"action": action}, headers=HEADERS).status_code == 403
        assert remote.get("/api/v1/remote/session", headers=HEADERS).json()["refresh_id"] is None
        assert pc.post(route, json={"action": "refresh"}).json()["requested"]
        session = remote.get("/api/v1/remote/session", headers=HEADERS).json()
        assert session["app_version"] == __version__
        assert session["refresh_id"] and session["status"] == "approved"
        again = remote.get("/api/v1/remote/session", headers=HEADERS).json()
        assert again["refresh_id"] == session["refresh_id"]
        other = app.state.household.observe_identity("other@example.org", "Other")
        assert app.state.household.decide(other["id"], approve=True, actor=OWNER)
        assert app.state.household.observe_identity("other@example.org", None)["refresh_id"] is None
        assert pc.post(route, json={"action": "refresh"}).status_code == 200
        refreshed = app.state.household.observe_identity(LOGIN, None)
        assert refreshed["refresh_id"] != session["refresh_id"]
        assert app.state.household.revoke(session["id"], actor=OWNER)
        for action in ["link", "refresh", "email"]:
            assert pc.post(route, json={"action": action}).status_code == 404
        assert remote.get("/api/v1/snapshot", headers=HEADERS).status_code == 403
        assert remote.get("/api/v1/remote/session", headers=HEADERS).json()["status"] == "revoked"


def test_update_email_uses_only_approved_address_and_requires_sender(tmp_path: Path):
    app, route = host(tmp_path)
    with (
        TestClient(app) as client,
        patch("helioslate.main.EmailCredentialStore.get", return_value=None) as password,
        patch("helioslate.network.invitations.smtplib.SMTP") as mail,
    ):
        assert client.post(route, json={"action": "email"}).status_code == 409
        config = app.state.config_store.load()
        config.smtp_host = "smtp.example.org"
        config.smtp_sender = OWNER
        app.state.config_store.save(config)
        password.return_value = "test-only"
        bad = {"action": "email", "recipient": "other@example.org"}
        assert client.post(route, json=bad).status_code == 422
        preview = client.post(route, json={"action": "link"}).json()
        mail.assert_not_called()
        send = {"action": "email", "link_id": preview["link_id"]}
        assert client.post(route, json=send).json() == {"sent": True}
        smtp = mail.return_value.__enter__.return_value
        smtp.starttls.assert_called_once()
        smtp.login.assert_called_once_with(OWNER, "test-only")
        smtp.send_message.assert_called_once()
        message = smtp.send_message.call_args.args[0]
        assert message["To"] == LOGIN
        assert preview["url"] in message.get_content()
        assert "test-only" not in message.get_content()
        smtp.send_message.side_effect = RuntimeError("internal SMTP detail")
        error = client.post(route, json={"action": "email"})
        assert error.status_code == 502 and "internal SMTP detail" not in error.text
        config.remote_access_enabled = False
        app.state.config_store.save(config)
        assert client.post(route, json={"action": "link"}).status_code == 409
        config.node_mode = "client"
        app.state.config_store.save(config)
        assert client.post(route, json={"action": "refresh"}).status_code == 403
