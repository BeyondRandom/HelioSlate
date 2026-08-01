from __future__ import annotations

import argparse
import asyncio
import json
from datetime import UTC, datetime
from pathlib import Path

from helioslate.config import ConfigStore
from helioslate.pvs.credentials import WindowsCredentialStore
from helioslate.pvs.policy import CACHE_LIVE, ReadQuery
from helioslate.pvs.transport import ReadOnlyPvsTransport
from helioslate.security.redaction import redact


async def capture(output: Path) -> int:
    config = ConfigStore().load()
    credential = WindowsCredentialStore().get(config.pvs_host)
    if not credential:
        raise RuntimeError("No owner credential is stored for the configured PVS")
    if not config.approved_fingerprint or not config.approved_certificate_pem:
        raise RuntimeError("The configured PVS certificate has not been approved")
    queries = {
        "gateway": ReadQuery.names(
            "/sys/info/model",
            "/sys/info/hwrev",
            "/sys/info/sw_rev",
        ),
        "livedata": ReadQuery.match("livedata", cache_id=CACHE_LIVE),
        "meters": ReadQuery.match("meter/data"),
        "inverters": ReadQuery.match("inverter/data"),
    }
    captured: dict[str, object] = {
        "captured_at": datetime.now(UTC).isoformat(),
        "firmware_mapping_status": "unverified",
    }
    async with ReadOnlyPvsTransport(
        config.pvs_host,
        credential,
        config.approved_fingerprint,
        config.approved_certificate_pem,
    ) as transport:
        for name, query in queries.items():
            captured[name] = await transport.read(query)
    await asyncio.to_thread(output.parent.mkdir, parents=True, exist_ok=True)
    await asyncio.to_thread(
        output.write_text,
        json.dumps(redact(captured), indent=2) + "\n",
        encoding="utf-8",
    )
    return 0


def main() -> None:
    parser = argparse.ArgumentParser(description="Capture sanitized read-only PVS fixtures")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    raise SystemExit(asyncio.run(capture(args.output)))


if __name__ == "__main__":
    main()
