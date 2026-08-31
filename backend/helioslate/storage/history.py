from __future__ import annotations

import csv
from datetime import UTC, datetime, timedelta
from io import StringIO
from math import ceil
from pathlib import Path
from statistics import median

from sqlalchemy import DateTime, Float, Integer, String, create_engine, func, select
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column

from helioslate.domain.models import Device, Freshness, Snapshot

MIN_COMPARABLE_PANEL_MEDIAN_W = 10.0
PANEL_PERFORMANCE_BUCKET_SECONDS = {
    "day": 15 * 60,
    "week": 24 * 60 * 60,
    "month": 24 * 60 * 60,
    "year": 7 * 24 * 60 * 60,
}
PANEL_PERFORMANCE_MIN_COMPARISON_MINUTES = {
    "day": 3,
    "week": 15,
    "month": 15,
    "year": 60,
}


class Base(DeclarativeBase):
    pass


class MinuteSample(Base):
    __tablename__ = "minute_samples"

    timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), primary_key=True)
    solar_w: Mapped[float | None] = mapped_column(Float)
    home_w: Mapped[float | None] = mapped_column(Float)
    grid_import_w: Mapped[float | None] = mapped_column(Float)
    grid_export_w: Mapped[float | None] = mapped_column(Float)
    sample_count: Mapped[int] = mapped_column(Integer, default=1)
    first_observed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_observed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class PanelInventory(Base):
    __tablename__ = "panel_inventory"

    id: Mapped[str] = mapped_column(String(160), primary_key=True)
    model: Mapped[str | None] = mapped_column(String(160))
    serial_masked: Mapped[str | None] = mapped_column(String(160))
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    last_energy_kwh: Mapped[float | None] = mapped_column(Float)
    last_temperature_c: Mapped[float | None] = mapped_column(Float)


class PanelMinuteSample(Base):
    __tablename__ = "panel_minute_samples"

    panel_id: Mapped[str] = mapped_column(String(160), primary_key=True)
    timestamp: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), primary_key=True
    )
    power_w: Mapped[float] = mapped_column(Float)
    sample_count: Mapped[int] = mapped_column(Integer, default=1)


class HistoryStore:
    def __init__(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        self.engine = create_engine(f"sqlite:///{path}", connect_args={"timeout": 10})
        with self.engine.connect() as connection:
            connection.exec_driver_sql("PRAGMA journal_mode=WAL")
            connection.exec_driver_sql("PRAGMA foreign_keys=ON")
        Base.metadata.create_all(self.engine)
        self._migrate()

    def _migrate(self) -> None:
        with self.engine.begin() as connection:
            columns = {
                row[1]
                for row in connection.exec_driver_sql(
                    "PRAGMA table_info(minute_samples)"
                )
            }
            for column in ("first_observed_at", "last_observed_at"):
                if column not in columns:
                    connection.exec_driver_sql(
                        f"ALTER TABLE minute_samples ADD COLUMN {column} DATETIME"
                    )
            panel_columns = {
                row[1]
                for row in connection.exec_driver_sql(
                    "PRAGMA table_info(panel_inventory)"
                )
            }
            if "last_energy_kwh" not in panel_columns:
                connection.exec_driver_sql(
                    "ALTER TABLE panel_inventory ADD COLUMN last_energy_kwh FLOAT"
                )

    def record(self, snapshot: Snapshot) -> None:
        if snapshot.connection.mode != "live" or snapshot.connection.state != "live":
            return
        observed_at = snapshot.generated_at.astimezone(UTC)
        timestamp = observed_at.replace(second=0, microsecond=0)
        with Session(self.engine) as session:
            for device in snapshot.inverters:
                inventory = session.get(PanelInventory, device.id)
                if inventory is None:
                    inventory = PanelInventory(
                        id=device.id,
                        model=device.model,
                        serial_masked=device.serial_masked,
                        last_seen_at=device.measured_at or observed_at,
                        last_energy_kwh=device.energy_kwh,
                        last_temperature_c=device.temperature_c,
                    )
                    session.add(inventory)
                else:
                    inventory.model = device.model or inventory.model
                    inventory.serial_masked = (
                        device.serial_masked or inventory.serial_masked
                    )
                    inventory.last_seen_at = device.measured_at or observed_at
                    if device.energy_kwh is not None:
                        inventory.last_energy_kwh = device.energy_kwh
                    if device.temperature_c is not None:
                        inventory.last_temperature_c = device.temperature_c
                if device.power_w is not None:
                    panel_sample = session.get(
                        PanelMinuteSample,
                        (device.id, timestamp),
                    )
                    if panel_sample is None:
                        session.add(
                            PanelMinuteSample(
                                panel_id=device.id,
                                timestamp=timestamp,
                                power_w=max(0.0, device.power_w),
                            )
                        )
                    else:
                        panel_sample.power_w = float(
                            running_average(
                                panel_sample.power_w,
                                max(0.0, device.power_w),
                                panel_sample.sample_count,
                            )
                            or 0.0
                        )
                        panel_sample.sample_count += 1
            sample = session.get(MinuteSample, timestamp)
            values = [
                snapshot.flow.solar_w.value,
                snapshot.flow.home_w.value,
                snapshot.flow.grid_import_w.value,
                snapshot.flow.grid_export_w.value,
            ]
            if sample is None:
                session.add(
                    MinuteSample(
                        timestamp=timestamp,
                        solar_w=values[0],
                        home_w=values[1],
                        grid_import_w=values[2],
                        grid_export_w=values[3],
                        first_observed_at=observed_at,
                        last_observed_at=observed_at,
                    )
                )
            else:
                count = sample.sample_count
                sample.solar_w = running_average(sample.solar_w, values[0], count)
                sample.home_w = running_average(sample.home_w, values[1], count)
                sample.grid_import_w = running_average(
                    sample.grid_import_w, values[2], count
                )
                sample.grid_export_w = running_average(
                    sample.grid_export_w, values[3], count
                )
                sample.sample_count += 1
                if sample.first_observed_at is None:
                    sample.first_observed_at = observed_at
                sample.last_observed_at = observed_at
            session.commit()

    def hydrate_inverters(self, snapshot: Snapshot) -> None:
        current_ids = {device.id for device in snapshot.inverters}
        with Session(self.engine) as session:
            inventory = list(
                session.scalars(
                    select(PanelInventory).order_by(PanelInventory.id)
                ).all()
            )
        now = datetime.now(UTC)
        for panel in inventory:
            if panel.id in current_ids:
                continue
            last_seen = normalize_utc(panel.last_seen_at)
            freshness = (
                Freshness.STALE
                if (now - last_seen).total_seconds() < 120
                else Freshness.OFFLINE
            )
            snapshot.inverters.append(
                Device(
                    id=panel.id,
                    kind="inverter",
                    model=panel.model,
                    serial_masked=panel.serial_masked,
                    power_w=None,
                    energy_kwh=panel.last_energy_kwh,
                    temperature_c=panel.last_temperature_c,
                    measured_at=last_seen,
                    freshness=freshness,
                    state=freshness.value,
                )
            )
        snapshot.inverters.sort(key=lambda device: device.id)

    def panel_series(self, hours: int = 24) -> dict[str, object]:
        end = datetime.now(UTC)
        start = end - timedelta(hours=hours)
        with Session(self.engine) as session:
            inventory = list(
                session.scalars(
                    select(PanelInventory).order_by(PanelInventory.id)
                ).all()
            )
            samples = list(
                session.scalars(
                    select(PanelMinuteSample)
                    .where(PanelMinuteSample.timestamp >= start)
                    .order_by(PanelMinuteSample.timestamp, PanelMinuteSample.panel_id)
                ).all()
            )
        by_timestamp: dict[datetime, list[float]] = {}
        by_panel: dict[str, list[PanelMinuteSample]] = {}
        for sample in samples:
            timestamp = normalize_utc(sample.timestamp)
            by_timestamp.setdefault(timestamp, []).append(sample.power_w)
            by_panel.setdefault(sample.panel_id, []).append(sample)
        medians = {
            timestamp: float(median(values))
            for timestamp, values in by_timestamp.items()
            if values
        }
        def panel_payload(panel: PanelInventory) -> dict[str, object]:
            panel_samples = by_panel.get(panel.id, [])
            points = [
                {
                    "timestamp": normalize_utc(sample.timestamp).isoformat(),
                    "power_w": sample.power_w,
                    "median_w": medians.get(normalize_utc(sample.timestamp)),
                }
                for sample in panel_samples
            ]
            comparable = [
                (sample.power_w, median_w)
                for sample in panel_samples
                if (median_w := medians.get(normalize_utc(sample.timestamp))) is not None
                and median_w > 0
            ]
            observed_wh = sum(power_w for power_w, _ in comparable) / 60
            median_wh = sum(median_w for _, median_w in comparable) / 60
            return {
                "id": panel.id,
                "model": panel.model,
                "serial_masked": panel.serial_masked,
                "last_seen_at": normalize_utc(panel.last_seen_at).isoformat(),
                "points": points,
                "relative_yield": (
                    observed_wh / median_wh if median_wh > 0 else None
                ),
                "observed_wh": observed_wh,
                "median_wh": median_wh,
                "comparison_minutes": len(comparable),
            }

        return {
            "generated_at": end.isoformat(),
            "start": start.isoformat(),
            "end": end.isoformat(),
            "devices": [panel_payload(panel) for panel in inventory],
        }

    def panel_performance(self, period: str) -> dict[str, object]:
        now_local = datetime.now().astimezone().replace(second=0, microsecond=0)
        start_local = history_start(period, now_local)
        rolling_day_start = now_local - timedelta(hours=24)
        query_start = min(start_local, rolling_day_start).astimezone(UTC)
        end_utc = now_local.astimezone(UTC)
        # Relative yield is meaningful over daylight energy, not as an instantaneous
        # ratio near sunrise/sunset. Day view uses short inspection buckets; longer
        # views compare complete daily/weekly energy yields instead of joining noisy
        # hourly ratios across each night.
        try:
            bucket_seconds = PANEL_PERFORMANCE_BUCKET_SECONDS[period]
            minimum_comparison_minutes = (
                PANEL_PERFORMANCE_MIN_COMPARISON_MINUTES[period]
            )
        except KeyError as exc:
            raise ValueError(f"Unsupported history period: {period}") from exc
        range_start_utc = start_local.astimezone(UTC)
        rolling_day_start_utc = rolling_day_start.astimezone(UTC)
        rolling_day_wh: dict[str, float] = {}
        rolling_day_minutes: dict[str, int] = {}
        buckets_by_panel: dict[
            str,
            dict[int, dict[str, float | int | str]],
        ] = {}

        def record_timestamp_group(
            group: list[tuple[str, float, datetime]],
        ) -> None:
            if not group:
                return
            median_w = float(median([power_w for _, power_w, _ in group]))
            for panel_id, raw_power_w, timestamp in group:
                power_w = max(0.0, raw_power_w)
                if timestamp >= rolling_day_start_utc:
                    rolling_day_wh[panel_id] = (
                        rolling_day_wh.get(panel_id, 0.0) + (power_w / 60)
                    )
                    rolling_day_minutes[panel_id] = (
                        rolling_day_minutes.get(panel_id, 0) + 1
                    )
                if timestamp < range_start_utc:
                    continue
                observed_local = timestamp.astimezone()
                bucket_index, bucket_start = history_bucket(
                    period,
                    observed_local,
                    start_local,
                    bucket_seconds,
                )
                bucket = buckets_by_panel.setdefault(panel_id, {}).setdefault(
                    bucket_index,
                    {
                        "timestamp": bucket_start.isoformat(),
                        "panel_wh": 0.0,
                        "comparable_panel_wh": 0.0,
                        "median_wh": 0.0,
                        "sample_minutes": 0,
                        "comparison_minutes": 0,
                    },
                )
                bucket["panel_wh"] = float(bucket["panel_wh"]) + (power_w / 60)
                bucket["sample_minutes"] = int(bucket["sample_minutes"]) + 1
                if median_w >= MIN_COMPARABLE_PANEL_MEDIAN_W:
                    bucket["comparable_panel_wh"] = (
                        float(bucket["comparable_panel_wh"]) + (power_w / 60)
                    )
                    bucket["median_wh"] = (
                        float(bucket["median_wh"]) + (median_w / 60)
                    )
                    bucket["comparison_minutes"] = (
                        int(bucket["comparison_minutes"]) + 1
                    )

        with Session(self.engine) as session:
            inventory = list(
                session.scalars(
                    select(PanelInventory).order_by(PanelInventory.id)
                ).all()
            )
            statement = (
                select(PanelMinuteSample)
                .where(
                    PanelMinuteSample.timestamp >= query_start,
                    PanelMinuteSample.timestamp <= end_utc,
                )
                .order_by(
                    PanelMinuteSample.timestamp,
                    PanelMinuteSample.panel_id,
                )
            )
            timestamp_group: list[tuple[str, float, datetime]] = []
            current_timestamp: datetime | None = None
            for sample in session.scalars(statement).yield_per(5000):
                timestamp = normalize_utc(sample.timestamp)
                if current_timestamp is not None and timestamp != current_timestamp:
                    record_timestamp_group(timestamp_group)
                    timestamp_group = []
                timestamp_group.append((sample.panel_id, sample.power_w, timestamp))
                current_timestamp = timestamp
            record_timestamp_group(timestamp_group)

        def panel_payload(panel: PanelInventory) -> dict[str, object]:
            buckets = buckets_by_panel.get(panel.id, {})
            points: list[dict[str, object]] = []
            range_panel_wh = 0.0
            range_comparable_panel_wh = 0.0
            range_median_wh = 0.0
            comparison_minutes = 0
            for bucket_index in sorted(buckets):
                bucket = buckets[bucket_index]
                panel_wh = float(bucket["panel_wh"])
                comparable_panel_wh = float(bucket["comparable_panel_wh"])
                median_wh = float(bucket["median_wh"])
                range_panel_wh += panel_wh
                range_comparable_panel_wh += comparable_panel_wh
                range_median_wh += median_wh
                comparison_minutes += int(bucket["comparison_minutes"])
                points.append(
                    {
                        "timestamp": str(bucket["timestamp"]),
                        "panel_kwh": panel_wh / 1000,
                        "median_kwh": median_wh / 1000,
                        "relative_yield_percent": (
                            comparable_panel_wh / median_wh * 100
                            if median_wh > 0
                            and int(bucket["comparison_minutes"])
                            >= minimum_comparison_minutes
                            else None
                        ),
                        "sample_minutes": int(bucket["sample_minutes"]),
                        "comparison_minutes": int(bucket["comparison_minutes"]),
                    }
                )

            observed_day_wh = rolling_day_wh.get(panel.id, 0.0)
            observed_day_minutes = rolling_day_minutes.get(panel.id, 0)
            has_day_samples = observed_day_minutes > 0
            return {
                "id": panel.id,
                "model": panel.model,
                "serial_masked": panel.serial_masked,
                "last_seen_at": normalize_utc(panel.last_seen_at).isoformat(),
                "rolling_24h_kwh": (
                    observed_day_wh / 1000 if has_day_samples else None
                ),
                "thirty_day_pace_kwh": (
                    observed_day_wh / 1000 * 30 if has_day_samples else None
                ),
                "rolling_24h_sample_minutes": observed_day_minutes,
                "range_panel_kwh": range_panel_wh / 1000,
                "range_median_kwh": range_median_wh / 1000,
                "range_relative_yield_percent": (
                    range_comparable_panel_wh / range_median_wh * 100
                    if range_median_wh > 0
                    else None
                ),
                "comparison_minutes": comparison_minutes,
                "points": points,
            }

        return {
            "generated_at": now_local.isoformat(),
            "period": period,
            "start": start_local.isoformat(),
            "end": now_local.isoformat(),
            "bucket_seconds": bucket_seconds,
            "devices": [panel_payload(panel) for panel in inventory],
        }

    def recent(self, hours: int = 24) -> list[dict[str, float | str | int | None]]:
        since = datetime.now(UTC) - timedelta(hours=hours)
        statement = (
            select(MinuteSample)
            .where(MinuteSample.timestamp >= since)
            .order_by(MinuteSample.timestamp)
        )
        with Session(self.engine) as session:
            samples = session.scalars(statement).all()
        return [
            {
                "timestamp": sample.timestamp.replace(tzinfo=UTC).isoformat(),
                "solar_w": sample.solar_w,
                "home_w": sample.home_w,
                "grid_import_w": sample.grid_import_w,
                "grid_export_w": sample.grid_export_w,
                "sample_count": sample.sample_count,
                "coverage_seconds": coverage_seconds(sample),
            }
            for sample in samples
        ]

    def collection_summary(self) -> dict[str, int | str | None]:
        statement = select(
            func.count(MinuteSample.timestamp),
            func.min(MinuteSample.timestamp),
            func.max(MinuteSample.timestamp),
        )
        with Session(self.engine) as session:
            sample_minutes, first_observed_at, last_observed_at = session.execute(
                statement
            ).one()
        return {
            "sample_minutes": int(sample_minutes),
            "first_observed_at": (
                normalize_utc(first_observed_at).isoformat()
                if first_observed_at is not None
                else None
            ),
            "last_observed_at": (
                normalize_utc(last_observed_at).isoformat()
                if last_observed_at is not None
                else None
            ),
        }

    def ledger(self) -> dict[str, object]:
        now_local = datetime.now().astimezone()
        starts = period_starts(now_local)
        earliest = min(starts.values()).astimezone(UTC)
        statement = (
            select(MinuteSample)
            .where(
                MinuteSample.timestamp >= earliest,
                MinuteSample.timestamp <= now_local.astimezone(UTC),
            )
            .order_by(MinuteSample.timestamp)
        )
        with Session(self.engine) as session:
            samples = session.scalars(statement).all()

        periods: dict[str, dict[str, float | str | int]] = {}
        for name, start_local in starts.items():
            start_utc = start_local.astimezone(UTC)
            selected = [
                sample
                for sample in samples
                if normalize_utc(sample.timestamp) >= start_utc
            ]
            periods[name] = summarize(selected, start_local, now_local)
        return {
            "generated_at": now_local.isoformat(),
            "periods": periods,
        }

    def series(self, period: str) -> dict[str, object]:
        now_local = datetime.now().astimezone().replace(second=0, microsecond=0)
        start_local = history_start(period, now_local)
        statement = (
            select(MinuteSample)
            .where(
                MinuteSample.timestamp >= start_local.astimezone(UTC),
                MinuteSample.timestamp <= now_local.astimezone(UTC),
            )
            .order_by(MinuteSample.timestamp)
        )
        with Session(self.engine) as session:
            samples = list(session.scalars(statement).all())

        bucket_seconds = history_bucket_seconds(period)
        buckets: dict[int, dict[str, float | str | bool]] = {}
        fields = {
            "solar_kwh": "solar_w",
            "home_kwh": "home_w",
            "grid_import_kwh": "grid_import_w",
            "grid_export_kwh": "grid_export_w",
        }
        for index, sample in enumerate(samples):
            observed_local = normalize_utc(sample.timestamp).astimezone()
            bucket_index, bucket_start = history_bucket(
                period,
                observed_local,
                start_local,
                bucket_seconds,
            )
            bucket = buckets.setdefault(
                bucket_index,
                {
                    "timestamp": bucket_start.isoformat(),
                    "solar_kwh": 0.0,
                    "home_kwh": 0.0,
                    "grid_import_kwh": 0.0,
                    "grid_export_kwh": 0.0,
                    "coverage_seconds": 0.0,
                    "solar_coverage_seconds": 0.0,
                    "home_coverage_seconds": 0.0,
                    "grid_import_coverage_seconds": 0.0,
                    "grid_export_coverage_seconds": 0.0,
                    "is_partial": False,
                },
            )
            seconds = summarized_coverage_seconds(samples, index)
            bucket["coverage_seconds"] = float(bucket["coverage_seconds"]) + seconds
            for output, field in fields.items():
                watts = getattr(sample, field)
                if watts is not None:
                    coverage_field = output.replace("_kwh", "_coverage_seconds")
                    bucket[coverage_field] = float(bucket[coverage_field]) + seconds
                    bucket[output] = (
                        float(bucket[output])
                        + (max(0.0, watts) * seconds / 3_600_000)
                    )

        points: list[dict[str, float | str | bool | None]] = []
        for bucket_index in sorted(buckets):
            bucket = buckets[bucket_index]
            # A row can exist for the newly opened minute before a second poll proves
            # any elapsed observation time. It is not a measured zero and must not
            # become a synthetic endpoint on a longer-range graph.
            if float(bucket["coverage_seconds"]) <= 0:
                continue
            bucket_start = datetime.fromisoformat(str(bucket["timestamp"]))
            bucket["is_partial"] = (
                bucket_start + timedelta(seconds=bucket_seconds) > now_local
            )
            point: dict[str, float | str | bool | None] = dict(bucket)
            for output in fields:
                coverage_field = output.replace("_kwh", "_coverage_seconds")
                if float(bucket[coverage_field]) <= 0:
                    point[output] = None
            points.append(point)

        return {
            "period": period,
            "start": start_local.isoformat(),
            "end": now_local.isoformat(),
            "bucket_seconds": bucket_seconds,
            "points": points,
        }

    def export_csv(self, period: str) -> str:
        series = self.series(period)
        start_local = datetime.fromisoformat(str(series["start"])).astimezone()
        end_local = datetime.fromisoformat(str(series["end"])).astimezone()
        bucket_seconds_value = series["bucket_seconds"]
        if not isinstance(bucket_seconds_value, int):
            raise ValueError("History series returned an invalid bucket size")
        bucket_seconds = bucket_seconds_value
        elapsed_seconds = max(0.0, (end_local - start_local).total_seconds())
        # Include the current, partially observed bucket at the range endpoint.
        bucket_count = max(1, ceil(elapsed_seconds / bucket_seconds) + 1)

        with Session(self.engine) as session:
            inventory = list(
                session.scalars(
                    select(PanelInventory).order_by(PanelInventory.id)
                ).all()
            )
            panel_samples = list(
                session.scalars(
                    select(PanelMinuteSample)
                    .where(
                        PanelMinuteSample.timestamp >= start_local.astimezone(UTC),
                        PanelMinuteSample.timestamp <= end_local.astimezone(UTC),
                    )
                    .order_by(
                        PanelMinuteSample.timestamp,
                        PanelMinuteSample.panel_id,
                    )
                ).all()
            )

        medians_by_timestamp: dict[datetime, float] = {}
        powers_by_timestamp: dict[datetime, list[float]] = {}
        for sample in panel_samples:
            timestamp = normalize_utc(sample.timestamp)
            powers_by_timestamp.setdefault(timestamp, []).append(sample.power_w)
        for timestamp, values in powers_by_timestamp.items():
            if values:
                medians_by_timestamp[timestamp] = float(median(values))

        panel_buckets: dict[tuple[str, int], dict[str, float | int]] = {}
        for sample in panel_samples:
            timestamp = normalize_utc(sample.timestamp)
            observed_local = timestamp.astimezone()
            bucket_index, _ = history_bucket(
                period,
                observed_local,
                start_local,
                bucket_seconds,
            )
            if bucket_index < 0 or bucket_index >= bucket_count:
                continue
            bucket = panel_buckets.setdefault(
                (sample.panel_id, bucket_index),
                {"panel_wh": 0.0, "median_wh": 0.0, "sample_minutes": 0},
            )
            bucket["panel_wh"] = float(bucket["panel_wh"]) + (sample.power_w / 60)
            median_w = medians_by_timestamp.get(timestamp)
            if median_w is not None:
                bucket["median_wh"] = float(bucket["median_wh"]) + (median_w / 60)
            bucket["sample_minutes"] = int(bucket["sample_minutes"]) + 1

        points_value = series["points"]
        if not isinstance(points_value, list):
            raise ValueError("History series returned invalid points")
        system_points = {
            history_bucket(
                period,
                datetime.fromisoformat(str(point["timestamp"])).astimezone(),
                start_local,
                bucket_seconds,
            )[0]: point
            for point in points_value
            if isinstance(point, dict)
        }
        output = StringIO(newline="")
        writer = csv.writer(output, lineterminator="\n")
        writer.writerow(
            [
                "record_type",
                "range",
                "interval_start_local",
                "interval_start_utc",
                "interval_seconds",
                "panel_label",
                "panel_serial_masked",
                "panel_model",
                "solar_kwh",
                "home_kwh",
                "grid_import_kwh",
                "grid_export_kwh",
                "panel_kwh",
                "median_panel_kwh",
                "relative_yield_percent",
                "observed_panel_minutes",
                "system_coverage_seconds",
                "data_notes",
            ]
        )
        for bucket_index in range(bucket_count):
            bucket_start = history_bucket_start(
                period,
                start_local,
                bucket_seconds,
                bucket_index,
            )
            system = system_points.get(bucket_index)
            writer.writerow(
                [
                    "system",
                    period,
                    bucket_start.isoformat(),
                    bucket_start.astimezone(UTC).isoformat(),
                    bucket_seconds,
                    "",
                    "",
                    "",
                    csv_number(system, "solar_kwh"),
                    csv_number(system, "home_kwh"),
                    csv_number(system, "grid_import_kwh"),
                    csv_number(system, "grid_export_kwh"),
                    "",
                    "",
                    "",
                    "",
                    csv_number(system, "coverage_seconds"),
                    (
                        "Observed aggregate; missing time is not interpolated."
                        if system is not None
                        else "No system sample collected in this interval."
                    ),
                ]
            )
            for panel_index, panel in enumerate(inventory, start=1):
                panel_bucket = panel_buckets.get((panel.id, bucket_index))
                panel_wh = (
                    float(panel_bucket["panel_wh"])
                    if panel_bucket is not None
                    else None
                )
                median_wh = (
                    float(panel_bucket["median_wh"])
                    if panel_bucket is not None
                    else None
                )
                relative_yield = (
                    panel_wh / median_wh * 100
                    if panel_wh is not None and median_wh and median_wh > 0
                    else None
                )
                writer.writerow(
                    [
                        "panel",
                        period,
                        bucket_start.isoformat(),
                        bucket_start.astimezone(UTC).isoformat(),
                        bucket_seconds,
                        f"Panel {panel_index:02d}",
                        panel.serial_masked or "",
                        panel.model or "",
                        "",
                        "",
                        "",
                        "",
                        format_csv_number(panel_wh / 1000 if panel_wh is not None else None),
                        format_csv_number(
                            median_wh / 1000 if median_wh is not None else None
                        ),
                        format_csv_number(relative_yield),
                        (
                            int(panel_bucket["sample_minutes"])
                            if panel_bucket is not None
                            else ""
                        ),
                        "",
                        (
                            "Energy from observed one-minute averages; missing samples are blank."
                            if panel_bucket is not None
                            else "No panel sample collected in this interval."
                        ),
                    ]
                )
        return output.getvalue()


def running_average(current: float | None, new: float | None, count: int) -> float | None:
    if new is None:
        return current
    if current is None:
        return new
    return ((current * count) + new) / (count + 1)


def normalize_utc(value: datetime) -> datetime:
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


def period_starts(now_local: datetime) -> dict[str, datetime]:
    return {
        "day": now_local - timedelta(hours=24),
        "week": now_local - timedelta(days=7),
        "month": now_local - timedelta(days=30),
        "year": now_local - timedelta(days=365),
    }


def history_start(period: str, now_local: datetime) -> datetime:
    try:
        duration = {
            "day": timedelta(hours=24),
            "week": timedelta(days=7),
            "month": timedelta(days=30),
            "year": timedelta(days=365),
        }[period]
    except KeyError as exc:
        raise ValueError(f"Unsupported history period: {period}") from exc
    return now_local - duration


def history_bucket_seconds(period: str) -> int:
    try:
        return {
            "day": 60,
            "week": 60 * 60,
            "month": 24 * 60 * 60,
            "year": 7 * 24 * 60 * 60,
        }[period]
    except KeyError as exc:
        raise ValueError(f"Unsupported history period: {period}") from exc


def history_bucket(
    period: str,
    observed_local: datetime,
    start_local: datetime,
    bucket_seconds: int,
) -> tuple[int, datetime]:
    bucket_index = int(
        max(0.0, observed_local.timestamp() - start_local.timestamp())
        // bucket_seconds
    )
    return (
        bucket_index,
        history_bucket_start(period, start_local, bucket_seconds, bucket_index),
    )


def history_bucket_start(
    period: str,
    start_local: datetime,
    bucket_seconds: int,
    bucket_index: int,
) -> datetime:
    return datetime.fromtimestamp(
        start_local.timestamp() + (bucket_index * bucket_seconds)
    ).astimezone()


def format_csv_number(value: float | None) -> str:
    return "" if value is None else f"{value:.6f}"


def csv_number(row: object, field: str) -> str:
    if not isinstance(row, dict):
        return ""
    value = row.get(field)
    return format_csv_number(float(value)) if isinstance(value, int | float) else ""


def coverage_seconds(sample: MinuteSample) -> float:
    if sample.first_observed_at is not None and sample.last_observed_at is not None:
        first = normalize_utc(sample.first_observed_at)
        last = normalize_utc(sample.last_observed_at)
        elapsed = (last - first).total_seconds()
        if elapsed > 0:
            return min(60.0, elapsed)
    # Pre-0.1.2 rows retain their real sample count. Six ten-second polls cover
    # roughly fifty observed seconds; no unobserved remainder is filled.
    return min(60.0, max(0.0, (sample.sample_count - 1) * 10.0))


def summarize(
    samples: list[MinuteSample],
    start_local: datetime,
    end_local: datetime,
) -> dict[str, float | str | int]:
    totals = {
        "solar_kwh": 0.0,
        "home_kwh": 0.0,
        "grid_import_kwh": 0.0,
        "grid_export_kwh": 0.0,
    }
    fields = {
        "solar_kwh": "solar_w",
        "home_kwh": "home_w",
        "grid_import_kwh": "grid_import_w",
        "grid_export_kwh": "grid_export_w",
    }
    observed = 0.0
    for index, sample in enumerate(samples):
        seconds = summarized_coverage_seconds(samples, index)
        observed += seconds
        for output, field in fields.items():
            watts = getattr(sample, field)
            if watts is not None:
                totals[output] += max(0.0, watts) * seconds / 3_600_000
    elapsed = max(0.0, (end_local - start_local).total_seconds())
    return {
        "start": start_local.isoformat(),
        "end": end_local.isoformat(),
        **totals,
        "coverage_seconds": round(observed),
        "elapsed_seconds": round(elapsed),
        "sample_minutes": len(samples),
    }


def summarized_coverage_seconds(
    samples: list[MinuteSample],
    index: int,
) -> float:
    sample = samples[index]
    internal = coverage_seconds(sample)
    if index + 1 >= len(samples):
        return internal
    current_minute = normalize_utc(sample.timestamp)
    next_minute = normalize_utc(samples[index + 1].timestamp)
    if next_minute - current_minute == timedelta(minutes=1):
        # Consecutive buckets prove collection crossed this minute boundary.
        # The bucket average represents that continuously observed minute.
        return 60.0
    return internal
