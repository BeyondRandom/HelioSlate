"""Check the Windows distribution, including compiled code, before packaging."""

from __future__ import annotations

import re
import socket
import sys
from pathlib import Path
from zipfile import ZipFile

import certifi
from check_publication_safety import (
    ROOT,
    SENSITIVE_NAMES,
    SENSITIVE_SUFFIXES,
    TAILSCALE_HOST,
    TEXT_PATTERNS,
)

APP = ROOT / "dist" / "HelioSlate"
CA_BUNDLE = "lib/certifi/cacert.pem"
MODULES = "lib/library.zip"
# Crypto libraries contain PEM delimiters as constants. Look for key data too.
KEY_DATA = re.compile(rb"-----BEGIN [A-Z ]*PRIVATE KEY-----\s+[A-Za-z0-9+/=]{24,}")
PROFILE = re.compile(rb"(?i)[a-z]:[/\\]+Users[/\\]+[^\x00\r\n]{1,512}\.py\b")
CREDENTIALS = [pattern for name, pattern in TEXT_PATTERNS.items() if name != "private key"]


def local_markers() -> set[bytes]:
    home = Path.home().as_posix()
    names = {home, home.replace("/", "\\"), home.replace("/", "\\\\"), socket.gethostname()}
    return {
        name.encode(encoding).lower()
        for name in names
        if name
        for encoding in ("utf-8", "utf-16-le")
    }


def inspect(name: str, data: bytes, markers: set[bytes]) -> str | None:
    path = Path(name)
    if name == CA_BUNDLE:
        if data != Path(certifi.where()).read_bytes():
            return "unexpected certificate bundle"
    elif (
        path.suffix.lower() in SENSITIVE_SUFFIXES
        or path.name.lower()
        in SENSITIVE_NAMES | {"credentials.json", "settings.json", "direct_url.json"}
        or path.name.lower().startswith(".env.")
        or data.startswith(b"SQLite format 3\x00")
    ):
        return "private runtime or credential file"
    if path.suffix.lower() == ".zip" and name != MODULES:
        return "uninspected archive"
    content = name.encode().lower() + b"\0" + data.lower()
    if any(marker in content for marker in markers):
        return "build computer name or home directory"
    if name.endswith(".pyc") and PROFILE.search(data):
        return "profile path in Python code"
    if KEY_DATA.search(data) or any(pattern.search(data) for pattern in CREDENTIALS):
        return "possible key or credential"
    if any(b".example.ts.net" not in hit.lower() for hit in TAILSCALE_HOST.findall(data)):
        return "possible private network address"
    return None


def main() -> int:
    markers = local_markers()
    count = 0
    findings = []

    def check(name: str, data: bytes) -> None:
        nonlocal count
        count += 1
        if issue := inspect(name, data, markers):
            findings.append(f"{name}: {issue}")

    for path in APP.rglob("*"):
        if path.is_file():
            check(path.relative_to(APP).as_posix(), path.read_bytes())
    with ZipFile(APP / MODULES) as modules:
        for entry in modules.infolist():
            if not entry.is_dir():
                check(f"{MODULES}/{entry.filename}", modules.read(entry))

    if findings:
        print(f"Package privacy check failed for {len(findings)} files.", file=sys.stderr)
        for finding in findings[:10]:
            print(f"- {finding}", file=sys.stderr)
        return 1
    print(f"Package privacy check passed for {count} files and archive entries.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
