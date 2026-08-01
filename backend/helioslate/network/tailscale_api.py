from __future__ import annotations

import threading
import time
from collections.abc import Callable
from typing import Any

import httpx

TAILSCALE_OAUTH_SCOPES = ("devices:core:read", "devices_invites")


class TailscaleApiError(RuntimeError):
    pass


class TailscaleOAuthTokenSource:
    def __init__(
        self,
        client_id: str,
        client_secret: str,
        *,
        transport: httpx.BaseTransport | None = None,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._client_id = client_id
        self._client_secret = client_secret
        self._client = httpx.Client(
            base_url="https://api.tailscale.com",
            timeout=15,
            transport=transport,
        )
        self._clock = clock
        self._lock = threading.Lock()
        self._access_token: str | None = None
        self._expires_at = 0.0

    def get_token(self) -> str:
        with self._lock:
            if self._access_token and self._clock() < self._expires_at - 60:
                return self._access_token
            try:
                response = self._client.post(
                    "/api/v2/oauth/token",
                    data={
                        "client_id": self._client_id,
                        "client_secret": self._client_secret,
                        "scope": " ".join(TAILSCALE_OAUTH_SCOPES),
                    },
                )
                response.raise_for_status()
                payload = response.json()
                token = str(payload.get("access_token") or "").strip()
                expires_in = int(payload.get("expires_in") or 0)
                if len(token) < 20 or expires_in <= 0:
                    raise ValueError("The OAuth response was incomplete.")
            except httpx.HTTPStatusError as exc:
                raise TailscaleApiError(
                    "Tailscale rejected the OAuth client. Check its ID, secret, and scopes."
                ) from exc
            except (httpx.HTTPError, TypeError, ValueError) as exc:
                raise TailscaleApiError(
                    "Tailscale could not issue a secure OAuth access token."
                ) from exc
            self._access_token = token
            self._expires_at = self._clock() + expires_in
            return token


class TailscaleApiClient:
    def __init__(
        self,
        credential: str | None = None,
        *,
        token_source: TailscaleOAuthTokenSource | None = None,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        if (credential is None) == (token_source is None):
            raise ValueError("Provide exactly one Tailscale credential source")
        self._credential = credential
        self._token_source = token_source
        self._client = httpx.Client(
            base_url="https://api.tailscale.com/api/v2",
            timeout=15,
            transport=transport,
        )

    @classmethod
    def from_oauth(
        cls,
        client_id: str,
        client_secret: str,
        *,
        transport: httpx.BaseTransport | None = None,
        clock: Callable[[], float] = time.monotonic,
    ) -> TailscaleApiClient:
        return cls(
            token_source=TailscaleOAuthTokenSource(
                client_id,
                client_secret,
                transport=transport,
                clock=clock,
            ),
            transport=transport,
        )

    def _authorization(self) -> dict[str, str]:
        token = (
            self._token_source.get_token()
            if self._token_source is not None
            else self._credential
        )
        if token is None:
            raise TailscaleApiError("The Tailscale credential is unavailable.")
        return {"Authorization": f"Bearer {token}"}

    def _json(self, method: str, path: str, **kwargs: Any) -> Any:
        try:
            headers = dict(kwargs.pop("headers", {}))
            headers.update(self._authorization())
            response = self._client.request(method, path, headers=headers, **kwargs)
            response.raise_for_status()
            return response.json() if response.content else None
        except httpx.HTTPStatusError as exc:
            status = exc.response.status_code
            if status == 400:
                try:
                    message = str(exc.response.json().get("message") or "")
                except (AttributeError, TypeError, ValueError):
                    message = ""
                if message == "API access token must be user-owned":
                    raise TailscaleApiError(
                        "Tailscale only permits a user-owned API access token to "
                        "create machine shares. Scoped OAuth credentials can list "
                        "devices, but cannot create invitations."
                    ) from exc
            raise TailscaleApiError(
                f"Tailscale rejected the request ({status}). Check the credential and scopes."
            ) from exc
        except (httpx.HTTPError, ValueError) as exc:
            raise TailscaleApiError("Tailscale could not be reached safely.") from exc

    def list_devices(self) -> list[dict[str, Any]]:
        payload = self._json("GET", "/tailnet/-/devices")
        devices = payload.get("devices", []) if isinstance(payload, dict) else payload
        return [row for row in devices or [] if isinstance(row, dict)]

    def find_device(self, dns_name: str) -> dict[str, Any]:
        target = dns_name.rstrip(".").casefold()
        for device in self.list_devices():
            names = {
                str(device.get("dnsName", "")).rstrip(".").casefold(),
                str(device.get("hostname", "")).rstrip(".").casefold(),
                str(device.get("name", "")).rstrip(".").casefold(),
            }
            if target in names or target.split(".", 1)[0] in names:
                return device
        raise TailscaleApiError(
            "This HelioSlate host was not found in the configured Tailscale network."
        )

    def create_device_invite(
        self,
        device_id: str,
        *,
        email: str | None = None,
    ) -> dict[str, Any]:
        invitation: dict[str, Any] = {
            "multiUse": False,
            "allowExitNode": False,
        }
        if email:
            invitation["email"] = email
        payload = self._json(
            "POST",
            f"/device/{device_id}/device-invites",
            json=[invitation],
        )
        if not isinstance(payload, list) or not payload or not isinstance(payload[0], dict):
            raise TailscaleApiError("Tailscale returned an invalid invitation.")
        return payload[0]

    def list_device_invites(self, device_id: str) -> list[dict[str, Any]]:
        payload = self._json("GET", f"/device/{device_id}/device-invites")
        return [row for row in payload or [] if isinstance(row, dict)]

    def delete_device_invite(self, invite_id: str) -> None:
        self._json("DELETE", f"/device-invites/{invite_id}")
