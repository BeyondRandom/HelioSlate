from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Literal
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field, field_validator

DEFAULT_PVS_HOST = "192.168.1.100"
DEFAULT_ONBOARDING_URL: str | None = None


def default_data_dir() -> Path:
    local_app_data = os.environ.get("LOCALAPPDATA")
    base = Path(local_app_data) if local_app_data else Path.home() / "AppData" / "Local"
    return base / "HelioSlate"


class AppConfig(BaseModel):
    model_config = ConfigDict(validate_assignment=True)

    node_mode: Literal["host", "client"] = "host"
    server_id: str = Field(default_factory=lambda: str(uuid4()))
    server_name: str = Field(default="Home solar", min_length=1, max_length=80)
    lan_port: int = Field(default=8765, ge=1024, le=65535)
    remote_portal_port: int = Field(default=8766, ge=1024, le=65535)
    remote_access_enabled: bool = False
    tailscale_remote_url: str | None = None
    tailscale_device_id: str | None = None
    onboarding_base_url: str | None = DEFAULT_ONBOARDING_URL
    onboarding_funnel_enabled: bool = False
    onboarding_funnel_url: str | None = None
    smtp_host: str | None = None
    smtp_port: int = Field(default=587, ge=1, le=65535)
    smtp_sender: str | None = None
    smtp_use_tls: bool = True
    remote_server_url: str | None = None
    remote_certificate_pem: str | None = None
    pvs_host: str = DEFAULT_PVS_HOST
    approved_fingerprint: str | None = None
    approved_certificate_pem: str | None = None
    certificate_approved_at: str | None = None
    adapter_mode: Literal["fixture", "live"] = "fixture"
    poll_seconds: int = Field(default=10, ge=5, le=300)
    history_enabled: bool = True
    start_with_windows: bool = False
    start_minimized: bool = False
    export_credit_per_kwh: float | None = Field(default=None, ge=0, le=10)
    import_cost_per_kwh: float | None = Field(default=None, ge=0, le=10)
    weather_latitude: float | None = Field(default=None, ge=-90, le=90)
    weather_longitude: float | None = Field(default=None, ge=-180, le=180)
    weather_location_label: str | None = Field(default=None, max_length=100)

    @field_validator("pvs_host")
    @classmethod
    def validate_host(cls, value: str) -> str:
        from helioslate.pvs.policy import validate_private_host

        return validate_private_host(value)

    @field_validator("remote_server_url")
    @classmethod
    def validate_remote_server_url(cls, value: str | None) -> str | None:
        if value is None:
            return None
        from helioslate.network.remote import normalize_server_url

        return normalize_server_url(value)

    @field_validator("onboarding_base_url")
    @classmethod
    def validate_onboarding_base_url(cls, value: str | None) -> str | None:
        if value is None:
            return None
        from urllib.parse import urlparse

        parsed = urlparse(value.strip())
        if parsed.scheme != "https" or not parsed.hostname:
            raise ValueError("The onboarding address must be an HTTPS URL")
        return value.strip().rstrip("/")

    @field_validator("onboarding_funnel_url")
    @classmethod
    def validate_onboarding_funnel_url(cls, value: str | None) -> str | None:
        if value is None:
            return None
        from urllib.parse import urlparse

        parsed = urlparse(value.strip())
        if (
            parsed.scheme != "https"
            or not (parsed.hostname or "").casefold().endswith(".ts.net")
            or parsed.port != 8443
            or parsed.path not in {"", "/"}
            or parsed.params
            or parsed.query
            or parsed.fragment
        ):
            raise ValueError("The invitation helper must use this host's Tailscale Funnel")
        return value.strip().rstrip("/")


class ConfigStore:
    def __init__(self, path: Path | None = None) -> None:
        self.path = path or default_data_dir() / "config.json"

    def load(self) -> AppConfig:
        if not self.path.exists():
            return AppConfig()
        raw = json.loads(self.path.read_text(encoding="utf-8"))
        config = AppConfig.model_validate(raw)
        if "server_id" not in raw:
            self.save(config)
        return config

    def save(self, config: AppConfig) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.path.with_suffix(".tmp")
        temporary.write_text(
            json.dumps(config.model_dump(mode="json"), indent=2) + "\n",
            encoding="utf-8",
        )
        temporary.replace(self.path)
