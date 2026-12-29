from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from sqlalchemy.orm import Session

from helioslate.storage.history import HistoryStore, MinuteSample


def test_day_slice_and_nested_totals_keep_real_gaps_and_legacy_coverage(tmp_path: Path):
    store = HistoryStore(tmp_path / "history.db")
    now = datetime.now(UTC).replace(second=0, microsecond=0)
    with Session(store.engine) as session:
        for age in (1, 2, 9, 2 * 1440, 8 * 1440, 37 * 1440, 370 * 1440):
            at = now - timedelta(minutes=age)
            session.add(MinuteSample(
                timestamp=at,
                first_observed_at=at if age == 1 else None,
                last_observed_at=at + timedelta(seconds=12.25) if age == 1 else None,
                sample_count=2,
                solar_w=3600, home_w=0, grid_import_w=None, grid_export_w=3600,
            ))
        session.commit()
    periods = store.ledger()["periods"]
    for index, name in enumerate(("day", "week", "month", "year")):
        values = periods[name]
        assert values["solar_kwh"] == pytest.approx((82.25 + index * 10) / 1000)
        assert values["sample_minutes"] == 3 + index
        assert values["home_kwh"] == 0
        assert values["coverage_seconds"] == 82 + index * 10
    assert store.ledger("day")["periods"]["day"]["solar_kwh"] == periods["day"]["solar_kwh"]
    points = store.series("day")["points"]
    assert [p["coverage_seconds"] for p in points] == [10, 60, 12.25]
    assert all(p["grid_import_kwh"] is None and p["home_kwh"] == 0 for p in points)
