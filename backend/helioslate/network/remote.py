from __future__ import annotations

import asyncio
import hmac
import socket
import ssl
from urllib.parse import urlparse

import httpx
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization

from helioslate.pvs.policy import validate_private_host


def normalize_server_url(server_url: str) -> str:
    parsed = urlparse(server_url)
    if (
        parsed.scheme != "https"
        or not parsed.hostname
        or parsed.username
        or parsed.password
        or parsed.path not in {"", "/"}
        or parsed.params
        or parsed.query
        or parsed.fragment
    ):
        raise ValueError("The HelioSlate server URL must be a plain HTTPS origin")
    validate_private_host(parsed.hostname)
    port = parsed.port or 443
    if port < 1024 or port > 65535:
        raise ValueError("The HelioSlate server port must be between 1024 and 65535")
    return f"https://{parsed.hostname}:{port}"


def certificate_identity(server_url: str) -> tuple[str, str]:
    normalized = normalize_server_url(server_url)
    parsed = urlparse(normalized)
    assert parsed.hostname is not None
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    context.check_hostname = False
    context.verify_mode = ssl.CERT_NONE
    with socket.create_connection((parsed.hostname, parsed.port or 443), timeout=5) as raw:
        with context.wrap_socket(raw, server_hostname=parsed.hostname) as wrapped:
            der = wrapped.getpeercert(binary_form=True)
    if der is None:
        raise ValueError("The HelioSlate server did not provide a certificate")
    certificate = x509.load_der_x509_certificate(der)
    pem = certificate.public_bytes(serialization.Encoding.PEM).decode("ascii")
    return pem, certificate.fingerprint(hashes.SHA256()).hex()


class RemoteServerClient:
    def __init__(self, server_url: str, certificate_pem: str, token: str) -> None:
        self.server_url = normalize_server_url(server_url)
        self.certificate_pem = certificate_pem
        self.token = token

    async def request_json(self, path: str) -> object:
        response = await self.request(path)
        return response.json()

    async def request_bytes(self, path: str) -> tuple[bytes, str, str | None]:
        response = await self.request(path)
        return (
            response.content,
            response.headers.get("content-type", "application/octet-stream"),
            response.headers.get("content-disposition"),
        )

    async def request(self, path: str) -> httpx.Response:
        context = ssl.create_default_context(cadata=self.certificate_pem)
        # The exact self-signed certificate is pinned during physical pairing.
        # Disabling hostname comparison lets a DHCP address change without
        # weakening certificate identity.
        context.check_hostname = False
        async with httpx.AsyncClient(
            verify=context,
            headers={"Authorization": f"Bearer {self.token}"},
            timeout=15,
        ) as client:
            response = await client.get(f"{self.server_url}{path}")
            response.raise_for_status()
            return response


async def claim_remote_server(
    server_url: str,
    certificate_pem: str,
    pairing_code: str,
    client_name: str,
    expected_certificate_fingerprint: str,
    *,
    wait_seconds: int = 600,
) -> dict[str, object]:
    server_url = normalize_server_url(server_url)
    certificate = x509.load_pem_x509_certificate(certificate_pem.encode("ascii"))
    actual_fingerprint = certificate.fingerprint(hashes.SHA256()).hex()
    if not hmac.compare_digest(
        actual_fingerprint,
        expected_certificate_fingerprint.casefold(),
    ):
        raise ValueError("The host certificate changed before pairing")
    context = ssl.create_default_context(cadata=certificate_pem)
    context.check_hostname = False
    async with httpx.AsyncClient(verify=context, timeout=15) as client:
        response = await client.post(
            f"{server_url.rstrip('/')}/api/v1/pairing/claim",
            json={"pairing_code": pairing_code, "client_name": client_name},
        )
        response.raise_for_status()
        payload = response.json()
        if not isinstance(payload, dict):
            raise ValueError("The HelioSlate server returned an invalid pairing response")
        request_id = payload.get("request_id")
        request_secret = payload.get("request_secret")
        if not isinstance(request_id, str) or not isinstance(request_secret, str):
            raise ValueError("The HelioSlate server returned an invalid approval request")
        attempts = max(1, wait_seconds // 2)
        for _ in range(attempts):
            await asyncio.sleep(2)
            status_response = await client.get(
                f"{server_url}/api/v1/pairing/requests/{request_id}/status",
                headers={"X-HelioSlate-Claim": request_secret},
            )
            status_response.raise_for_status()
            status_payload = status_response.json()
            if not isinstance(status_payload, dict):
                raise ValueError("The HelioSlate server returned an invalid approval status")
            status = status_payload.get("status")
            if status == "approved":
                token = status_payload.get("access_token")
                if not isinstance(token, str):
                    raise ValueError("The approved host did not return a device credential")
                server_id = payload.get("server_id")
                server_name = payload.get("server_name")
                return {
                    "access_token": token,
                    "server_id": server_id,
                    "server_name": server_name,
                }
            if status == "denied":
                raise PermissionError("The household owner denied this request")
            if status in {"expired", "claimed"}:
                raise TimeoutError("The pairing request expired; create a new code")
        raise TimeoutError("The household owner did not approve this request in time")
