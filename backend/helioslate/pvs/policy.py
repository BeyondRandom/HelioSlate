from __future__ import annotations

import ipaddress
import re
from dataclasses import dataclass
from enum import StrEnum
from urllib.parse import urlencode

from helioslate.pvs.errors import ReadOnlyPolicyError

_PATH = re.compile(r"^/[A-Za-z0-9_.\-/]+$")
_MATCH = re.compile(r"^[A-Za-z0-9_.\-/]+$")
_CACHE = re.compile(r"^[A-Za-z][A-Za-z0-9_-]{0,63}$")
_TAG = re.compile(r"^[A-Za-z0-9_.:-]{1,64}$")

CACHE_LIVE = "hs_live"
CACHE_METERS = "hs_meters"
CACHE_INVERTERS = "hs_inverters"


def validate_private_host(host: str) -> str:
    candidate = host.strip()
    try:
        address = ipaddress.ip_address(candidate)
    except ValueError as exc:
        raise ValueError("PVS address must be a literal private-network IP address") from exc
    if not (address.is_private or address.is_link_local):
        raise ValueError("PVS address must be private or link-local")
    return address.compressed


class QueryKind(StrEnum):
    NAMES = "name"
    MATCH = "match"
    TAG = "tag"
    CACHE = "cache"


@dataclass(frozen=True, slots=True)
class ReadQuery:
    kind: QueryKind
    value: str
    cache_id: str | None = None
    object_format: bool = True

    @classmethod
    def names(cls, *paths: str) -> ReadQuery:
        if not paths:
            raise ReadOnlyPolicyError("At least one variable path is required")
        for path in paths:
            cls._validate_path(path)
        return cls(QueryKind.NAMES, ",".join(paths), object_format=False)

    @classmethod
    def match(cls, fragment: str, *, cache_id: str | None = None) -> ReadQuery:
        cls._reject_mutation_text(fragment)
        if not _MATCH.fullmatch(fragment):
            raise ReadOnlyPolicyError("Invalid match selector")
        cls._validate_cache(cache_id)
        return cls(QueryKind.MATCH, fragment, cache_id=cache_id)

    @classmethod
    def tag(cls, tag: str, *, cache_id: str | None = None) -> ReadQuery:
        cls._reject_mutation_text(tag)
        if not _TAG.fullmatch(tag):
            raise ReadOnlyPolicyError("Invalid tag selector")
        cls._validate_cache(cache_id)
        return cls(QueryKind.TAG, tag, cache_id=cache_id)

    @classmethod
    def cached(cls, cache_id: str) -> ReadQuery:
        cls._validate_cache(cache_id)
        return cls(QueryKind.CACHE, cache_id)

    @staticmethod
    def _validate_path(path: str) -> None:
        ReadQuery._reject_mutation_text(path)
        if not _PATH.fullmatch(path):
            raise ReadOnlyPolicyError(f"Invalid variable path: {path!r}")
        if not path.startswith(("/sys/info/", "/sys/livedata/", "/sys/devices/")):
            raise ReadOnlyPolicyError("Variable path is outside approved read roots")

    @staticmethod
    def _validate_cache(cache_id: str | None) -> None:
        if cache_id is None:
            return
        ReadQuery._reject_mutation_text(cache_id)
        if not _CACHE.fullmatch(cache_id):
            raise ReadOnlyPolicyError("Invalid cache identifier")

    @staticmethod
    def _reject_mutation_text(value: str) -> None:
        folded = value.casefold()
        if "set" in folded or "=" in value or "?" in value or "&" in value:
            raise ReadOnlyPolicyError("Mutation or query syntax is prohibited")

    def encoded(self) -> str:
        params: list[tuple[str, str]] = [(self.kind.value, self.value)]
        if self.object_format:
            params.append(("fmt", "obj"))
        if self.cache_id and self.kind is not QueryKind.CACHE:
            params.append(("cache", self.cache_id))
        encoded = urlencode(params, safe="/,")
        if "set=" in encoded.casefold():
            raise ReadOnlyPolicyError("Mutation selector is prohibited")
        return encoded
