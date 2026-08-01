from __future__ import annotations

import argparse
import asyncio
import json

from helioslate.config import DEFAULT_PVS_HOST
from helioslate.pvs.transport import PublicPvsProbe
from helioslate.security.redaction import redact


async def run(host: str) -> int:
    payload = await PublicPvsProbe(host).firmware()
    print(json.dumps(redact(payload), indent=2))
    return 0


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the public read-only PVS firmware probe")
    parser.add_argument("--host", default=DEFAULT_PVS_HOST)
    args = parser.parse_args()
    raise SystemExit(asyncio.run(run(args.host)))


if __name__ == "__main__":
    main()

