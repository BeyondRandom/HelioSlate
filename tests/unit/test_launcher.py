from helioslate.launcher import find_loopback_port, format_power, tray_image


def test_launcher_allocates_loopback_port() -> None:
    port = find_loopback_port()
    assert 1 <= port <= 65535


def test_tray_icon_is_packagable() -> None:
    image = tray_image()
    assert image.size == (64, 64)


def test_tray_tooltip_power_is_compact() -> None:
    assert format_power(5240) == "5.2 kW"
    assert format_power(412) == "412 W"
    assert format_power(None) == "—"
