from __future__ import annotations

import json
import math
import statistics
from datetime import UTC, datetime
from typing import Any

from helioslate.domain.models import (
    Confidence,
    ConnectionState,
    Device,
    EnergyTotals,
    Freshness,
    GatewayInfo,
    Measurement,
    PowerFlow,
    Snapshot,
    StorageInfo,
)


def flatten_varserver(payload: dict[str, Any]) -> dict[str, Any]:
    values = payload.get("values")
    if isinstance(values, list):
        flattened: dict[str, Any] = {}
        for item in values:
            if isinstance(item, dict) and isinstance(item.get("name"), str):
                flattened[item["name"]] = parse_object_value(item.get("value"))
        return flattened
    return {str(key): parse_object_value(value) for key, value in payload.items()}


def parse_object_value(value: Any) -> Any:
    if isinstance(value, str) and value[:1] in {"{", "["}:
        try:
            return json.loads(value)
        except json.JSONDecodeError:
            return value
    return value


def number(values: dict[str, Any], path: str) -> float | None:
    raw = values.get(path)
    if raw is None:
        return None
    try:
        return float(raw)
    except (TypeError, ValueError):
        return None


def source_time(values: dict[str, Any]) -> datetime | None:
    raw = number(values, "/sys/livedata/time")
    if raw is None:
        return None
    try:
        return datetime.fromtimestamp(raw, tz=UTC)
    except (OSError, OverflowError, ValueError):
        return None


def measurement(
    value: float | None,
    unit: str,
    source: str,
    measured_at: datetime | None,
    *,
    confidence: Confidence = Confidence.DOCUMENTED,
) -> Measurement:
    return Measurement(
        value=value,
        unit=unit,
        source=source,
        measured_at=measured_at,
        freshness=Freshness.LIVE if value is not None else Freshness.UNKNOWN,
        confidence=confidence,
    )


def parse_snapshot(
    host: str,
    fingerprint: str | None,
    gateway_payload: dict[str, Any],
    live_payload: dict[str, Any],
    meter_payload: dict[str, Any],
    inverter_payload: dict[str, Any],
    *,
    latency_ms: float | None = None,
) -> Snapshot:
    gateway_values = flatten_varserver(gateway_payload)
    live_values = flatten_varserver(live_payload)
    meter_values = flatten_varserver(meter_payload)
    inverter_values = flatten_varserver(inverter_payload)
    measured_at = source_time(live_values)

    pv_kw = number(live_values, "/sys/livedata/pv_p")
    home_kw = number(live_values, "/sys/livedata/site_load_p")
    net_kw = number(live_values, "/sys/livedata/net_p")
    solar_w = None if pv_kw is None else max(0.0, pv_kw * 1000)
    home_w = None if home_kw is None else max(0.0, home_kw * 1000)
    grid_import_w = None if net_kw is None else max(0.0, net_kw * 1000)
    grid_export_w = None if net_kw is None else max(0.0, -net_kw * 1000)
    self_consumed_w = (
        None
        if solar_w is None or grid_export_w is None
        else max(0.0, solar_w - grid_export_w)
    )
    if (
        solar_w is None
        or home_w is None
        or grid_import_w is None
        or grid_export_w is None
    ):
        balance_error = None
    else:
        balance_error = home_w - (solar_w + grid_import_w - grid_export_w)

    meters = parse_devices(meter_values, "meter")
    inverters = parse_devices(inverter_values, "inverter")
    storage = parse_storage(live_values)
    classify_inverter_performance(inverters, solar_w)
    known_paths = {
        "/sys/livedata/time",
        "/sys/livedata/pv_p",
        "/sys/livedata/pv_en",
        "/sys/livedata/net_p",
        "/sys/livedata/net_en",
        "/sys/livedata/site_load_p",
        "/sys/livedata/site_load_en",
        "/sys/livedata/ess_p",
        "/sys/livedata/ess_en",
        "/sys/livedata/soc",
        "/sys/livedata/backupTimeRemaining",
        "/sys/livedata/midstate",
    }

    return Snapshot(
        flow=PowerFlow(
            solar_w=measurement(solar_w, "W", "/sys/livedata/pv_p", measured_at),
            home_w=measurement(
                home_w, "W", "/sys/livedata/site_load_p", measured_at
            ),
            grid_import_w=measurement(
                grid_import_w, "W", "/sys/livedata/net_p", measured_at
            ),
            grid_export_w=measurement(
                grid_export_w, "W", "/sys/livedata/net_p", measured_at
            ),
            self_consumed_w=measurement(
                self_consumed_w,
                "W",
                "derived:pv_p-grid_export",
                measured_at,
                confidence=Confidence.DERIVED,
            ),
            balance_error_w=balance_error,
        ),
        energy=EnergyTotals(
            solar_kwh=number(live_values, "/sys/livedata/pv_en"),
            home_kwh=number(live_values, "/sys/livedata/site_load_en"),
            imported_kwh=None,
            exported_kwh=None,
        ),
        gateway=GatewayInfo(
            model=str(gateway_values.get("/sys/info/model") or "SunPower PVS6"),
            firmware=string_or_none(gateway_values.get("/sys/info/sw_rev")),
            hardware_revision=string_or_none(gateway_values.get("/sys/info/hwrev")),
            address=host,
            fingerprint_suffix=fingerprint[-17:] if fingerprint else None,
            authenticated=True,
        ),
        connection=ConnectionState(
            state="live",
            message="Live, authenticated PVS data",
            last_success_at=datetime.now(UTC),
            latency_ms=latency_ms,
            mode="live",
        ),
        meters=meters,
        inverters=inverters,
        storage=storage,
        raw_unknown_paths=sorted(set(live_values) - known_paths),
    )


def parse_storage(values: dict[str, Any]) -> StorageInfo:
    """Normalize optional PVS storage telemetry without inventing a battery.

    Some no-storage gateways expose zero-filled ESS fields. Those placeholders are
    not affirmative hardware evidence, so a battery is detected only when at least
    one reading is non-zero or the gateway reports a meaningful storage state.
    """

    power_kw = finite_number(values.get("/sys/livedata/ess_p"))
    energy_kwh = nonnegative_number(values.get("/sys/livedata/ess_en"))
    state_of_charge = bounded_number(values.get("/sys/livedata/soc"), 0, 100)
    backup_minutes = nonnegative_number(
        values.get("/sys/livedata/backupTimeRemaining")
    )
    state = string_or_none(values.get("/sys/livedata/midstate"))
    state = state.strip() if state else None
    meaningful_state = state is not None and state.casefold() not in {
        "",
        "0",
        "none",
        "null",
        "unknown",
        "unavailable",
        "not available",
    }
    detected = bool(
        meaningful_state
        or (power_kw is not None and power_kw != 0)
        or (energy_kwh is not None and energy_kwh > 0)
        or (state_of_charge is not None and state_of_charge > 0)
        or (backup_minutes is not None and backup_minutes > 0)
    )
    if not detected:
        return StorageInfo()
    return StorageInfo(
        detected=True,
        power_w=power_kw * 1000 if power_kw is not None else None,
        energy_kwh=energy_kwh,
        state_of_charge_percent=state_of_charge,
        backup_minutes=backup_minutes,
        state=state if meaningful_state else None,
    )


def parse_devices(values: dict[str, Any], kind: str) -> list[Device]:
    grouped: dict[str, dict[str, Any]] = {}
    for path, raw in values.items():
        parts = path.strip("/").split("/")
        if len(parts) == 5 and parts[:3] == ["sys", "devices", kind]:
            grouped.setdefault(parts[3], {})[parts[4].casefold()] = raw
        elif (
            len(parts) == 5
            and parts[:2] == ["sys", "devices"]
            and parts[3:] == [kind, "data"]
            and isinstance(raw, dict)
        ):
            grouped[parts[2]] = {
                str(field).casefold(): value for field, value in raw.items()
            }

    devices: list[Device] = []
    for device_id, raw in grouped.items():
        measured_at = parse_iso(raw.get("msmteps"))
        power_key = "p3phsumkw" if kind == "meter" else "pmppt1kw"
        energy_key = "netltea3phsumkwh" if kind == "meter" else "ltea3phsumkwh"
        serial = string_or_none(raw.get("sn"))
        devices.append(
            Device(
                id=device_id,
                kind=kind,
                model=string_or_none(raw.get("prodmdlnm")),
                serial_masked=mask_identifier(serial),
                power_w=scaled_number(raw.get(power_key), 1000),
                energy_kwh=scaled_number(raw.get(energy_key), 1),
                voltage_v=first_number(raw, "vln3phavgv", "v12v"),
                frequency_hz=scaled_number(raw.get("freqhz"), 1),
                temperature_c=scaled_number(raw.get("thtsnkdegc"), 1),
                measured_at=measured_at,
                freshness=Freshness.LIVE,
                state="reporting",
            )
        )
    return devices


def classify_inverter_performance(devices: list[Device], solar_w: float | None) -> None:
    values = [device.power_w for device in devices if device.power_w is not None]
    if solar_w is None or solar_w < 500 or len(values) < 3:
        for device in devices:
            device.state = "nighttime" if not solar_w else "insufficient-data"
        return
    median = statistics.median(values)
    if median <= 0:
        return
    for device in devices:
        if device.power_w is None:
            device.state = "stale"
            continue
        device.relative_performance = device.power_w / median
        if device.relative_performance >= 0.8:
            device.state = "healthy"
        elif device.relative_performance >= 0.6:
            device.state = "watch"
        else:
            device.state = "possible-underperformance"


def scaled_number(value: Any, scale: float) -> float | None:
    try:
        return float(value) * scale
    except (TypeError, ValueError):
        return None


def finite_number(value: Any) -> float | None:
    parsed = scaled_number(value, 1)
    return parsed if parsed is not None and math.isfinite(parsed) else None


def nonnegative_number(value: Any) -> float | None:
    parsed = finite_number(value)
    return parsed if parsed is not None and parsed >= 0 else None


def bounded_number(value: Any, minimum: float, maximum: float) -> float | None:
    parsed = finite_number(value)
    return parsed if parsed is not None and minimum <= parsed <= maximum else None


def first_number(values: dict[str, Any], *keys: str) -> float | None:
    for key in keys:
        value = scaled_number(values.get(key), 1)
        if value is not None:
            return value
    return None


def string_or_none(value: Any) -> str | None:
    return None if value is None else str(value)


def mask_identifier(value: str | None) -> str | None:
    if not value:
        return None
    return f"••••{value[-4:]}"


def parse_iso(value: Any) -> datetime | None:
    if not isinstance(value, str):
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
