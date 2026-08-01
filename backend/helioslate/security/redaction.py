from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from typing import Any

REDACTED = "[REDACTED]"
_SECRET_KEYS = re.compile(
    r"(authorization|cookie|session|token|password|secret|credential|serial|lmac|mac)",
    re.IGNORECASE,
)
_MAC = re.compile(r"\b(?:[0-9A-Fa-f]{2}:){5}[0-9A-Fa-f]{2}\b")
_AUTH = re.compile(r"\bBasic\s+[A-Za-z0-9+/=]{8,}\b", re.IGNORECASE)
_TOKEN = re.compile(r"\b[A-Za-z0-9_-]{40,}\b")
_SERIAL = re.compile(r"\b(?:ZT|PVS)[A-Za-z0-9]{8,}\b", re.IGNORECASE)
_WINDOWS_USER = re.compile(r"(?i)C:\\Users\\[^\\\s]+")


def redact_text(value: str) -> str:
    result = _MAC.sub(REDACTED, value)
    result = _AUTH.sub(f"Basic {REDACTED}", result)
    result = _SERIAL.sub(REDACTED, result)
    result = _TOKEN.sub(REDACTED, result)
    return _WINDOWS_USER.sub(r"C:\\Users\\[USER]", result)


def redact(value: Any) -> Any:
    if isinstance(value, Mapping):
        return {
            str(key): REDACTED if _SECRET_KEYS.search(str(key)) else redact(item)
            for key, item in value.items()
        }
    if isinstance(value, str):
        return redact_text(value)
    if isinstance(value, Sequence) and not isinstance(value, (str, bytes, bytearray)):
        return [redact(item) for item in value]
    return value


def contains_suspicious_secret(value: str) -> bool:
    return bool(
        _MAC.search(value)
        or _AUTH.search(value)
        or _SERIAL.search(value)
        or _TOKEN.search(value)
        or _WINDOWS_USER.search(value)
    )

