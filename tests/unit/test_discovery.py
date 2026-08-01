import ipaddress

from helioslate.pvs.discovery import discovery_hosts, firmware_value


def test_discovery_stays_on_bounded_local_subnets_and_prefers_configured_host() -> None:
    hosts = discovery_hosts(
        "192.168.1.100",
        {
            ipaddress.IPv4Address("192.168.1.25"),
            ipaddress.IPv4Address("10.42.0.2"),
            ipaddress.IPv4Address("127.0.0.1"),
        },
    )
    assert hosts[0] == "192.168.1.100"
    assert "192.168.1.1" in hosts
    assert "10.42.0.1" in hosts
    assert "8.8.8.8" not in hosts
    assert len(hosts) <= 509


def test_discovery_requires_the_public_firmware_signature() -> None:
    assert (
        firmware_value(
            {
                "values": [
                    {"name": "/sys/info/sw_rev", "value": "2025.01.01.10000"}
                ]
            }
        )
        == "2025.01.01.10000"
    )
    assert firmware_value({"values": [{"name": "/other", "value": "device"}]}) is None
