from datetime import UTC, datetime
from pathlib import Path

import pytest
from cryptography import x509
from cryptography.hazmat.primitives import serialization

from helioslate.network.pairing import PairingStore
from helioslate.network.tls import ensure_server_certificate


def test_pairing_code_is_single_use_and_tokens_are_not_returned_later(
    tmp_path: Path,
) -> None:
    store = PairingStore(tmp_path / "network.db")
    code, expires_at = store.create_code()
    assert len(code) == 6
    assert expires_at > datetime.now(UTC)

    request = store.request_access(code, "Kitchen tablet")
    assert request is not None
    request_id, request_secret, _ = request
    assert store.request_access(code, "Second attempt") is None
    assert store.request_status(request_id, request_secret) == {"status": "pending"}
    assert store.decide(request_id, approve=True) is True
    approved = store.request_status(request_id, request_secret)
    assert approved is not None
    assert approved["status"] == "approved"
    token = approved["access_token"]
    assert store.authorize(token) is True
    assert store.authorize("not-the-token") is False

    clients = store.clients()
    assert clients[0]["name"] == "Kitchen tablet"
    assert "access_token" not in clients[0]


def test_new_pairing_code_invalidates_previous_code(tmp_path: Path) -> None:
    store = PairingStore(tmp_path / "network.db")
    old_code, _ = store.create_code()
    new_code, _ = store.create_code()
    assert store.request_access(old_code, "Old") is None
    assert store.request_access(new_code, "New") is not None


def test_pairing_code_locks_after_repeated_guesses(tmp_path: Path) -> None:
    store = PairingStore(tmp_path / "network.db")
    code, _ = store.create_code()
    for _ in range(8):
        assert store.request_access("000000", "Guess") is None
    assert store.request_access(code, "Too late") is None


def test_owner_can_deny_and_revoke_dashboard_access(tmp_path: Path) -> None:
    store = PairingStore(tmp_path / "network.db")
    code, _ = store.create_code()
    request = store.request_access(code, "Guest laptop")
    assert request is not None
    request_id, request_secret, _ = request
    assert store.decide(request_id, approve=False) is True
    assert store.request_status(request_id, request_secret) == {"status": "denied"}

    code, _ = store.create_code()
    approved_request = store.request_access(code, "Family laptop")
    assert approved_request is not None
    approved_id, approved_secret, _ = approved_request
    assert store.decide(approved_id, approve=True) is True
    status = store.request_status(approved_id, approved_secret)
    assert status is not None
    token = status["access_token"]
    client_id = store.clients()[0]["id"]
    assert isinstance(client_id, str)
    assert store.revoke(client_id) is True
    assert store.authorize(token) is False


def test_server_certificate_is_stable_and_identifies_private_addresses(
    tmp_path: Path,
) -> None:
    certificate_path, key_path, fingerprint = ensure_server_certificate(
        tmp_path,
        "server-id",
        "test-key-password",
    )
    second_certificate, second_key, second_fingerprint = ensure_server_certificate(
        tmp_path,
        "server-id",
        "test-key-password",
    )
    assert certificate_path == second_certificate
    assert key_path == second_key
    assert fingerprint == second_fingerprint
    with pytest.raises(TypeError):
        serialization.load_pem_private_key(key_path.read_bytes(), password=None)
    serialization.load_pem_private_key(
        key_path.read_bytes(),
        password=b"test-key-password",
    )
    certificate = x509.load_pem_x509_certificate(certificate_path.read_bytes())
    alternatives = certificate.extensions.get_extension_for_class(
        x509.SubjectAlternativeName
    ).value
    assert "localhost" in alternatives.get_values_for_type(x509.DNSName)


def test_existing_plaintext_server_key_is_encrypted_during_upgrade(
    tmp_path: Path,
) -> None:
    certificate_path, key_path, fingerprint = ensure_server_certificate(
        tmp_path,
        "server-id",
    )
    serialization.load_pem_private_key(key_path.read_bytes(), password=None)
    upgraded_certificate, upgraded_key, upgraded_fingerprint = ensure_server_certificate(
        tmp_path,
        "server-id",
        "upgrade-password",
    )
    assert upgraded_certificate == certificate_path
    assert upgraded_key == key_path
    assert upgraded_fingerprint == fingerprint
    with pytest.raises(TypeError):
        serialization.load_pem_private_key(key_path.read_bytes(), password=None)
    serialization.load_pem_private_key(
        key_path.read_bytes(),
        password=b"upgrade-password",
    )
