from __future__ import annotations

import math
import time
from datetime import UTC, datetime, timedelta
from typing import Protocol

from helioslate.config import AppConfig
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
)
from helioslate.pvs.credentials import CredentialStore
from helioslate.pvs.parsers import parse_snapshot
from helioslate.pvs.policy import (
    CACHE_INVERTERS,
    CACHE_LIVE,
    CACHE_METERS,
    ReadQuery,
)
from helioslate.pvs.transport import ReadOnlyPvsTransport


class SnapshotAdapter(Protocol):
    async def snapshot(self) -> Snapshot: ...


class FixtureAdapter:
    """A clearly labeled deterministic fixture used before live setup is complete."""

    def __init__(self, host: str) -> None:
        self.host = host
        self.started = time.monotonic()

    async def snapshot(self) -> Snapshot:
        now = datetime.now(UTC)
        pulse = math.sin((time.monotonic() - self.started) / 18)
        solar = 5480 + pulse * 210
        home = 2140 + math.sin((time.monotonic() - self.started) / 9) * 120
        exported = max(0.0, solar - home)
        source = "fixture:daylight-export"

        def m(value: float) -> Measurement:
            return Measurement(
                value=round(value, 1),
                unit="W",
                source=source,
                measured_at=now,
                freshness=Freshness.LIVE,
                confidence=Confidence.FIXTURE,
            )

        inverter_values = [301, 306, 298, 311, 304, 299, 308, 295, 302, 307, 300, 305]
        inverters = [
            Device(
                id=str(21 + index),
                kind="inverter",
                model="AC Module",
                serial_masked=f"••••{3100 + index}",
                power_w=value + pulse * 6,
                energy_kwh=684.2 + index * 7.1,
                voltage_v=249.2 + (index % 3) * 0.4,
                frequency_hz=60.01,
                temperature_c=38 + (index % 4),
                measured_at=now - timedelta(seconds=index % 3),
                freshness=Freshness.LIVE,
                relative_performance=value / 303,
                state="healthy",
            )
            for index, value in enumerate(inverter_values)
        ]
        return Snapshot(
            flow=PowerFlow(
                solar_w=m(solar),
                home_w=m(home),
                grid_import_w=m(0),
                grid_export_w=m(exported),
                self_consumed_w=m(home),
                balance_error_w=0,
            ),
            energy=EnergyTotals(
                solar_kwh=34.8,
                home_kwh=21.6,
                imported_kwh=4.2,
                exported_kwh=17.4,
            ),
            gateway=GatewayInfo(
                firmware="demo-6.x",
                hardware_revision="6.x",
                address=self.host,
                authenticated=False,
            ),
            connection=ConnectionState(
                state="demo",
                message="Preview data — finish PVS setup for live measurements",
                last_success_at=now,
                latency_ms=None,
                mode="fixture",
                needs_setup=True,
            ),
            meters=[
                Device(
                    id="11",
                    kind="meter",
                    model="Production meter",
                    serial_masked="••••demo",
                    power_w=solar,
                    voltage_v=248.3,
                    frequency_hz=60.01,
                    measured_at=now,
                    freshness=Freshness.LIVE,
                    state="fixture",
                )
            ],
            inverters=inverters,
            warnings=["Preview values are synthetic and are never stored as live history."],
        )


class LiveAdapter:
    def __init__(self, config: AppConfig, credentials: CredentialStore) -> None:
        self.config = config
        self.credentials = credentials

    async def snapshot(self) -> Snapshot:
        credential = self.credentials.get(self.config.pvs_host)
        if not credential:
            raise RuntimeError("No PVS owner credential is stored")
        if not self.config.approved_fingerprint or not self.config.approved_certificate_pem:
            raise RuntimeError("The PVS certificate has not been approved")
        started = time.monotonic()
        async with ReadOnlyPvsTransport(
            self.config.pvs_host,
            credential,
            self.config.approved_fingerprint,
            self.config.approved_certificate_pem,
        ) as transport:
            gateway = await transport.read(
                ReadQuery.names(
                    "/sys/info/model",
                    "/sys/info/hwrev",
                    "/sys/info/sw_rev",
                )
            )
            live = await transport.read(
                ReadQuery.match("livedata", cache_id=CACHE_LIVE)
            )
            meters = await transport.read_optional_match(
                ReadQuery.match("meter", cache_id=CACHE_METERS)
            )
        # Observed firmware returns 401 on a fourth read in the same login.
        # Keep optional inverter discovery in a fresh short-lived session.
        async with ReadOnlyPvsTransport(
            self.config.pvs_host,
            credential,
            self.config.approved_fingerprint,
            self.config.approved_certificate_pem,
        ) as transport:
            inverters = await transport.read_optional_match(
                ReadQuery.match("inverter", cache_id=CACHE_INVERTERS)
            )
        return parse_snapshot(
            self.config.pvs_host,
            self.config.approved_fingerprint,
            gateway,
            live,
            meters,
            inverters,
            latency_ms=(time.monotonic() - started) * 1000,
        )
