from __future__ import annotations

import json
import subprocess
from collections.abc import Sequence

import pytest
from fastapi.testclient import TestClient

from helioslate.network import tailscale
from helioslate.network.onboarding import create_onboarding_app


def completed(
    arguments: Sequence[str],
    output: dict[str, object],
) -> subprocess.CompletedProcess[str]:
    return subprocess.CompletedProcess(arguments, 0, json.dumps(output), "")


def tailscale_status() -> dict[str, object]:
    return {
        "Self": {"DNSName": "solar-host.example.ts.net."},
        "CurrentTailnet": {"MagicDNSEnabled": True},
    }


def test_public_helper_is_static_accessible_and_contains_no_solar_api() -> None:
    with TestClient(create_onboarding_app()) as client:
        page = client.get("/")
        script = client.get("/helper.js")
        stylesheet = client.get("/helper.css")

    assert page.status_code == 200
    assert "Do not add a second device" in page.text
    assert "Accept private connection again" in page.text
    assert "This invitation has expired" not in page.text
    assert "Date.now()" not in script.text
    assert "/api/v1/" not in page.text + script.text
    assert "default-src 'none'" in page.headers["content-security-policy"]
    assert script.headers["cache-control"] == "no-store"
    assert stylesheet.status_code == 200
    assert "font-size:calc(1.2rem + 1.5pt)" in stylesheet.text


def test_funnel_status_requires_public_flag_and_exact_loopback_target(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def fake_run(*arguments: str, timeout: int = 20) -> subprocess.CompletedProcess[str]:
        del timeout
        if arguments == ("status", "--json"):
            return completed(arguments, tailscale_status())
        assert arguments == ("funnel", "status", "--json")
        return completed(
            arguments,
            {
                "Web": {
                    "solar-host.example.ts.net:8443": {
                        "Handlers": {"/": {"Proxy": "http://127.0.0.1:8767"}},
                    }
                },
                "AllowFunnel": {"solar-host.example.ts.net:8443": True},
            },
        )

    monkeypatch.setattr(tailscale, "_run_tailscale", fake_run)
    status = tailscale.onboarding_funnel_status()
    assert status["enabled"] is True
    assert status["url"] == "https://solar-host.example.ts.net:8443"


def test_enable_funnel_uses_persistent_background_mode(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    seen: list[tuple[str, ...]] = []

    def fake_run(*arguments: str, timeout: int = 20) -> subprocess.CompletedProcess[str]:
        del timeout
        seen.append(arguments)
        if arguments == ("status", "--json"):
            return completed(arguments, tailscale_status())
        if arguments == ("funnel", "status", "--json"):
            return completed(
                arguments,
                {
                    "Web": {
                        "solar-host.example.ts.net:8443": {
                            "Handlers": {"/": {"Proxy": "http://127.0.0.1:8767"}},
                        }
                    },
                    "AllowFunnel": {"solar-host.example.ts.net:8443": True},
                },
            )
        return subprocess.CompletedProcess(arguments, 0, "Available on the internet", "")

    monkeypatch.setattr(tailscale, "_run_tailscale", fake_run)
    status = tailscale.enable_onboarding_funnel()
    assert status["enabled"] is True
    assert (
        "funnel",
        "--bg",
        "--yes",
        "--https=8443",
        "http://127.0.0.1:8767",
    ) in seen
