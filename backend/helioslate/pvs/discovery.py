from __future__ import annotations

import asyncio
import ipaddress
from collections.abc import Iterable
from typing import Any

from helioslate.network.tls import local_addresses
from helioslate.pvs.transport import PublicPvsProbe


def discovery_hosts(
    preferred_host: str,
    addresses: Iterable[ipaddress.IPv4Address] | None = None,
    *,
    max_networks: int = 2,
) -> list[str]:
    preferred = ipaddress.IPv4Address(preferred_host)
    networks: list[ipaddress.IPv4Network] = [
        ipaddress.IPv4Network(f"{preferred}/24", strict=False)
    ]
    for address in sorted(addresses if addresses is not None else local_addresses()):
        if address.is_loopback or not address.is_private:
            continue
        network = ipaddress.IPv4Network(f"{address}/24", strict=False)
        if network not in networks:
            networks.append(network)
        if len(networks) >= max_networks:
            break
    candidates = [preferred]
    candidates.extend(
        host
        for network in networks[:max_networks]
        for host in network.hosts()
        if host != preferred
    )
    return [str(candidate) for candidate in candidates]


async def discover_pvs(preferred_host: str) -> list[dict[str, str]]:
    semaphore = asyncio.Semaphore(48)

    async def inspect(host: str) -> dict[str, str] | None:
        async with semaphore:
            try:
                payload = await PublicPvsProbe(host, timeout=0.9).firmware()
            except Exception:
                return None
        firmware = firmware_value(payload)
        return {"host": host, "firmware": firmware or "Detected"} if firmware else None

    results = await asyncio.gather(
        *(inspect(host) for host in discovery_hosts(preferred_host))
    )
    return [result for result in results if result is not None]


def firmware_value(payload: dict[str, Any]) -> str | None:
    values = payload.get("values")
    if not isinstance(values, list):
        return None
    for value in values:
        if (
            isinstance(value, dict)
            and value.get("name") == "/sys/info/sw_rev"
            and isinstance(value.get("value"), str)
        ):
            return str(value["value"])
    return None
