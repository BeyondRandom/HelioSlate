from __future__ import annotations

import ipaddress
import os
import socket
import ssl
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID


def local_addresses() -> set[ipaddress.IPv4Address]:
    addresses = {ipaddress.IPv4Address("127.0.0.1")}
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            address = ipaddress.ip_address(info[4][0])
            if isinstance(address, ipaddress.IPv4Address) and address.is_private:
                addresses.add(address)
    except OSError:
        pass
    return addresses


def _protect_file(path: Path) -> None:
    os.chmod(path, 0o600)


def ensure_server_certificate(
    directory: Path,
    server_id: str,
    key_password: str | None = None,
) -> tuple[Path, Path, str]:
    certificate_path = directory / "server-certificate.pem"
    key_path = directory / "server-private-key.pem"
    if certificate_path.exists() and key_path.exists():
        certificate = x509.load_pem_x509_certificate(certificate_path.read_bytes())
        if key_password:
            key_bytes = key_path.read_bytes()
            try:
                serialization.load_pem_private_key(
                    key_bytes,
                    password=key_password.encode("utf-8"),
                )
            except TypeError:
                key = serialization.load_pem_private_key(key_bytes, password=None)
                key_path.write_bytes(
                    key.private_bytes(
                        serialization.Encoding.PEM,
                        serialization.PrivateFormat.PKCS8,
                        serialization.BestAvailableEncryption(
                            key_password.encode("utf-8")
                        ),
                    )
                )
        _protect_file(key_path)
        return certificate_path, key_path, certificate.fingerprint(hashes.SHA256()).hex()

    directory.mkdir(parents=True, exist_ok=True)
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "HelioSlate Home Server")])
    now = datetime.now(UTC)
    builder = (
        x509.CertificateBuilder()
        .subject_name(name)
        .issuer_name(name)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - timedelta(minutes=5))
        .not_valid_after(now + timedelta(days=3650))
        .add_extension(
            x509.SubjectAlternativeName(
                [
                    x509.DNSName("localhost"),
                    x509.DNSName(f"{server_id}.helioslate.local"),
                    *[x509.IPAddress(address) for address in sorted(local_addresses())],
                ]
            ),
            critical=False,
        )
    )
    certificate = builder.sign(private_key=key, algorithm=hashes.SHA256())
    key_path.write_bytes(
        key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            (
                serialization.BestAvailableEncryption(key_password.encode("utf-8"))
                if key_password
                else serialization.NoEncryption()
            ),
        )
    )
    _protect_file(key_path)
    certificate_path.write_bytes(certificate.public_bytes(serialization.Encoding.PEM))
    return certificate_path, key_path, certificate.fingerprint(hashes.SHA256()).hex()


def hardened_server_ssl_context(
    _: Any,
    default_factory: Callable[[], ssl.SSLContext],
) -> ssl.SSLContext:
    context = default_factory()
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    context.options |= ssl.OP_NO_COMPRESSION
    context.set_ciphers(
        "ECDHE+AESGCM:ECDHE+CHACHA20:DHE+AESGCM:!aNULL:!eNULL:!MD5:!DSS"
    )
    return context
