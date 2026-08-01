from __future__ import annotations

import json
import secrets
import sys
from dataclasses import dataclass
from typing import Protocol

import keyring

if sys.platform == "win32":
    from keyring.backends.Windows import WinVaultKeyring

    keyring.set_keyring(WinVaultKeyring())  # type: ignore[no-untyped-call]

SERVICE_NAME = "HelioSlate.PVS"
SERVER_SERVICE_NAME = "HelioSlate.Server"
NETWORK_SERVICE_NAME = "HelioSlate.Network"
TAILSCALE_SERVICE_NAME = "HelioSlate.Tailscale"
TAILSCALE_OAUTH_SERVICE_NAME = "HelioSlate.Tailscale.OAuth"
EMAIL_SERVICE_NAME = "HelioSlate.Email"


def credential_username(host: str) -> str:
    return f"ssm_owner@{host}"


class CredentialStore(Protocol):
    def get(self, host: str) -> str | None: ...

    def set(self, host: str, secret: str) -> None: ...

    def delete(self, host: str) -> None: ...


class WindowsCredentialStore:
    def get(self, host: str) -> str | None:
        return keyring.get_password(SERVICE_NAME, credential_username(host))

    def set(self, host: str, secret: str) -> None:
        if len(secret) != 5:
            raise ValueError("The PVS owner credential must contain exactly five characters")
        keyring.set_password(SERVICE_NAME, credential_username(host), secret)

    def delete(self, host: str) -> None:
        try:
            keyring.delete_password(SERVICE_NAME, credential_username(host))
        except keyring.errors.PasswordDeleteError:
            pass


class ServerCredentialStore:
    def get(self, server_url: str) -> str | None:
        return keyring.get_password(SERVER_SERVICE_NAME, server_url)

    def set(self, server_url: str, secret: str) -> None:
        if len(secret) < 32:
            raise ValueError("The paired-server token is invalid")
        keyring.set_password(SERVER_SERVICE_NAME, server_url, secret)

    def delete(self, server_url: str) -> None:
        try:
            keyring.delete_password(SERVER_SERVICE_NAME, server_url)
        except keyring.errors.PasswordDeleteError:
            pass


class NetworkCredentialStore:
    def get_or_create_key_password(self, server_id: str) -> str:
        existing = keyring.get_password(NETWORK_SERVICE_NAME, server_id)
        if existing:
            return existing
        password = secrets.token_urlsafe(32)
        keyring.set_password(NETWORK_SERVICE_NAME, server_id, password)
        return password


class TailscaleCredentialStore:
    def get(self, server_id: str) -> str | None:
        return keyring.get_password(TAILSCALE_SERVICE_NAME, server_id)

    def set(self, server_id: str, secret: str) -> None:
        if len(secret.strip()) < 20:
            raise ValueError("The Tailscale credential is invalid")
        keyring.set_password(TAILSCALE_SERVICE_NAME, server_id, secret.strip())

    def delete(self, server_id: str) -> None:
        try:
            keyring.delete_password(TAILSCALE_SERVICE_NAME, server_id)
        except keyring.errors.PasswordDeleteError:
            pass


@dataclass(frozen=True)
class TailscaleOAuthCredentials:
    client_id: str
    client_secret: str


class TailscaleOAuthCredentialStore:
    def get(self, server_id: str) -> TailscaleOAuthCredentials | None:
        raw = keyring.get_password(TAILSCALE_OAUTH_SERVICE_NAME, server_id)
        if not raw:
            return None
        try:
            payload = json.loads(raw)
            client_id = str(payload["client_id"]).strip()
            client_secret = str(payload["client_secret"]).strip()
        except (KeyError, TypeError, ValueError, json.JSONDecodeError):
            return None
        if len(client_id) < 8 or len(client_secret) < 20:
            return None
        return TailscaleOAuthCredentials(client_id, client_secret)

    def set(self, server_id: str, client_id: str, client_secret: str) -> None:
        clean_id = client_id.strip()
        clean_secret = client_secret.strip()
        if len(clean_id) < 8 or len(clean_secret) < 20:
            raise ValueError("The Tailscale OAuth client ID or secret is invalid")
        keyring.set_password(
            TAILSCALE_OAUTH_SERVICE_NAME,
            server_id,
            json.dumps(
                {"client_id": clean_id, "client_secret": clean_secret},
                separators=(",", ":"),
            ),
        )

    def delete(self, server_id: str) -> None:
        try:
            keyring.delete_password(TAILSCALE_OAUTH_SERVICE_NAME, server_id)
        except keyring.errors.PasswordDeleteError:
            pass


class EmailCredentialStore:
    def get(self, server_id: str) -> str | None:
        return keyring.get_password(EMAIL_SERVICE_NAME, server_id)

    def set(self, server_id: str, secret: str) -> None:
        if len(secret) < 4:
            raise ValueError("The email app password is invalid")
        keyring.set_password(EMAIL_SERVICE_NAME, server_id, secret)

    def delete(self, server_id: str) -> None:
        try:
            keyring.delete_password(EMAIL_SERVICE_NAME, server_id)
        except keyring.errors.PasswordDeleteError:
            pass
