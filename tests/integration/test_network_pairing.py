import asyncio
import socket
import threading
from pathlib import Path

import uvicorn
from fastapi.testclient import TestClient

from helioslate.config import ConfigStore
from helioslate.main import create_app
from helioslate.network.remote import (
    RemoteServerClient,
    certificate_identity,
    claim_remote_server,
)
from helioslate.network.tls import ensure_server_certificate


def available_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
        listener.bind(("127.0.0.1", 0))
        return int(listener.getsockname()[1])


async def test_paired_client_reads_host_through_pinned_tls(tmp_path: Path) -> None:
    config_store = ConfigStore(tmp_path / "config.json")
    config = config_store.load()
    port = available_port()
    config.lan_port = port
    config_store.save(config)
    certificate_path, key_path, expected_fingerprint = ensure_server_certificate(
        tmp_path / "network",
        config.server_id,
    )
    app = create_app(
        config_store=config_store,
        data_dir=tmp_path,
        static_dir=tmp_path / "missing-static",
        run_collector=False,
    )
    with TestClient(app) as local:
        code = local.post("/api/v1/pairing/code").json()["pairing_code"]

    server = uvicorn.Server(
        uvicorn.Config(
            app,
            host="127.0.0.1",
            port=port,
            lifespan="off",
            log_level="warning",
            ssl_certfile=str(certificate_path),
            ssl_keyfile=str(key_path),
        )
    )
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    for _ in range(50):
        if server.started:
            break
        await asyncio.sleep(0.05)

    server_url = f"https://127.0.0.1:{port}"
    try:
        certificate_pem, fingerprint = certificate_identity(server_url)
        assert fingerprint == expected_fingerprint
        claim_task = asyncio.create_task(
            claim_remote_server(
                server_url,
                certificate_pem,
                code,
                "Test dashboard",
                expected_fingerprint,
                wait_seconds=20,
            )
        )
        for _ in range(50):
            requests = await asyncio.to_thread(app.state.pairing.requests)
            if requests:
                break
            await asyncio.sleep(0.05)
        assert requests
        assert await asyncio.to_thread(
            app.state.pairing.decide,
            requests[0]["id"],
            approve=True,
        )
        claim = await claim_task
        token = claim["access_token"]
        assert isinstance(token, str)
        remote = RemoteServerClient(server_url, certificate_pem, token)
        status = await remote.request_json("/api/v1/node/status")
        assert isinstance(status, dict)
        assert status["server_id"] == config.server_id
    finally:
        server.should_exit = True
        thread.join(timeout=5)
