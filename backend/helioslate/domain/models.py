from __future__ import annotations

from datetime import UTC, datetime
from enum import StrEnum

from pydantic import BaseModel, Field


class Freshness(StrEnum):
    LIVE = "live"
    STALE = "stale"
    OFFLINE = "offline"
    UNKNOWN = "unknown"


class Confidence(StrEnum):
    MEASURED = "measured"
    DOCUMENTED = "documented"
    DERIVED = "derived"
    FIXTURE = "fixture"
    UNKNOWN = "unknown"


class Measurement(BaseModel):
    value: float | None
    unit: str
    source: str
    measured_at: datetime | None = None
    freshness: Freshness = Freshness.UNKNOWN
    confidence: Confidence = Confidence.UNKNOWN


class PowerFlow(BaseModel):
    solar_w: Measurement
    home_w: Measurement
    grid_import_w: Measurement
    grid_export_w: Measurement
    self_consumed_w: Measurement
    balance_error_w: float | None = None


class EnergyTotals(BaseModel):
    solar_kwh: float | None = None
    home_kwh: float | None = None
    imported_kwh: float | None = None
    exported_kwh: float | None = None


class StorageInfo(BaseModel):
    detected: bool = False
    power_w: float | None = None
    energy_kwh: float | None = None
    state_of_charge_percent: float | None = None
    backup_minutes: float | None = None
    state: str | None = None


class GatewayInfo(BaseModel):
    model: str = "SunPower PVS6"
    firmware: str | None = None
    hardware_revision: str | None = None
    address: str
    fingerprint_suffix: str | None = None
    authenticated: bool = False


class Device(BaseModel):
    id: str
    kind: str
    model: str | None = None
    serial_masked: str | None = None
    power_w: float | None = None
    energy_kwh: float | None = None
    voltage_v: float | None = None
    frequency_hz: float | None = None
    temperature_c: float | None = None
    measured_at: datetime | None = None
    freshness: Freshness = Freshness.UNKNOWN
    relative_performance: float | None = None
    state: str = "unknown"


class ConnectionState(BaseModel):
    state: str
    message: str
    last_success_at: datetime | None = None
    latency_ms: float | None = None
    mode: str
    needs_setup: bool = False


class Snapshot(BaseModel):
    generated_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    flow: PowerFlow
    energy: EnergyTotals = Field(default_factory=EnergyTotals)
    gateway: GatewayInfo
    connection: ConnectionState
    meters: list[Device] = Field(default_factory=list)
    inverters: list[Device] = Field(default_factory=list)
    storage: StorageInfo = Field(default_factory=StorageInfo)
    warnings: list[str] = Field(default_factory=list)
    raw_unknown_paths: list[str] = Field(default_factory=list)
