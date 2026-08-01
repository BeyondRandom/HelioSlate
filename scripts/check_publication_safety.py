from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path
from shutil import which

ROOT = Path(__file__).resolve().parents[1]
SENSITIVE_SUFFIXES = {
    ".cer",
    ".crt",
    ".db",
    ".dmp",
    ".har",
    ".key",
    ".log",
    ".mobileconfig",
    ".p12",
    ".pem",
    ".pfx",
    ".sqlite",
    ".sqlite3",
}
SENSITIVE_NAMES = {".env", "config.json"}
TEXT_PATTERNS = {
    "private key": re.compile(rb"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----"),
    "Tailscale credential": re.compile(rb"(?i)tskey-[A-Za-z0-9_-]{16,}"),
    "GitHub credential": re.compile(rb"(?i)gh[pousr]_[A-Za-z0-9]{20,}"),
    "Google API credential": re.compile(rb"AIza[0-9A-Za-z_-]{30,}"),
    "legacy hosted helper": re.compile(rb"(?i)chatgpt\.site"),
}
EMAIL = re.compile(rb"(?i)([A-Z0-9._%+-]+)@([A-Z0-9.-]+\.[A-Z]{2,})")
WINDOWS_HOME = re.compile(rb"(?i)[A-Z]:\\Users\\([^\\\r\n]+)")
POSIX_HOME = re.compile(rb"/(?:Users|home)/([^/\r\n]+)")
TAILSCALE_HOST = re.compile(rb"(?i)https://[a-z0-9-]+(?:\.[a-z0-9-]+)+\.ts\.net(?::\d+)?")
EXAMPLE_USERS = {b"example", b"person", b"someone", b"user"}
EXAMPLE_EMAIL_DOMAINS = {b"example.com", b"example.net", b"example.org"}


def publication_files() -> list[Path]:
    git = which("git")
    if git is None:
        raise RuntimeError("Git is required for the publication safety check")
    result = subprocess.run(  # noqa: S603 - resolved Git executable, fixed arguments
        [git, "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
        cwd=ROOT,
        check=True,
        capture_output=True,
    )
    return [ROOT / item.decode("utf-8") for item in result.stdout.split(b"\0") if item]


def main() -> int:
    findings: list[str] = []
    files = publication_files()
    for path in files:
        relative = path.relative_to(ROOT).as_posix()
        lower_name = path.name.casefold()
        if path.suffix.casefold() in SENSITIVE_SUFFIXES or lower_name in SENSITIVE_NAMES:
            findings.append(f"{relative}: sensitive runtime or credential file is tracked")
            continue
        try:
            content = path.read_bytes()
        except OSError as exc:
            findings.append(f"{relative}: could not inspect tracked file ({exc})")
            continue
        if b"\0" in content:
            continue
        for label, pattern in TEXT_PATTERNS.items():
            if pattern.search(content):
                findings.append(f"{relative}: contains a possible {label}")
        for match in EMAIL.finditer(content):
            if match.group(2).lower() not in EXAMPLE_EMAIL_DOMAINS:
                findings.append(f"{relative}: contains a non-example email address")
                break
        for pattern in (WINDOWS_HOME, POSIX_HOME):
            for match in pattern.finditer(content):
                if match.group(1).lower() not in EXAMPLE_USERS:
                    findings.append(f"{relative}: contains a personal home-directory path")
                    break
        for match in TAILSCALE_HOST.finditer(content):
            if b".example.ts.net" not in match.group(0).lower():
                findings.append(f"{relative}: contains a live-looking Tailscale hostname")
                break

    if findings:
        print("Publication safety check failed:", file=sys.stderr)
        for finding in sorted(set(findings)):
            print(f"- {finding}", file=sys.stderr)
        return 1
    print(f"Publication safety check passed for {len(files)} publication files.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
