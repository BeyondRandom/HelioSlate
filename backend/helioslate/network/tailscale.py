# ruff: noqa: S603
from __future__ import annotations

import json
import os
import re
import subprocess
from pathlib import Path
from urllib.parse import urlparse

from helioslate.network.onboarding import (
    ONBOARDING_FUNNEL_PORT,
    ONBOARDING_LOCAL_PORT,
)

REMOTE_PORTAL_PORT = 8766
ADMIN_MACHINES_URL = "https://login.tailscale.com/admin/machines"
ADMIN_DNS_URL = "https://login.tailscale.com/admin/dns"


class TailscaleFunnelError(RuntimeError):
    def __init__(self, message: str, approval_url: str | None = None) -> None:
        super().__init__(message)
        self.approval_url = approval_url


def tailscale_executable() -> Path | None:
    candidates = [
        Path(os.environ.get("ProgramFiles", r"C:\Program Files"))
        / "Tailscale"
        / "tailscale.exe",
        Path(os.environ.get("LOCALAPPDATA", "")) / "Tailscale" / "tailscale.exe",
    ]
    return next((candidate for candidate in candidates if candidate.is_file()), None)


def tailscale_installed() -> bool:
    return tailscale_executable() is not None


def _run_tailscale(*arguments: str, timeout: int = 20) -> subprocess.CompletedProcess[str]:
    executable = tailscale_executable()
    if executable is None:
        raise TailscaleFunnelError("Install Tailscale on this host computer first.")
    creation_flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
    try:
        return subprocess.run(  # noqa: S603 - fixed executable and fixed argument lists
            [str(executable), *arguments],
            check=False,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            creationflags=creation_flags,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise TailscaleFunnelError("Tailscale did not respond in time.") from exc


def _json_command(*arguments: str) -> dict[str, object]:
    result = _run_tailscale(*arguments)
    if result.returncode != 0:
        detail = (result.stderr or result.stdout).strip()
        raise TailscaleFunnelError(detail or "Tailscale rejected the request.")
    try:
        payload = json.loads(result.stdout)
    except json.JSONDecodeError as exc:
        raise TailscaleFunnelError("Tailscale returned an unreadable status.") from exc
    if not isinstance(payload, dict):
        raise TailscaleFunnelError("Tailscale returned an incomplete status.")
    return payload


def tailscale_dns_name() -> str:
    payload = _json_command("status", "--json")
    self_status = payload.get("Self")
    if not isinstance(self_status, dict):
        raise TailscaleFunnelError("Sign in to Tailscale on this computer first.")
    dns_name = str(self_status.get("DNSName") or "").strip().rstrip(".").casefold()
    if not dns_name.endswith(".ts.net"):
        raise TailscaleFunnelError("Enable MagicDNS and HTTPS in Tailscale first.")
    return dns_name


def onboarding_funnel_url(dns_name: str) -> str:
    hostname = dns_name.strip().rstrip(".").casefold()
    if not hostname.endswith(".ts.net"):
        raise ValueError("Tailscale did not provide a valid HTTPS hostname")
    return f"https://{hostname}:{ONBOARDING_FUNNEL_PORT}"


def onboarding_funnel_status() -> dict[str, object]:
    dns_name = tailscale_dns_name()
    payload = _json_command("funnel", "status", "--json")
    web = payload.get("Web")
    funnel_key = f"{dns_name}:{ONBOARDING_FUNNEL_PORT}"
    entry = web.get(funnel_key) if isinstance(web, dict) else None
    allow_funnel = payload.get("AllowFunnel")
    handlers = entry.get("Handlers") if isinstance(entry, dict) else None
    root = handlers.get("/") if isinstance(handlers, dict) else None
    proxy = root.get("Proxy") if isinstance(root, dict) else None
    enabled = bool(
        isinstance(entry, dict)
        and (
            (isinstance(allow_funnel, dict) and allow_funnel.get(funnel_key) is True)
            or entry.get("AllowFunnel") is True
        )
        and proxy == f"http://127.0.0.1:{ONBOARDING_LOCAL_PORT}"
    )
    return {
        "supported": True,
        "enabled": enabled,
        "dns_name": dns_name,
        "url": onboarding_funnel_url(dns_name),
        "local_port": ONBOARDING_LOCAL_PORT,
        "public_port": ONBOARDING_FUNNEL_PORT,
    }


def enable_onboarding_funnel() -> dict[str, object]:
    dns_name = tailscale_dns_name()
    result = _run_tailscale(
        "funnel",
        "--bg",
        "--yes",
        f"--https={ONBOARDING_FUNNEL_PORT}",
        f"http://127.0.0.1:{ONBOARDING_LOCAL_PORT}",
        timeout=30,
    )
    combined = "\n".join(part for part in (result.stdout, result.stderr) if part).strip()
    if result.returncode != 0:
        match = re.search(r"https://[^\s]+", combined)
        raise TailscaleFunnelError(
            combined or "Tailscale could not enable the public invitation helper.",
            match.group(0).rstrip(".,)") if match else None,
        )
    status = onboarding_funnel_status()
    if not status["enabled"]:
        raise TailscaleFunnelError(
            "Tailscale accepted the command but the public helper is not active yet."
        )
    return {**status, "url": onboarding_funnel_url(dns_name)}


def disable_onboarding_funnel() -> None:
    result = _run_tailscale(
        "funnel",
        f"--https={ONBOARDING_FUNNEL_PORT}",
        "off",
    )
    if result.returncode != 0:
        detail = (result.stderr or result.stdout).strip()
        raise TailscaleFunnelError(detail or "Tailscale could not disable the helper.")


def normalize_remote_url(value: str) -> str:
    parsed = urlparse(value.strip())
    hostname = (parsed.hostname or "").casefold()
    if (
        parsed.scheme != "https"
        or not hostname.endswith(".ts.net")
        or parsed.username
        or parsed.password
        or parsed.port is not None
        or parsed.path not in {"", "/"}
        or parsed.params
        or parsed.query
        or parsed.fragment
    ):
        raise ValueError("Enter the private HTTPS address ending in .ts.net")
    return f"https://{hostname}"


def status_payload(
    *,
    owner: dict[str, object] | None,
    remote_url: str | None,
    enabled: bool,
    onboarding_url: str | None = None,
    funnel_enabled: bool = False,
) -> dict[str, object]:
    dns_name = urlparse(remote_url).hostname if remote_url else None
    return {
        "installed": tailscale_installed(),
        "backend_state": "Configured" if owner else "Setup required",
        "signed_in": owner is not None,
        "login": owner.get("login") if owner else None,
        "display_name": owner.get("display_name") if owner else None,
        "dns_name": dns_name,
        "remote_url": remote_url,
        "serve_configured": enabled,
        "onboarding_url": onboarding_url,
        "funnel_enabled": funnel_enabled,
        "funnel_port": ONBOARDING_FUNNEL_PORT,
        "funnel_command": (
            "tailscale funnel --bg --yes "
            f"--https={ONBOARDING_FUNNEL_PORT} "
            f"http://127.0.0.1:{ONBOARDING_LOCAL_PORT}"
        ),
        "detail": (
            None
            if enabled
            else "Complete Tailscale HTTPS and Serve setup, then enable this portal."
        ),
        "enabled": enabled,
        "admin_machines_url": ADMIN_MACHINES_URL,
        "admin_dns_url": ADMIN_DNS_URL,
        "serve_command": (
            f"tailscale serve --bg http://127.0.0.1:{REMOTE_PORTAL_PORT}"
        ),
    }
