from typing import Literal

from pydantic import BaseModel, Field


class HostRequest(BaseModel):
    host: str


class TrustRequest(BaseModel):
    fingerprint: str = Field(min_length=95, max_length=95)


class CredentialRequest(BaseModel):
    credential: str = Field(min_length=5, max_length=5)


class ModeRequest(BaseModel):
    mode: Literal["fixture", "live"]


class TariffRequest(BaseModel):
    export_credit_per_kwh: float | None = Field(default=None, ge=0, le=10)
    import_cost_per_kwh: float | None = Field(default=None, ge=0, le=10)


class WeatherLocationRequest(BaseModel):
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    label: str = Field(min_length=1, max_length=100)


class HouseholdNameRequest(BaseModel):
    household_name: str = Field(min_length=1, max_length=80)


class NodeHostRequest(BaseModel):
    server_name: str = Field(min_length=1, max_length=80)


class NodeConnectRequest(BaseModel):
    server_url: str
    pairing_code: str = Field(pattern=r"^\d{6}$")
    client_name: str = Field(min_length=1, max_length=80)
    expected_certificate_fingerprint: str = Field(pattern=r"^[0-9a-fA-F]{64}$")


class RemoteServerRequest(BaseModel):
    server_url: str


class PairingClaimRequest(BaseModel):
    pairing_code: str = Field(pattern=r"^\d{6}$")
    client_name: str = Field(min_length=1, max_length=80)


class HouseholdInvitationRequest(BaseModel):
    email: str = Field(min_length=3, max_length=255)
    display_name: str | None = Field(default=None, max_length=160)
    send_email: bool = False
    lifetime_days: int = Field(default=7, ge=1, le=30)
    tailscale_share_url: str | None = Field(default=None, max_length=2048)


class TailscaleIntegrationRequest(BaseModel):
    credential: str = Field(min_length=20, max_length=4096)


class TailscaleOAuthIntegrationRequest(BaseModel):
    client_id: str = Field(min_length=8, max_length=512)
    client_secret: str = Field(min_length=20, max_length=4096)


class ViewerUpdateRequest(BaseModel):
    model_config = {"extra": "forbid"}
    action: Literal["refresh", "link", "email"]
    link_id: str | None = Field(default=None, pattern=r"^[0-9a-f]{16}$")


class EmailIntegrationRequest(BaseModel):
    smtp_host: str = Field(min_length=3, max_length=255)
    smtp_port: int = Field(default=587, ge=1, le=65535)
    sender: str = Field(min_length=3, max_length=255)
    app_password: str = Field(min_length=4, max_length=4096)
    use_tls: bool = True


class RemoteAccessEnableRequest(BaseModel):
    owner_email: str | None = Field(default=None, min_length=3, max_length=255)
    owner_name: str | None = Field(default=None, max_length=160)
    remote_url: str | None = Field(default=None, max_length=320)
