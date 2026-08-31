import csv
import sqlite3
from datetime import UTC, datetime, timedelta
from io import StringIO
from pathlib import Path

import pytest

from helioslate.services.adapters import FixtureAdapter
from helioslate.storage.history import HistoryStore


def test_existing_panel_inventory_is_migrated_for_lifetime_energy(
    tmp_path: Path,
) -> None:
    path = tmp_path / "history.db"
    with sqlite3.connect(path) as connection:
        connection.execute(
            """
            CREATE TABLE panel_inventory (
                id VARCHAR(160) PRIMARY KEY,
                model VARCHAR(160),
                serial_masked VARCHAR(160),
                last_seen_at DATETIME NOT NULL,
                last_temperature_c FLOAT
            )
            """
        )

    store = HistoryStore(path)
    with store.engine.connect() as connection:
        columns = {
            row[1]
            for row in connection.exec_driver_sql(
                "PRAGMA table_info(panel_inventory)"
            )
        }
    assert "last_energy_kwh" in columns


async def test_fixture_data_is_never_persisted_as_live_history(tmp_path: Path) -> None:
    store = HistoryStore(tmp_path / "history.db")
    snapshot = await FixtureAdapter("192.168.1.100").snapshot()
    store.record(snapshot)
    assert store.recent() == []


async def test_live_energy_uses_only_observed_sample_interval(tmp_path: Path) -> None:
    store = HistoryStore(tmp_path / "history.db")
    snapshot = await FixtureAdapter("192.168.1.100").snapshot()
    snapshot.connection.mode = "live"
    snapshot.connection.state = "live"
    snapshot.flow.solar_w.value = 3600
    snapshot.flow.home_w.value = 1800
    snapshot.flow.grid_import_w.value = 0
    snapshot.flow.grid_export_w.value = 1800
    start = datetime.now(UTC).replace(second=5, microsecond=0)
    snapshot.generated_at = start
    store.record(snapshot)
    snapshot.generated_at = start + timedelta(seconds=10)
    store.record(snapshot)

    samples = store.recent()
    assert len(samples) == 1
    assert samples[0]["coverage_seconds"] == 10
    day = store.ledger()["periods"]["day"]
    assert day["solar_kwh"] == pytest.approx(0.01)
    assert day["home_kwh"] == pytest.approx(0.005)
    assert day["grid_export_kwh"] == pytest.approx(0.005)


async def test_collection_summary_counts_all_stored_minutes(tmp_path: Path) -> None:
    store = HistoryStore(tmp_path / "history.db")
    snapshot = await FixtureAdapter("192.168.1.100").snapshot()
    snapshot.connection.mode = "live"
    snapshot.connection.state = "live"
    start = datetime.now(UTC).replace(second=5, microsecond=0) - timedelta(days=3)

    for offset in (0, 1, 2, 3_000):
        snapshot.generated_at = start + timedelta(minutes=offset)
        store.record(snapshot)

    summary = store.collection_summary()
    assert summary["sample_minutes"] == 4
    assert summary["first_observed_at"] == start.replace(second=0).isoformat()
    assert summary["last_observed_at"] == (
        start + timedelta(minutes=3_000)
    ).replace(second=0).isoformat()


async def test_panel_inventory_persists_and_series_compares_aligned_median(
    tmp_path: Path,
) -> None:
    store = HistoryStore(tmp_path / "history.db")
    snapshot = await FixtureAdapter("192.168.1.100").snapshot()
    snapshot.connection.mode = "live"
    snapshot.connection.state = "live"
    snapshot.inverters = snapshot.inverters[:2]
    snapshot.inverters[0].power_w = 100
    snapshot.inverters[1].power_w = 300
    snapshot.inverters[0].energy_kwh = 812.5
    snapshot.inverters[0].temperature_c = 43.25
    store.record(snapshot)

    panel_series = store.panel_series()
    devices = panel_series["devices"]
    assert isinstance(devices, list)
    assert len(devices) == 2
    assert devices[0]["points"][0]["median_w"] == 200
    assert devices[0]["relative_yield"] == pytest.approx(0.5)
    assert devices[1]["relative_yield"] == pytest.approx(1.5)
    assert devices[0]["observed_wh"] == pytest.approx(100 / 60)
    assert devices[0]["median_wh"] == pytest.approx(200 / 60)
    assert devices[0]["comparison_minutes"] == 1

    snapshot.inverters = []
    store.hydrate_inverters(snapshot)
    assert len(snapshot.inverters) == 2
    assert all(device.power_w is None for device in snapshot.inverters)
    assert all(device.state in {"stale", "offline"} for device in snapshot.inverters)
    assert snapshot.inverters[0].energy_kwh == 812.5
    assert snapshot.inverters[0].temperature_c == 43.25


async def test_panel_performance_tracks_relative_yield_and_30_day_pace(
    tmp_path: Path,
) -> None:
    store = HistoryStore(tmp_path / "history.db")
    snapshot = await FixtureAdapter("192.168.1.100").snapshot()
    snapshot.connection.mode = "live"
    snapshot.connection.state = "live"
    snapshot.inverters = snapshot.inverters[:2]
    snapshot.inverters[0].power_w = 100
    snapshot.inverters[1].power_w = 300
    bucket_anchor = datetime.now(UTC) - timedelta(minutes=30)
    start = bucket_anchor.replace(
        minute=(bucket_anchor.minute // 15) * 15 + 1,
        second=5,
        microsecond=0,
    )
    for minute in range(5):
        snapshot.generated_at = start + timedelta(minutes=minute)
        store.record(snapshot)

    result = store.panel_performance("day")
    assert result["period"] == "day"
    assert result["bucket_seconds"] == 15 * 60
    devices = result["devices"]
    assert isinstance(devices, list)
    assert len(devices) == 2
    assert devices[0]["rolling_24h_kwh"] == pytest.approx(100 / 60 / 1000 * 5)
    assert devices[0]["thirty_day_pace_kwh"] == pytest.approx(
        100 / 60 / 1000 * 5 * 30
    )
    assert devices[0]["range_relative_yield_percent"] == pytest.approx(50)
    assert devices[1]["range_relative_yield_percent"] == pytest.approx(150)
    comparable_points = [
        point
        for point in devices[0]["points"]
        if point["relative_yield_percent"] is not None
    ]
    assert comparable_points[0]["relative_yield_percent"] == pytest.approx(50)
    assert devices[0]["rolling_24h_sample_minutes"] == 5


async def test_panel_performance_uses_stable_long_range_yield_buckets(
    tmp_path: Path,
) -> None:
    store = HistoryStore(tmp_path / "history.db")
    snapshot = await FixtureAdapter("192.168.1.100").snapshot()
    snapshot.connection.mode = "live"
    snapshot.connection.state = "live"
    snapshot.inverters = snapshot.inverters[:2]
    start = datetime.now(UTC).replace(second=5, microsecond=0) - timedelta(days=6)

    for day in range(7):
        for minute in range(20):
            snapshot.generated_at = start + timedelta(days=day, minutes=minute)
            snapshot.inverters[0].power_w = 100 + day
            snapshot.inverters[1].power_w = 300 + day
            store.record(snapshot)

    result = store.panel_performance("week")
    assert result["bucket_seconds"] == 24 * 60 * 60
    devices = result["devices"]
    assert isinstance(devices, list)
    comparable_points = [
        point
        for point in devices[0]["points"]
        if point["relative_yield_percent"] is not None
    ]
    assert 6 <= len(comparable_points) <= 7
    assert all(point["comparison_minutes"] >= 15 for point in comparable_points)


async def test_panel_performance_ignores_near_zero_median_ratios(
    tmp_path: Path,
) -> None:
    store = HistoryStore(tmp_path / "history.db")
    snapshot = await FixtureAdapter("192.168.1.100").snapshot()
    snapshot.connection.mode = "live"
    snapshot.connection.state = "live"
    snapshot.inverters = snapshot.inverters[:2]
    bucket_anchor = datetime.now(UTC) - timedelta(minutes=30)
    start = bucket_anchor.replace(
        minute=(bucket_anchor.minute // 15) * 15 + 1,
        second=5,
        microsecond=0,
    )

    for minute in range(3):
        snapshot.generated_at = start + timedelta(minutes=minute)
        snapshot.inverters[0].power_w = 1
        snapshot.inverters[1].power_w = 3
        store.record(snapshot)

    devices = store.panel_performance("day")["devices"]
    assert isinstance(devices, list)
    assert devices[0]["range_relative_yield_percent"] is None
    assert all(
        point["relative_yield_percent"] is None
        for point in devices[0]["points"]
    )


def test_panel_performance_rejects_unknown_period(tmp_path: Path) -> None:
    store = HistoryStore(tmp_path / "history.db")
    with pytest.raises(ValueError, match="Unsupported history period"):
        store.panel_performance("decade")


async def test_collection_gap_is_not_added_to_coverage(tmp_path: Path) -> None:
    store = HistoryStore(tmp_path / "history.db")
    snapshot = await FixtureAdapter("192.168.1.100").snapshot()
    snapshot.connection.mode = "live"
    snapshot.connection.state = "live"
    start = datetime.now(UTC).replace(second=5, microsecond=0)
    snapshot.generated_at = start
    store.record(snapshot)
    snapshot.generated_at = start + timedelta(minutes=5)
    store.record(snapshot)

    samples = store.recent()
    assert len(samples) == 2
    assert sum(float(sample["coverage_seconds"]) for sample in samples) == 0


async def test_history_series_uses_real_energy_and_preserves_gaps(tmp_path: Path) -> None:
    store = HistoryStore(tmp_path / "history.db")
    snapshot = await FixtureAdapter("192.168.1.100").snapshot()
    snapshot.connection.mode = "live"
    snapshot.connection.state = "live"
    snapshot.flow.solar_w.value = 3600
    snapshot.flow.home_w.value = 1800
    snapshot.flow.grid_export_w.value = 1800
    start = datetime.now(UTC).replace(second=5, microsecond=0) - timedelta(minutes=10)

    for offset in (0, 10, 5 * 60, 5 * 60 + 10):
        snapshot.generated_at = start + timedelta(seconds=offset)
        store.record(snapshot)

    series = store.series("day")
    assert series["period"] == "day"
    assert series["bucket_seconds"] == 60
    points = series["points"]
    assert isinstance(points, list)
    assert sum(float(point["coverage_seconds"]) for point in points) == 20
    assert sum(float(point["solar_kwh"]) for point in points) == pytest.approx(0.02)


async def test_history_series_omits_unobserved_newest_bucket(tmp_path: Path) -> None:
    store = HistoryStore(tmp_path / "history.db")
    snapshot = await FixtureAdapter("192.168.1.100").snapshot()
    snapshot.connection.mode = "live"
    snapshot.connection.state = "live"
    snapshot.generated_at = datetime.now(UTC).replace(second=5, microsecond=0)
    store.record(snapshot)

    series = store.series("month")
    points = series["points"]
    assert isinstance(points, list)
    assert points == []


async def test_history_series_preserves_legitimate_measured_zero(tmp_path: Path) -> None:
    store = HistoryStore(tmp_path / "history.db")
    snapshot = await FixtureAdapter("192.168.1.100").snapshot()
    snapshot.connection.mode = "live"
    snapshot.connection.state = "live"
    snapshot.flow.solar_w.value = 0
    snapshot.flow.home_w.value = 0
    snapshot.flow.grid_import_w.value = 0
    snapshot.flow.grid_export_w.value = 0
    start = datetime.now(UTC).replace(second=5, microsecond=0)
    snapshot.generated_at = start
    store.record(snapshot)
    snapshot.generated_at = start + timedelta(seconds=10)
    store.record(snapshot)

    series = store.series("day")
    points = series["points"]
    assert isinstance(points, list)
    assert len(points) == 1
    point = points[0]
    assert point["coverage_seconds"] == pytest.approx(10)
    assert point["solar_kwh"] == pytest.approx(0)
    assert point["home_kwh"] == pytest.approx(0)
    assert point["grid_import_kwh"] == pytest.approx(0)
    assert point["grid_export_kwh"] == pytest.approx(0)


def test_history_series_rejects_unknown_period(tmp_path: Path) -> None:
    store = HistoryStore(tmp_path / "history.db")
    with pytest.raises(ValueError, match="Unsupported history period"):
        store.series("decade")


@pytest.mark.parametrize(
    ("period", "duration"),
    [
        ("day", timedelta(hours=24)),
        ("week", timedelta(days=7)),
        ("month", timedelta(days=30)),
        ("year", timedelta(days=365)),
    ],
)
def test_history_series_uses_rolling_windows(
    tmp_path: Path,
    period: str,
    duration: timedelta,
) -> None:
    store = HistoryStore(tmp_path / "history.db")
    series = store.series(period)
    start = datetime.fromisoformat(str(series["start"]))
    end = datetime.fromisoformat(str(series["end"]))
    assert end - start == duration


async def test_week_series_keeps_prior_days_and_excludes_older_data(
    tmp_path: Path,
) -> None:
    store = HistoryStore(tmp_path / "history.db")
    snapshot = await FixtureAdapter("192.168.1.100").snapshot()
    snapshot.connection.mode = "live"
    snapshot.connection.state = "live"
    now = datetime.now(UTC).replace(second=5, microsecond=0)

    for age in (timedelta(days=6), timedelta(days=1), timedelta(days=8)):
        snapshot.generated_at = now - age
        store.record(snapshot)
        snapshot.generated_at = now - age + timedelta(seconds=10)
        store.record(snapshot)

    series = store.series("week")
    points = series["points"]
    assert isinstance(points, list)
    assert len(points) == 2
    assert all(
        datetime.fromisoformat(str(point["timestamp"]))
        >= datetime.fromisoformat(str(series["start"]))
        for point in points
    )


@pytest.mark.parametrize("period", ["day", "week", "month", "year"])
async def test_csv_export_contains_system_and_panel_rows_without_inventing_data(
    tmp_path: Path,
    period: str,
) -> None:
    store = HistoryStore(tmp_path / "history.db")
    snapshot = await FixtureAdapter("192.168.1.100").snapshot()
    snapshot.connection.mode = "live"
    snapshot.connection.state = "live"
    snapshot.inverters = snapshot.inverters[:2]
    snapshot.generated_at = datetime.now(UTC).replace(second=5, microsecond=0)
    store.record(snapshot)

    exported = store.export_csv(period)
    lines = exported.splitlines()
    assert lines[0].startswith("record_type,range,interval_start_local")
    rows = list(csv.DictReader(StringIO(exported)))
    assert rows
    assert all(None not in row for row in rows)
    assert any(
        row["record_type"] == "system" and row["range"] == period
        for row in rows
    )
    panel_rows = [row for row in rows if row["record_type"] == "panel"]
    assert any(row["panel_label"] == "Panel 01" for row in panel_rows)
    assert any(row["panel_label"] == "Panel 02" for row in panel_rows)
    assert any(row["panel_kwh"] for row in panel_rows)
    assert any(row["median_panel_kwh"] for row in panel_rows)
    assert any(row["relative_yield_percent"] for row in panel_rows)
    assert any(row["observed_panel_minutes"] for row in panel_rows)
    assert "missing samples are blank" in exported
