import json
from pathlib import Path

from helioslate.pvs.parsers import flatten_varserver, parse_snapshot


def snapshot_with_live_values(values: dict[str, object]):
    return parse_snapshot(
        "192.168.1.100",
        None,
        {},
        values,
        {},
        {},
    )


def test_array_and_object_varserver_formats_are_supported() -> None:
    assert flatten_varserver(
        {"values": [{"name": "/sys/info/sw_rev", "value": "2025.01.01.10000"}]}
    ) == {"/sys/info/sw_rev": "2025.01.01.10000"}
    assert flatten_varserver({"/sys/info/sw_rev": "x"}) == {"/sys/info/sw_rev": "x"}


def test_documented_livedata_is_normalized_without_guessing_device_roles() -> None:
    fixture = json.loads(
        (Path(__file__).parents[1] / "fixtures" / "daylight_export.json").read_text()
    )
    snapshot = parse_snapshot(
        "192.168.1.100",
        None,
        fixture["gateway"],
        fixture["live"],
        fixture["meters"],
        fixture["inverters"],
    )
    assert snapshot.flow.solar_w.value == 5420
    assert snapshot.flow.home_w.value == 2320
    assert snapshot.flow.grid_export_w.value == 3100
    assert snapshot.flow.grid_import_w.value == 0
    assert snapshot.flow.balance_error_w == 0
    assert snapshot.energy.imported_kwh is None
    assert snapshot.meters[0].serial_masked == "••••0001"


def test_flattened_device_variables_are_grouped_by_device() -> None:
    snapshot = parse_snapshot(
        "192.168.1.100",
        None,
        {},
        {},
        {
            "/sys/devices/meter/0/p3phsumkw": "2.5",
            "/sys/devices/meter/0/prodmdlnm": "PVS6 meter",
            "/sys/devices/meter/0/sn": "METER0001",
            "/sys/devices/meter/0/v12v": "245.3",
        },
        {
            "/sys/devices/inverter/7/pmppt1kw": "0.310",
            "/sys/devices/inverter/7/prodmdlnm": "AC Module",
            "/sys/devices/inverter/7/sn": "INV0007",
            "/sys/devices/inverter/7/ltea3phsumkwh": "912.75",
            "/sys/devices/inverter/7/thtsnkdegc": "41.5",
        },
    )

    assert snapshot.meters[0].id == "0"
    assert snapshot.meters[0].power_w == 2500
    assert snapshot.meters[0].voltage_v == 245.3
    assert snapshot.inverters[0].id == "7"
    assert snapshot.inverters[0].power_w == 310
    assert snapshot.inverters[0].energy_kwh == 912.75
    assert snapshot.inverters[0].temperature_c == 41.5


def test_absent_and_zero_filled_storage_fields_do_not_invent_a_battery() -> None:
    absent = snapshot_with_live_values({})
    zero_filled = snapshot_with_live_values(
        {
            "/sys/livedata/ess_p": "0",
            "/sys/livedata/ess_en": "0",
            "/sys/livedata/soc": "0",
            "/sys/livedata/backupTimeRemaining": "0",
            "/sys/livedata/midstate": "0",
        }
    )

    for snapshot in (absent, zero_filled):
        assert snapshot.storage.detected is False
        assert snapshot.storage.power_w is None
        assert snapshot.storage.energy_kwh is None
        assert snapshot.storage.state_of_charge_percent is None
        assert snapshot.storage.backup_minutes is None
        assert snapshot.storage.state is None


def test_storage_telemetry_is_normalized_when_affirmative_evidence_exists() -> None:
    snapshot = snapshot_with_live_values(
        {
            "/sys/livedata/ess_p": "-1.25",
            "/sys/livedata/ess_en": "8.4",
            "/sys/livedata/soc": "64",
            "/sys/livedata/backupTimeRemaining": "137",
            "/sys/livedata/midstate": "discharging",
        }
    )

    assert snapshot.storage.detected is True
    assert snapshot.storage.power_w == -1250
    assert snapshot.storage.energy_kwh == 8.4
    assert snapshot.storage.state_of_charge_percent == 64
    assert snapshot.storage.backup_minutes == 137
    assert snapshot.storage.state == "discharging"


def test_idle_storage_state_preserves_real_zero_readings() -> None:
    snapshot = snapshot_with_live_values(
        {
            "/sys/livedata/ess_p": "0",
            "/sys/livedata/ess_en": "0",
            "/sys/livedata/soc": "0",
            "/sys/livedata/backupTimeRemaining": "0",
            "/sys/livedata/midstate": "idle",
        }
    )

    assert snapshot.storage.detected is True
    assert snapshot.storage.power_w == 0
    assert snapshot.storage.energy_kwh == 0
    assert snapshot.storage.state_of_charge_percent == 0
    assert snapshot.storage.backup_minutes == 0
    assert snapshot.storage.state == "idle"


def test_invalid_storage_values_remain_unavailable() -> None:
    snapshot = snapshot_with_live_values(
        {
            "/sys/livedata/ess_p": "nan",
            "/sys/livedata/ess_en": "-1",
            "/sys/livedata/soc": "101",
            "/sys/livedata/backupTimeRemaining": "-5",
            "/sys/livedata/midstate": "unknown",
        }
    )

    assert snapshot.storage.detected is False
    assert snapshot.storage.power_w is None
    assert snapshot.storage.energy_kwh is None
    assert snapshot.storage.state_of_charge_percent is None
    assert snapshot.storage.backup_minutes is None
