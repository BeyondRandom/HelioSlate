from __future__ import annotations

import asyncio
import hashlib
import socket
import ssl
from dataclasses import dataclass

from cryptography import x509
from cryptography.hazmat.primitives import serialization

from helioslate.pvs.errors import CertificateChangedError, CertificateNotTrustedError
from helioslate.pvs.policy import validate_private_host


@dataclass(frozen=True, slots=True)
class CertificateIdentity:
    fingerprint: str
    pem: str
    subject: str
    issuer: str
    not_before: str
    not_after: str

    @property
    def short_fingerprint(self) -> str:
        return "…".join(("", self.fingerprint[-17:]))


def format_fingerprint(der: bytes) -> str:
    digest = hashlib.sha256(der).hexdigest().upper()
    return ":".join(digest[index : index + 2] for index in range(0, len(digest), 2))


def inspect_certificate_sync(
    host: str,
    port: int = 443,
    timeout: float = 5.0,
) -> CertificateIdentity:
    safe_host = validate_private_host(host)
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    context.check_hostname = False
    context.verify_mode = ssl.CERT_NONE
    with socket.create_connection((safe_host, port), timeout=timeout) as raw_socket:
        with context.wrap_socket(raw_socket, server_hostname=safe_host) as tls_socket:
            der = tls_socket.getpeercert(binary_form=True)
    if der is None:
        raise CertificateNotTrustedError("The PVS did not provide a certificate")
    certificate = x509.load_der_x509_certificate(der)
    return CertificateIdentity(
        fingerprint=format_fingerprint(der),
        pem=certificate.public_bytes(serialization.Encoding.PEM).decode("ascii"),
        subject=certificate.subject.rfc4514_string(),
        issuer=certificate.issuer.rfc4514_string(),
        not_before=certificate.not_valid_before_utc.isoformat(),
        not_after=certificate.not_valid_after_utc.isoformat(),
    )


async def inspect_certificate(host: str, port: int = 443) -> CertificateIdentity:
    return await asyncio.to_thread(inspect_certificate_sync, host, port)


async def verify_certificate_pin(
    host: str,
    approved_fingerprint: str | None,
) -> CertificateIdentity:
    if not approved_fingerprint:
        raise CertificateNotTrustedError("The PVS certificate has not been approved")
    identity = await inspect_certificate(host)
    if identity.fingerprint != approved_fingerprint:
        raise CertificateChangedError(
            "The PVS certificate changed; authentication was stopped before sending credentials"
        )
    return identity


def pinned_ssl_context(certificate_pem: str | None) -> ssl.SSLContext:
    if not certificate_pem:
        raise CertificateNotTrustedError("The approved PVS certificate is unavailable")
    context = ssl.create_default_context(cadata=certificate_pem)
    context.check_hostname = False
    if hasattr(ssl, "VERIFY_X509_PARTIAL_CHAIN"):
        context.verify_flags |= ssl.VERIFY_X509_PARTIAL_CHAIN
    return context
