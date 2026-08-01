import json
from pathlib import Path

from helioslate.pvs.parsers import flatten_varserver, parse_snapshot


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
        },
    )

    assert snapshot.meters[0].id == "0"
    assert snapshot.meters[0].power_w == 2500
    assert snapshot.meters[0].voltage_v == 245.3
    assert snapshot.inverters[0].id == "7"
    assert snapshot.inverters[0].power_w == 310
