import asyncio
import socket
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Event, Lock
from unittest.mock import patch

from fastapi.testclient import TestClient

from helioslate.config import ConfigStore
from helioslate.launcher import find_loopback_port
from helioslate.main import create_app
from helioslate.services.adapters import FixtureAdapter


def dashboard(path: Path, remote: bool = False):
    return create_app(
        config_store=ConfigStore(path / "config.json"),
        data_dir=path,
        static_dir=path / "static",
        run_collector=False,
        force_remote_portal=remote,
    )


def test_reports_are_shared_and_cannot_starve_access_or_day_totals(tmp_path: Path):
    app = dashboard(tmp_path)
    history = app.state.history
    guard = Lock()
    started = Event()
    release = Event()
    calls = []
    original = history.ledger

    def delayed(period):
        if period != "day":
            with guard:
                calls.append(period)
                if len(calls) >= 2:
                    started.set()
            release.wait(timeout=10)
        return original(period)

    with (
        patch.object(history, "ledger", delayed),
        TestClient(app) as client,
        ThreadPoolExecutor(max_workers=24) as workers,
    ):
        tasks = [
            workers.submit(client.get, "/api/v1/history/ledger" + suffix)
            for suffix in ["", "?period=year", "?period=month"] * 8
        ]
        try:
            assert started.wait(timeout=5)
            assert client.get("/api/v1/remote/session").json()["status"] == "approved"
            short = client.get("/api/v1/history/ledger?period=day")
            assert list(short.json()["periods"]) == ["day"]
            assert len(calls) == 2
        finally:
            release.set()
        assert all(t.result(timeout=5).status_code == 200 for t in tasks)
        assert len(calls) == 3
        assert client.get("/api/v1/history/ledger?period=invalid").status_code == 422


def test_install_assets_have_separate_budget_and_cached_reads_require_approval(tmp_path: Path):
    site = tmp_path / "static"
    assets = site / "assets"
    assets.mkdir(parents=True)
    (assets / "day-12345678.webp").write_bytes(b"image")
    (site / "index.html").write_text("current package")
    app = dashboard(tmp_path, remote=True)
    owner = "owner@example.org"
    login = "viewer@example.org"
    headers = {"Tailscale-User-Login": login}
    app.state.household.bind_owner(owner, None)
    viewer = app.state.household.observe_identity(login, None)
    app.state.household.decide(viewer["id"], approve=True, actor=owner)
    with TestClient(app, headers=headers) as client:
        for _ in range(65):
            response = client.get("/assets/day-12345678.webp")
            assert "immutable" in response.headers["cache-control"]
        assert client.get("/install").headers["cache-control"] == "no-store"
        assert client.get("/api/v1/remote/session").status_code == 200
        url = "/api/v1/history/ledger?period=day"
        response = client.get(url)
        assert response.status_code == 200
        assert response.headers["cache-control"] == "no-store"
        assert app.state.household.revoke(viewer["id"], actor=owner)
        assert client.get(url).status_code == 403


async def test_collector_wakes_a_waiter_from_another_thread(tmp_path: Path):
    collector = dashboard(tmp_path).state.collector
    snapshot = await FixtureAdapter("192.168.1.100").snapshot()
    channel = collector.subscribe()
    waiter = asyncio.create_task(channel.get())
    await asyncio.sleep(0)
    await asyncio.to_thread(collector._publish, snapshot)
    assert await asyncio.wait_for(waiter, timeout=2) is snapshot
    collector.unsubscribe(channel)


def test_launcher_reuses_available_port_and_falls_back_if_busy():
    port = find_loopback_port()
    assert find_loopback_port(port) == port
    with socket.socket() as occupied:
        occupied.bind(("127.0.0.1", port))
        occupied.listen()
        assert find_loopback_port(port) != port
