from __future__ import annotations

import base64
import re
from types import TracebackType
from typing import Any, Self

import httpx

from helioslate.pvs.certificate import pinned_ssl_context, verify_certificate_pin
from helioslate.pvs.errors import AuthenticationError, PvsError
from helioslate.pvs.policy import QueryKind, ReadQuery, validate_private_host


class PublicPvsProbe:
    def __init__(self, host: str, timeout: float = 5.0) -> None:
        self.host = validate_private_host(host)
        self.timeout = timeout

    async def firmware(self) -> dict[str, Any]:
        query = ReadQuery.names("/sys/info/sw_rev")
        async with httpx.AsyncClient(
            timeout=self.timeout,
            follow_redirects=False,
            trust_env=False,
        ) as client:
            response = await client.get(f"http://{self.host}/vars?{query.encoded()}")
        response.raise_for_status()
        if response.headers.get("content-type", "").split(";")[0] != "application/json":
            raise PvsError("PVS firmware endpoint did not return JSON")
        payload = response.json()
        if not isinstance(payload, dict):
            raise PvsError("PVS firmware response was not an object")
        return payload

    async def owner_credential(
        self,
        approved_fingerprint: str,
        approved_certificate_pem: str,
    ) -> str:
        """Derive the owner credential without returning or persisting the full serial."""
        await verify_certificate_pin(self.host, approved_fingerprint)
        query = ReadQuery.names("/sys/info/serialnum")
        async with httpx.AsyncClient(
            base_url=f"https://{self.host}",
            verify=pinned_ssl_context(approved_certificate_pem),
            timeout=self.timeout,
            follow_redirects=False,
            trust_env=False,
        ) as client:
            response = await client.get(f"/vars?{query.encoded()}")
        response.raise_for_status()
        if response.headers.get("content-type", "").split(";")[0] != "application/json":
            raise PvsError("PVS identity endpoint did not return JSON")
        payload = response.json()
        values = payload.get("values") if isinstance(payload, dict) else None
        if not isinstance(values, list):
            raise PvsError("PVS serial is not available without authentication")
        serial = next(
            (
                value.get("value")
                for value in values
                if isinstance(value, dict)
                and value.get("name") == "/sys/info/serialnum"
            ),
            None,
        )
        if (
            not isinstance(serial, str)
            or not re.fullmatch(r"[A-Za-z0-9]{5,64}", serial)
        ):
            raise PvsError("PVS serial is not available without authentication")
        return serial[-5:].upper()


class ReadOnlyPvsTransport:
    """A closed, GET-only PVS transport with no arbitrary URL/query interface."""

    def __init__(
        self,
        host: str,
        credential: str,
        approved_fingerprint: str,
        approved_certificate_pem: str,
        timeout: float = 8.0,
    ) -> None:
        self.host = validate_private_host(host)
        if len(credential) != 5:
            raise ValueError("The PVS owner credential must contain exactly five characters")
        self._credential = credential
        self._fingerprint = approved_fingerprint
        self._certificate_pem = approved_certificate_pem
        self._timeout = timeout
        self._client: httpx.AsyncClient | None = None

    async def __aenter__(self) -> Self:
        await verify_certificate_pin(self.host, self._fingerprint)
        context = pinned_ssl_context(self._certificate_pem)
        self._client = httpx.AsyncClient(
            base_url=f"https://{self.host}",
            verify=context,
            timeout=self._timeout,
            follow_redirects=False,
            trust_env=False,
        )
        token = base64.b64encode(f"ssm_owner:{self._credential}".encode()).decode("ascii")
        response = await self._client.get(
            "/auth?login",
            headers={"Authorization": f"Basic {token}"},
        )
        if response.status_code in {401, 403}:
            await self._client.aclose()
            self._client = None
            raise AuthenticationError("PVS owner authentication was rejected")
        response.raise_for_status()
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc_value: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        client, self._client = self._client, None
        if client is not None:
            try:
                await client.get("/auth?logout")
            finally:
                await client.aclose()

    async def read(self, query: ReadQuery) -> dict[str, Any]:
        if self._client is None:
            raise RuntimeError("ReadOnlyPvsTransport must be used as an async context manager")
        response = await self._client.get(f"/vars?{query.encoded()}")
        try:
            response.raise_for_status()
        except httpx.HTTPStatusError as error:
            raise PvsError(
                f"PVS rejected the read-only {query.kind.value} query "
                f"(HTTP {response.status_code})"
            ) from error
        payload = response.json()
        if not isinstance(payload, dict):
            raise PvsError("PVS Varserver response was not an object")
        return payload

    async def read_optional_match(self, query: ReadQuery) -> dict[str, Any]:
        """Return an empty result when supported firmware has no matching devices."""
        if query.kind is not QueryKind.MATCH:
            raise ValueError("Optional reads are restricted to match queries")
        try:
            return await self.read(query)
        except PvsError as error:
            cause = error.__cause__
            if (
                isinstance(cause, httpx.HTTPStatusError)
                and cause.response.status_code == 400
            ):
                return {}
            raise
