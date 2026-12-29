from __future__ import annotations

import asyncio
import ipaddress
import json
import logging
import secrets
import time
from collections import defaultdict, deque
from collections.abc import AsyncIterator, Callable
from concurrent.futures import Future, ThreadPoolExecutor
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from email.errors import HeaderParseError
from email.headerregistry import Address
from io import BytesIO
from pathlib import Path
from threading import Lock
from typing import Any
from urllib.parse import urlparse

import httpx
import qrcode
from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse, JSONResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles

from helioslate import __version__
from helioslate.api.schemas import (
    CredentialRequest,
    EmailIntegrationRequest,
    HostRequest,
    HouseholdInvitationRequest,
    HouseholdNameRequest,
    ModeRequest,
    NodeConnectRequest,
    NodeHostRequest,
    PairingClaimRequest,
    RemoteAccessEnableRequest,
    RemoteServerRequest,
    TailscaleIntegrationRequest,
    TailscaleOAuthIntegrationRequest,
    TariffRequest,
    TrustRequest,
    ViewerUpdateRequest,
    WeatherLocationRequest,
)
from helioslate.config import AppConfig, ConfigStore, default_data_dir
from helioslate.diagnostics.export import create_diagnostics_zip
from helioslate.network.access import HouseholdStore, normalize_login
from helioslate.network.invitations import (
    dashboard_update_draft,
    invitation_email_draft,
    mailto_url,
    onboarding_url,
    send_dashboard_update,
    send_invitation_email,
)
from helioslate.network.pairing import PairingStore
from helioslate.network.remote import (
    RemoteServerClient,
    certificate_identity,
    claim_remote_server,
)
from helioslate.network.tailscale import (
    TailscaleFunnelError,
    disable_onboarding_funnel,
    enable_onboarding_funnel,
    normalize_remote_url,
    onboarding_funnel_status,
    status_payload,
)
from helioslate.network.tailscale_api import TailscaleApiClient, TailscaleApiError
from helioslate.network.tls import local_addresses
from helioslate.pvs.certificate import inspect_certificate
from helioslate.pvs.credentials import (
    EmailCredentialStore,
    ServerCredentialStore,
    TailscaleCredentialStore,
    TailscaleOAuthCredentialStore,
    WindowsCredentialStore,
)
from helioslate.pvs.discovery import discover_pvs
from helioslate.pvs.errors import CertificateChangedError, CertificateNotTrustedError
from helioslate.pvs.policy import ReadQuery
from helioslate.pvs.transport import PublicPvsProbe, ReadOnlyPvsTransport
from helioslate.services.collector import Collector
from helioslate.services.weather import WeatherService, WeatherUnavailable
from helioslate.storage.history import HistoryStore

logger = logging.getLogger(__name__)


def packaged_static_dir() -> Path:
    packaged = Path(__file__).resolve().parent / "static"
    source_build = Path(__file__).resolve().parents[2] / "frontend" / "dist"
    return packaged if packaged.exists() else source_build


def create_app(
    *,
    config_store: ConfigStore | None = None,
    data_dir: Path | None = None,
    static_dir: Path | None = None,
    run_collector: bool = True,
    force_remote_portal: bool = False,
) -> FastAPI:
    app_data = data_dir or default_data_dir()
    store = config_store or ConfigStore(app_data / "config.json")
    history = HistoryStore(app_data / "history.db")
    pairing = PairingStore(app_data / "network.db")
    household = HouseholdStore(app_data / "access.db")
    collector = Collector(store, history)
    weather = WeatherService(store, app_data / "weather-cache.json")
    credentials = WindowsCredentialStore()
    server_credentials = ServerCredentialStore()
    tailscale_credentials = TailscaleCredentialStore()
    tailscale_oauth_credentials = TailscaleOAuthCredentialStore()
    email_credentials = EmailCredentialStore()
    tailscale_oauth_clients: dict[
        str, tuple[str, str, TailscaleApiClient]
    ] = {}

    async def verify_owner_credential(credential: str) -> None:
        config = store.load()
        if not config.approved_fingerprint or not config.approved_certificate_pem:
            raise CertificateNotTrustedError("Trust the PVS certificate first")
        async with ReadOnlyPvsTransport(
            config.pvs_host,
            credential,
            config.approved_fingerprint,
            config.approved_certificate_pem,
        ) as transport:
            await transport.read(ReadQuery.names("/sys/info/sw_rev"))

    def tailscale_auth_method(server_id: str) -> str | None:
        if tailscale_oauth_credentials.get(server_id) is not None:
            return "oauth"
        if tailscale_credentials.get(server_id) is not None:
            return "api_token"
        return None

    def tailscale_invitation_ready(server_id: str) -> bool:
        # Tailscale's machine-share POST endpoint explicitly rejects tokens issued
        # by trust-credential OAuth clients, even with Device Invites -> Write.
        return tailscale_credentials.get(server_id) is not None

    def tailscale_client(server_id: str) -> TailscaleApiClient | None:
        oauth = tailscale_oauth_credentials.get(server_id)
        if oauth is not None:
            cached = tailscale_oauth_clients.get(server_id)
            if (
                cached is None
                or cached[0] != oauth.client_id
                or cached[1] != oauth.client_secret
            ):
                cached = (
                    oauth.client_id,
                    oauth.client_secret,
                    TailscaleApiClient.from_oauth(
                        oauth.client_id,
                        oauth.client_secret,
                    ),
                )
                tailscale_oauth_clients[server_id] = cached
            return cached[2]
        credential = tailscale_credentials.get(server_id)
        return TailscaleApiClient(credential) if credential else None

    # Reserve separate, small worker pools for the dashboard and large reports.
    # Duplicated web requests share a future across the PC and private servers.
    quick_reads = ThreadPoolExecutor(max_workers=2, thread_name_prefix="Dashboard")
    report_reads = ThreadPoolExecutor(max_workers=2, thread_name_prefix="History")

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        if run_collector and store.load().node_mode == "host":
            await collector.start()
        try:
            yield
        finally:
            await collector.stop()
            quick_reads.shutdown(wait=False, cancel_futures=True)
            report_reads.shutdown(wait=False, cancel_futures=True)

    app = FastAPI(
        title="HelioSlate",
        version=__version__,
        docs_url=None,
        redoc_url=None,
        lifespan=lifespan,
    )
    # Streaming events are excluded by Starlette. Compress the large JSON
    # histories on the way to household phones.
    app.add_middleware(GZipMiddleware, minimum_size=1500, compresslevel=2)
    app.state.config_store = store
    app.state.collector = collector
    app.state.history = history
    app.state.pairing = pairing
    app.state.household = household
    app.state.weather = weather

    read_guard = Lock()
    pending_reads: dict[str, Future[bytes]] = {}
    recent_results: dict[str, tuple[float, bytes]] = {}

    async def read_history(
        key: str,
        load: Callable[[], object],
        *,
        quick: bool = False,
        ttl: float = 15,
    ) -> Response:
        # Cache the serialized bytes only on the host, after the regular
        # authorization checks. Avoid encoding large responses on the event loop.
        def produce() -> bytes:
            try:
                data = JSONResponse(load()).body
                if ttl:
                    with read_guard:
                        recent_results[key] = time.monotonic() + ttl, data
                return data
            finally:
                with read_guard:
                    pending_reads.pop(key, None)

        with read_guard:
            cached = recent_results.get(key)
            if cached and time.monotonic() < cached[0]:
                return Response(cached[1], media_type="application/json")
            pending = pending_reads.get(key)
            if pending is None:
                workers = quick_reads if quick else report_reads
                pending = workers.submit(produce)
                pending_reads[key] = pending
        # Closing one tab must not cancel a query shared by other viewers.
        data = await asyncio.shield(asyncio.wrap_future(pending))
        return Response(data, media_type="application/json")

    remote_attempts: dict[str, deque[float]] = defaultdict(deque)
    remote_read_paths = {
        "/api/v1/health",
        "/api/v1/snapshot",
        "/api/v1/events",
        "/api/v1/history",
        "/api/v1/history/summary",
        "/api/v1/history/export.csv",
        "/api/v1/history/ledger",
        "/api/v1/history/series",
        "/api/v1/panels",
        "/api/v1/panels/series",
        "/api/v1/settings/tariff",
        "/api/v1/weather",
        "/api/v1/node/status",
        "/api/v1/remote/session",
    }

    def is_remote_portal(request: Request) -> bool:
        if force_remote_portal:
            return True
        server = request.scope.get("server")
        return (
            isinstance(server, tuple)
            and len(server) == 2
            and server[1] == store.load().remote_portal_port
        )

    def tailscale_identity(request: Request) -> tuple[str, str | None]:
        raw_login = request.headers.get("tailscale-user-login", "")
        raw_name = request.headers.get("tailscale-user-name")
        if not raw_login or len(raw_login) > 255:
            raise ValueError("Authenticated Tailscale identity required")
        login = normalize_login(raw_login)
        name = raw_name.strip()[:160] if raw_name and raw_name.strip() else None
        return login, name

    def remote_rate_limited(login: str) -> bool:
        now = time.monotonic()
        attempts = remote_attempts[login]
        while attempts and attempts[0] < now - 60:
            attempts.popleft()
        if len(attempts) >= 60:
            return True
        attempts.append(now)
        return False

    def remote_client() -> RemoteServerClient:
        config = store.load()
        if (
            config.node_mode != "client"
            or not config.remote_server_url
            or not config.remote_certificate_pem
        ):
            raise HTTPException(status_code=409, detail="No paired HelioSlate server")
        token = server_credentials.get(config.remote_server_url)
        if token is None:
            raise HTTPException(status_code=401, detail="Paired-server credential is missing")
        return RemoteServerClient(
            config.remote_server_url,
            config.remote_certificate_pem,
            token,
        )


    @app.middleware("http")
    async def paired_lan_access(request: Request, call_next: Any) -> Any:
        path = request.url.path
        if is_remote_portal(request):
            try:
                login, _ = tailscale_identity(request)
            except ValueError:
                if path == "/api/v1/health":
                    return await call_next(request)
                if path.startswith("/api/"):
                    return JSONResponse(
                        {"detail": "Authenticated Tailscale identity required"},
                        status_code=401,
                    )
                return await call_next(request)
            # Static files contain no telemetry. A fresh install requests
            # dozens of them and must not exhaust the private API budget.
            if not path.startswith("/api/"):
                return await call_next(request)
            if remote_rate_limited(login):
                return JSONResponse(
                    {"detail": "Too many remote requests; try again shortly"},
                    status_code=429,
                    headers={"Retry-After": "60"},
                )
            if path == "/api/v1/remote/session":
                return await call_next(request)
            identity = await asyncio.to_thread(household.identity, login)
            if path.startswith("/api/"):
                if not identity or identity.get("status") != "approved":
                    return JSONResponse(
                        {"detail": "Owner approval required"},
                        status_code=403,
                    )
                if request.method not in {"GET", "HEAD", "OPTIONS"}:
                    return JSONResponse(
                        {"detail": "Remote access is read-only"},
                        status_code=403,
                    )
                if path not in remote_read_paths:
                    return JSONResponse(
                        {"detail": "This resource is available only on the host"},
                        status_code=403,
                    )
            request.state.remote_identity = identity
            return await call_next(request)

        client_host = request.client.host if request.client else ""
        if client_host in {"127.0.0.1", "::1", "localhost", "testclient"}:
            return await call_next(request)
        try:
            client_address = ipaddress.ip_address(client_host)
        except ValueError:
            return JSONResponse({"detail": "Private network required"}, status_code=403)
        if not client_address.is_private:
            return JSONResponse({"detail": "Private network required"}, status_code=403)
        public_paths = {
            "/api/v1/health",
            "/api/v1/pairing/claim",
        }
        is_pairing_status = (
            path.startswith("/api/v1/pairing/requests/")
            and path.endswith("/status")
        )
        if path in public_paths or is_pairing_status:
            return await call_next(request)
        if path.startswith("/api/"):
            authorization = request.headers.get("authorization", "")
            token = authorization.removeprefix("Bearer ").strip()
            if not token or not await asyncio.to_thread(pairing.authorize, token):
                return JSONResponse({"detail": "Pair this device first"}, status_code=401)
            if request.method not in {"GET", "HEAD", "OPTIONS"}:
                return JSONResponse(
                    {"detail": "Paired dashboards have read-only access"},
                    status_code=403,
                )
            allowed_reads = {
                "/api/v1/health",
                "/api/v1/snapshot",
                "/api/v1/events",
                "/api/v1/history",
                "/api/v1/history/summary",
                "/api/v1/history/export.csv",
                "/api/v1/history/ledger",
                "/api/v1/history/series",
                "/api/v1/panels",
                "/api/v1/panels/series",
                "/api/v1/settings/tariff",
                "/api/v1/weather",
                "/api/v1/node/status",
            }
            if path not in allowed_reads:
                return JSONResponse(
                    {"detail": "This resource is available only on the host"},
                    status_code=403,
                )
        return await call_next(request)

    @app.middleware("http")
    async def local_security_headers(request: Request, call_next: Any) -> Any:
        if request.method not in {"GET", "HEAD", "OPTIONS"}:
            origin = request.headers.get("origin")
            if origin:
                parsed_origin = urlparse(origin)
                client_host = request.client.host if request.client else ""
                loopback_request = client_host in {
                    "127.0.0.1",
                    "::1",
                    "localhost",
                    "testclient",
                }
                loopback_origin = (
                    parsed_origin.scheme == "http"
                    and parsed_origin.hostname in {"127.0.0.1", "::1", "localhost"}
                )
                if not loopback_request or not loopback_origin:
                    return JSONResponse(
                        {"detail": "Cross-origin request rejected"},
                        status_code=403,
                    )
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Permissions-Policy"] = (
            "camera=(), microphone=(), geolocation=(self), payment=(), usb=()"
        )
        response.headers["Cross-Origin-Opener-Policy"] = "same-origin"
        response.headers["Cross-Origin-Resource-Policy"] = "same-origin"
        if request.url.scheme == "https":
            response.headers["Strict-Transport-Security"] = (
                "max-age=31536000; includeSubDomains"
            )
        if request.url.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
        elif request.url.path.startswith("/assets/") and response.status_code == 200:
            response.headers["Cache-Control"] = (
                "public, max-age=31536000, immutable"
                if "-" in Path(request.url.path).stem and not request.url.path.endswith(".png")
                else "no-cache"
            )
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; style-src 'self' 'unsafe-inline'; "
            "img-src 'self' data:; connect-src 'self'; script-src 'self'"
        )
        return response

    @app.get("/api/v1/health")
    async def health() -> dict[str, Any]:
        return {
            "status": "ok",
            "version": __version__,
            "binding": "remote-loopback" if force_remote_portal else "loopback",
        }

    @app.get("/api/v1/remote/session")
    async def remote_session(request: Request) -> dict[str, object]:
        if not is_remote_portal(request):
            owner = await asyncio.to_thread(household.owner)
            return {
                "remote": False,
                "app_version": __version__,
                "status": "approved",
                "role": "owner",
                "login": owner.get("login") if owner else None,
                "display_name": owner.get("display_name") if owner else "Local owner",
            }
        try:
            login, display_name = tailscale_identity(request)
        except ValueError as exc:
            raise HTTPException(status_code=401, detail=str(exc)) from exc
        identity = await asyncio.to_thread(
            household.observe_identity,
            login,
            display_name,
        )
        dashboard_session = None
        dashboard_id = request.headers.get("x-helioslate-device-id", "")
        if identity.get("status") == "approved" and dashboard_id:
            try:
                dashboard_session = await asyncio.to_thread(
                    household.observe_dashboard,
                    login,
                    dashboard_id,
                    request.headers.get("x-helioslate-device-label"),
                )
            except ValueError:
                logger.warning("Ignored an invalid remote dashboard identifier")
        return {
            "remote": True,
            **identity,
            "app_version": __version__,
            "dashboard_session": dashboard_session,
        }

    @app.get("/api/v1/remote/status")
    async def remote_access_status() -> dict[str, object]:
        config = store.load()
        owner = await asyncio.to_thread(household.owner)
        return {
            **status_payload(
                owner=owner,
                remote_url=config.tailscale_remote_url,
                enabled=config.remote_access_enabled,
                onboarding_url=config.onboarding_funnel_url,
                funnel_enabled=config.onboarding_funnel_enabled,
            ),
            "portal_port": config.remote_portal_port,
            "owner": owner,
        }

    @app.get("/api/v1/remote/qr")
    async def remote_access_qr() -> Response:
        config = store.load()
        if not config.remote_access_enabled or not config.tailscale_remote_url:
            raise HTTPException(status_code=409, detail="Private remote access is not active")
        code = qrcode.QRCode(
            version=None,
            error_correction=qrcode.constants.ERROR_CORRECT_M,
            box_size=8,
            border=3,
        )
        code.add_data(config.tailscale_remote_url)
        code.make(fit=True)
        image = code.make_image(fill_color="#11171d", back_color="#f4c95d")
        output = BytesIO()
        image.save(output)
        return Response(
            output.getvalue(),
            media_type="image/png",
            headers={"Cache-Control": "no-store"},
        )

    @app.post("/api/v1/remote/enable")
    async def enable_remote_access(
        body: RemoteAccessEnableRequest | None = None,
    ) -> dict[str, object]:
        owner = await asyncio.to_thread(household.owner)
        try:
            if owner is None:
                if body is None or not body.owner_email:
                    raise ValueError("Enter the owner Google email first")
                owner = await asyncio.to_thread(
                    household.bind_owner,
                    body.owner_email,
                    body.owner_name,
                )
            config = store.load()
            candidate_url = (
                body.remote_url if body and body.remote_url else config.tailscale_remote_url
            )
            if not candidate_url:
                raise ValueError("Enter this host's private .ts.net HTTPS address")
            config.tailscale_remote_url = normalize_remote_url(candidate_url)
        except (PermissionError, ValueError) as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        config.remote_access_enabled = True
        store.save(config)
        return {
            **status_payload(
                owner=owner,
                remote_url=config.tailscale_remote_url,
                enabled=True,
                onboarding_url=config.onboarding_funnel_url,
                funnel_enabled=config.onboarding_funnel_enabled,
            ),
            "owner": owner,
            "restart_required": False,
        }

    @app.post("/api/v1/remote/disable")
    async def disable_remote_access() -> dict[str, object]:
        config = store.load()
        config.remote_access_enabled = False
        store.save(config)
        return {"enabled": False, "restart_required": False}

    @app.get("/api/v1/remote/funnel")
    async def public_onboarding_status() -> dict[str, object]:
        config = store.load()
        try:
            status = await asyncio.to_thread(onboarding_funnel_status)
        except TailscaleFunnelError as exc:
            return {
                "supported": False,
                "enabled": False,
                "url": config.onboarding_funnel_url,
                "detail": str(exc),
            }
        if status["enabled"]:
            public_url = str(status["url"])
            if (
                not config.onboarding_funnel_enabled
                or config.onboarding_funnel_url != public_url
                or config.onboarding_base_url != public_url
            ):
                config.onboarding_funnel_enabled = True
                config.onboarding_funnel_url = public_url
                config.onboarding_base_url = public_url
                store.save(config)
        return {**status, "detail": None}

    @app.post("/api/v1/remote/funnel")
    async def enable_public_onboarding() -> dict[str, object]:
        config = store.load()
        if config.node_mode != "host" or not config.remote_access_enabled:
            raise HTTPException(
                status_code=409,
                detail="Enable the private Tailscale dashboard first.",
            )
        try:
            status = await asyncio.to_thread(enable_onboarding_funnel)
        except TailscaleFunnelError as exc:
            return {
                "supported": True,
                "enabled": False,
                "action_required": bool(exc.approval_url),
                "approval_url": exc.approval_url,
                "detail": str(exc),
            }
        public_url = str(status["url"])
        config.onboarding_funnel_enabled = True
        config.onboarding_funnel_url = public_url
        config.onboarding_base_url = public_url
        store.save(config)
        return {
            **status,
            "action_required": False,
            "approval_url": None,
            "detail": None,
        }

    @app.delete("/api/v1/remote/funnel")
    async def disable_public_onboarding() -> dict[str, object]:
        config = store.load()
        try:
            await asyncio.to_thread(disable_onboarding_funnel)
        except TailscaleFunnelError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        config.onboarding_funnel_enabled = False
        config.onboarding_funnel_url = None
        config.onboarding_base_url = None
        store.save(config)
        return {"enabled": False}

    @app.get("/api/v1/snapshot")
    async def snapshot() -> Any:
        if store.load().node_mode == "client":
            return await remote_client().request_json("/api/v1/snapshot")
        if collector.latest is None:
            try:
                return await collector.refresh()
            except Exception as exc:
                raise HTTPException(status_code=503, detail=str(exc)) from exc
        return collector.latest

    @app.post("/api/v1/refresh")
    async def refresh() -> Any:
        if store.load().node_mode == "client":
            return await remote_client().request_json("/api/v1/snapshot")
        try:
            return await collector.refresh()
        except Exception as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc

    @app.get("/api/v1/events")
    async def events(request: Request) -> StreamingResponse:
        if store.load().node_mode == "client":
            async def remote_stream() -> AsyncIterator[str]:
                while not await request.is_disconnected():
                    try:
                        payload = await remote_client().request_json("/api/v1/snapshot")
                        yield f"data: {json.dumps(payload)}\n\n"
                    except Exception:
                        yield ": remote unavailable\n\n"
                    await asyncio.sleep(10)

            return StreamingResponse(remote_stream(), media_type="text/event-stream")
        queue = collector.subscribe()

        async def stream() -> AsyncIterator[str]:
            try:
                if collector.latest:
                    yield f"data: {collector.latest.model_dump_json()}\n\n"
                while not await request.is_disconnected():
                    try:
                        update = await asyncio.wait_for(queue.get(), timeout=20)
                        yield f"data: {update.model_dump_json()}\n\n"
                    except TimeoutError:
                        yield ": keepalive\n\n"
            finally:
                collector.unsubscribe(queue)

        return StreamingResponse(stream(), media_type="text/event-stream")

    @app.get("/api/v1/history")
    async def recent_history(hours: int = 24) -> Any:
        if hours < 1 or hours > 24 * 366:
            raise HTTPException(status_code=422, detail="hours must be between 1 and 8784")
        if store.load().node_mode == "client":
            return await remote_client().request_json(f"/api/v1/history?hours={hours}")
        return await read_history(
            f"recent:{hours}", lambda: history.recent(hours),
            quick=hours <= 24, ttl=15 if hours == 24 else 0,
        )

    @app.get("/api/v1/history/summary")
    async def history_summary() -> Any:
        if store.load().node_mode == "client":
            return await remote_client().request_json("/api/v1/history/summary")
        return await read_history("summary", history.collection_summary, quick=True)

    @app.get("/api/v1/history/ledger")
    async def history_ledger(period: str | None = None) -> Any:
        if period is not None and period not in {"day", "week", "month", "year"}:
            raise HTTPException(status_code=422, detail="Unknown history period")
        query = f"?period={period}" if period else ""
        if store.load().node_mode == "client":
            return await remote_client().request_json("/api/v1/history/ledger" + query)
        return await read_history(
            f"ledger:{period}", lambda: history.ledger(period), quick=period == "day"
        )

    @app.get("/api/v1/history/series")
    async def history_series(period: str = "day") -> Any:
        if period not in {"day", "week", "month", "year"}:
            raise HTTPException(
                status_code=422,
                detail="period must be day, week, month, or year",
            )
        if store.load().node_mode == "client":
            return await remote_client().request_json(
                f"/api/v1/history/series?period={period}"
            )
        return await read_history(
            "series:" + period, lambda: history.series(period), quick=period == "day"
        )

    @app.get("/api/v1/history/export.csv")
    async def history_export(period: str = "day") -> Response:
        if period not in {"day", "week", "month", "year"}:
            raise HTTPException(
                status_code=422,
                detail="period must be day, week, month, or year",
            )
        filename = f"HelioSlate-History-{period}-{datetime.now():%Y-%m-%d}.csv"
        if store.load().node_mode == "client":
            content, media_type, disposition = await remote_client().request_bytes(
                f"/api/v1/history/export.csv?period={period}"
            )
            return Response(
                content=content,
                media_type=media_type,
                headers={
                    "Content-Disposition": disposition
                    or f'attachment; filename="{filename}"'
                },
            )
        csv_content = await asyncio.get_running_loop().run_in_executor(
            report_reads, history.export_csv, period
        )
        return Response(
            content=csv_content,
            media_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )

    @app.get("/api/v1/panels")
    async def panel_history(hours: int = 24) -> Any:
        if hours < 1 or hours > 24 * 31:
            raise HTTPException(status_code=422, detail="hours must be between 1 and 744")
        if store.load().node_mode == "client":
            return await remote_client().request_json(f"/api/v1/panels?hours={hours}")
        return await read_history(
            f"panels:{hours}", lambda: history.panel_series(hours), ttl=15 if hours == 24 else 0
        )

    @app.get("/api/v1/panels/series")
    async def panel_performance_series(period: str = "day") -> Any:
        if period not in {"day", "week", "month", "year"}:
            raise HTTPException(
                status_code=422,
                detail="period must be day, week, month, or year",
            )
        if store.load().node_mode == "client":
            return await remote_client().request_json(
                f"/api/v1/panels/series?period={period}"
            )
        return await read_history(
            "performance:" + period, lambda: history.panel_performance(period), ttl=45
        )

    @app.get("/api/v1/settings/tariff")
    async def tariff_settings() -> dict[str, float | None]:
        if store.load().node_mode == "client":
            payload = await remote_client().request_json("/api/v1/settings/tariff")
            if not isinstance(payload, dict):
                raise HTTPException(status_code=502, detail="Invalid server response")
            values: dict[str, float | None] = {}
            for key in ("export_credit_per_kwh", "import_cost_per_kwh"):
                value = payload.get(key)
                if value is not None and not isinstance(value, int | float):
                    raise HTTPException(status_code=502, detail="Invalid server response")
                values[key] = float(value) if value is not None else None
            return values
        config = store.load()
        return {
            "export_credit_per_kwh": config.export_credit_per_kwh,
            "import_cost_per_kwh": config.import_cost_per_kwh,
        }

    @app.post("/api/v1/settings/tariff")
    async def save_tariff(body: TariffRequest) -> dict[str, float | None]:
        if store.load().node_mode == "client":
            raise HTTPException(
                status_code=403,
                detail="Change utility settings on the HelioSlate host",
            )
        config = store.load()
        config.export_credit_per_kwh = body.export_credit_per_kwh
        config.import_cost_per_kwh = body.import_cost_per_kwh
        store.save(config)
        return {
            "export_credit_per_kwh": config.export_credit_per_kwh,
            "import_cost_per_kwh": config.import_cost_per_kwh,
        }

    @app.get("/api/v1/weather")
    async def current_weather() -> dict[str, Any]:
        if store.load().node_mode == "client":
            payload = await remote_client().request_json("/api/v1/weather")
            if not isinstance(payload, dict):
                raise HTTPException(status_code=502, detail="Invalid server response")
            return payload
        try:
            return await weather.get()
        except WeatherUnavailable as error:
            raise HTTPException(status_code=502, detail=str(error)) from error

    @app.get("/api/v1/weather/search")
    async def search_weather_locations(
        q: str = Query(min_length=2, max_length=100),
    ) -> list[dict[str, Any]]:
        if store.load().node_mode == "client":
            raise HTTPException(
                status_code=403,
                detail="Choose the home weather location on the HelioSlate host",
            )
        try:
            return await weather.search(q.strip())
        except httpx.HTTPError as error:
            raise HTTPException(
                status_code=502,
                detail="Location search is temporarily unavailable",
            ) from error

    @app.post("/api/v1/settings/weather")
    async def save_weather_location(body: WeatherLocationRequest) -> dict[str, Any]:
        if store.load().node_mode == "client":
            raise HTTPException(
                status_code=403,
                detail="Choose the home weather location on the HelioSlate host",
            )
        config = store.load()
        # Roughly 100-metre precision is sufficient for weather while avoiding
        # storage of an unnecessarily exact home coordinate.
        config.weather_latitude = round(body.latitude, 3)
        config.weather_longitude = round(body.longitude, 3)
        config.weather_location_label = body.label.strip()
        store.save(config)
        weather.invalidate()
        try:
            return await weather.get()
        except WeatherUnavailable as error:
            raise HTTPException(status_code=502, detail=str(error)) from error

    @app.get("/api/v1/node/status")
    async def node_status(request: Request) -> dict[str, object]:
        config = store.load()
        remote_request = is_remote_portal(request)
        client_host = request.client.host if request.client else ""
        is_local = client_host in {"127.0.0.1", "::1", "localhost", "testclient"}
        certificate_fingerprint: str | None = None
        certificate_path = app_data / "network" / "server-certificate.pem"
        if certificate_path.exists():
            from cryptography import x509
            from cryptography.hazmat.primitives import hashes

            certificate = x509.load_pem_x509_certificate(certificate_path.read_bytes())
            certificate_fingerprint = certificate.fingerprint(hashes.SHA256()).hex()
        addresses = [] if remote_request else await asyncio.to_thread(local_addresses)
        return {
            "mode": config.node_mode,
            "access_context": "remote" if remote_request else "local",
            "server_id": config.server_id,
            "server_name": config.server_name,
            "lan_port": config.lan_port,
            "lan_urls": [
                f"https://{address}:{config.lan_port}"
                for address in sorted(addresses)
                if not address.is_loopback
            ],
            "remote_server_url": config.remote_server_url,
            "certificate_fingerprint": certificate_fingerprint,
            "paired_clients": (
                await asyncio.to_thread(pairing.clients)
                if config.node_mode == "host" and is_local and not remote_request
                else []
            ),
        }

    @app.post("/api/v1/node/host")
    async def configure_host(body: NodeHostRequest) -> dict[str, object]:
        config = store.load()
        if config.remote_server_url:
            server_credentials.delete(config.remote_server_url)
        config.node_mode = "host"
        config.server_name = body.server_name
        config.remote_server_url = None
        config.remote_certificate_pem = None
        store.save(config)
        return {"mode": "host", "restart_required": True}

    @app.post("/api/v1/node/connect")
    async def connect_to_server(body: NodeConnectRequest) -> dict[str, object]:
        candidate = store.load().model_copy(deep=True)
        candidate.remote_server_url = body.server_url
        server_url = candidate.remote_server_url
        if server_url is None:
            raise HTTPException(status_code=422, detail="A server URL is required")
        try:
            certificate_pem, fingerprint = await asyncio.to_thread(
                certificate_identity,
                server_url,
            )
            if fingerprint != body.expected_certificate_fingerprint.casefold():
                raise ValueError(
                    "The host certificate does not match the fingerprint you approved"
                )
            claim = await claim_remote_server(
                server_url,
                certificate_pem,
                body.pairing_code,
                body.client_name,
                body.expected_certificate_fingerprint,
            )
            token = claim.get("access_token")
            if not isinstance(token, str):
                raise ValueError("The server did not return a client credential")
        except Exception as exc:
            raise HTTPException(status_code=502, detail=f"Pairing failed: {exc}") from exc
        config = store.load()
        if config.remote_server_url:
            server_credentials.delete(config.remote_server_url)
        server_credentials.set(server_url, token)
        config.node_mode = "client"
        config.remote_server_url = server_url
        config.remote_certificate_pem = certificate_pem
        store.save(config)
        collector.pause()
        return {
            "mode": "client",
            "server_id": claim.get("server_id"),
            "server_name": claim.get("server_name"),
            "certificate_fingerprint": fingerprint,
            "restart_required": True,
        }

    @app.post("/api/v1/node/inspect-remote")
    async def inspect_remote_server(body: RemoteServerRequest) -> dict[str, str]:
        try:
            _, fingerprint = await asyncio.to_thread(
                certificate_identity,
                body.server_url,
            )
        except Exception as exc:
            raise HTTPException(
                status_code=502,
                detail=f"Could not inspect the host certificate: {exc}",
            ) from exc
        return {"fingerprint": fingerprint}

    @app.post("/api/v1/pairing/code")
    async def create_pairing_code() -> dict[str, str]:
        config = store.load()
        if config.node_mode != "host":
            raise HTTPException(status_code=409, detail="This device is not a host")
        code, expires = await asyncio.to_thread(pairing.create_code)
        return {"pairing_code": code, "expires_at": expires.isoformat()}

    @app.post("/api/v1/pairing/claim")
    async def claim_pairing(body: PairingClaimRequest) -> JSONResponse:
        config = store.load()
        if config.node_mode != "host":
            raise HTTPException(status_code=409, detail="This device is not a host")
        access_request = await asyncio.to_thread(
            pairing.request_access,
            body.pairing_code,
            body.client_name,
        )
        if access_request is None:
            raise HTTPException(status_code=401, detail="Pairing code is invalid or expired")
        request_id, request_secret, expires_at = access_request
        return JSONResponse(
            {
                "request_id": request_id,
                "request_secret": request_secret,
                "status": "pending",
                "expires_at": expires_at.isoformat(),
                "server_id": config.server_id,
                "server_name": config.server_name,
            },
            status_code=202,
        )

    @app.get("/api/v1/pairing/requests/{request_id}/status")
    async def pairing_request_status(
        request_id: str,
        request: Request,
    ) -> dict[str, str]:
        request_secret = request.headers.get("x-helioslate-claim", "")
        status = await asyncio.to_thread(
            pairing.request_status,
            request_id,
            request_secret,
        )
        if status is None:
            raise HTTPException(status_code=404, detail="Pairing request not found")
        return status

    @app.get("/api/v1/household/access")
    async def household_access() -> dict[str, object]:
        config = store.load()
        if config.node_mode != "host":
            return {
                "mode": "client",
                "household_name": config.server_name,
                "account_state": "not_connected",
                "requests": [],
                "members": [],
                "dashboard_sessions": [],
                "invitations": [],
                "remote": {},
                "audit": [],
            }
        owner = await asyncio.to_thread(household.owner)
        remote_requests = await asyncio.to_thread(household.pending)
        remote_members = await asyncio.to_thread(household.members)
        dashboard_sessions = await asyncio.to_thread(household.dashboard_sessions)
        lan_requests = await asyncio.to_thread(pairing.requests)
        lan_members = await asyncio.to_thread(pairing.clients)
        remote_status = status_payload(
            owner=owner,
            remote_url=config.tailscale_remote_url,
            enabled=config.remote_access_enabled,
            onboarding_url=config.onboarding_funnel_url,
            funnel_enabled=config.onboarding_funnel_enabled,
        )
        return {
            "mode": "host",
            "household_name": config.server_name,
            "account_state": "connected" if owner else "not_connected",
            "owner": owner,
            "requests": [
                {**request, "source": "remote"}
                for request in remote_requests
            ]
            + [
                {**request, "source": "lan"}
                for request in lan_requests
            ],
            "members": [
                {**member, "source": "remote"}
                for member in remote_members
            ]
            + [
                {**member, "source": "lan"}
                for member in lan_members
            ],
            "dashboard_sessions": dashboard_sessions,
            "invitations": await asyncio.to_thread(household.invitations),
            "remote": {
                **remote_status,
            },
            "integrations": await asyncio.to_thread(integration_settings, config),
            "audit": await asyncio.to_thread(household.audit, 30),
        }

    @app.get("/api/v1/integrations")
    async def integration_status() -> dict[str, object]:
        return await asyncio.to_thread(integration_settings, store.load())

    def integration_settings(config: AppConfig) -> dict[str, object]:
        method = tailscale_auth_method(config.server_id)
        return {
            "tailscale_api_configured": method is not None,
            "tailscale_auth_method": method,
            "tailscale_invitation_configured": tailscale_invitation_ready(
                config.server_id
            ),
            "tailscale_device_configured": bool(config.tailscale_device_id),
            "onboarding_configured": bool(config.onboarding_base_url),
            "email_configured": bool(
                config.smtp_host
                and config.smtp_sender
                and email_credentials.get(config.server_id)
            ),
            "smtp_sender": config.smtp_sender,
        }

    @app.post("/api/v1/integrations/tailscale")
    async def configure_tailscale_integration(
        body: TailscaleIntegrationRequest,
    ) -> dict[str, object]:
        config = store.load()
        if not config.tailscale_remote_url:
            raise HTTPException(
                status_code=409,
                detail="Enable the private Tailscale portal first",
            )
        hostname = urlparse(config.tailscale_remote_url).hostname or ""
        try:
            device = await asyncio.to_thread(
                TailscaleApiClient(body.credential).find_device,
                hostname,
            )
            device_id = str(device.get("id") or device.get("nodeId") or "").strip()
            if not device_id:
                raise TailscaleApiError("Tailscale did not return a device identifier.")
            tailscale_credentials.set(config.server_id, body.credential)
            tailscale_oauth_credentials.delete(config.server_id)
            tailscale_oauth_clients.pop(config.server_id, None)
        except (TailscaleApiError, ValueError) as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        config.tailscale_device_id = device_id
        store.save(config)
        return {"configured": True, "device_name": hostname}

    @app.post("/api/v1/integrations/tailscale/oauth")
    async def configure_tailscale_oauth_integration(
        body: TailscaleOAuthIntegrationRequest,
    ) -> dict[str, object]:
        config = store.load()
        if not config.tailscale_remote_url:
            raise HTTPException(
                status_code=409,
                detail="Enable the private Tailscale portal first",
            )
        hostname = urlparse(config.tailscale_remote_url).hostname or ""
        try:
            client = TailscaleApiClient.from_oauth(
                body.client_id.strip(),
                body.client_secret.strip(),
            )
            device = await asyncio.to_thread(client.find_device, hostname)
            device_id = str(device.get("id") or device.get("nodeId") or "").strip()
            if not device_id:
                raise TailscaleApiError("Tailscale did not return a device identifier.")
            tailscale_oauth_credentials.set(
                config.server_id,
                body.client_id,
                body.client_secret,
            )
            tailscale_credentials.delete(config.server_id)
            tailscale_oauth_clients[config.server_id] = (
                body.client_id.strip(),
                body.client_secret.strip(),
                client,
            )
        except (TailscaleApiError, ValueError) as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        config.tailscale_device_id = device_id
        store.save(config)
        return {
            "configured": True,
            "device_name": hostname,
            "auth_method": "oauth",
        }

    @app.delete("/api/v1/integrations/tailscale")
    async def remove_tailscale_integration() -> dict[str, bool]:
        config = store.load()
        tailscale_credentials.delete(config.server_id)
        tailscale_oauth_credentials.delete(config.server_id)
        tailscale_oauth_clients.pop(config.server_id, None)
        config.tailscale_device_id = None
        store.save(config)
        return {"configured": False}

    @app.post("/api/v1/integrations/email")
    async def configure_email_integration(
        body: EmailIntegrationRequest,
    ) -> dict[str, object]:
        try:
            normalize_login(body.sender)
            email_credentials.set(store.load().server_id, body.app_password)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        config = store.load()
        config.smtp_host = body.smtp_host.strip()
        config.smtp_port = body.smtp_port
        config.smtp_sender = body.sender.strip().casefold()
        config.smtp_use_tls = body.use_tls
        store.save(config)
        return {"configured": True, "sender": config.smtp_sender}

    @app.delete("/api/v1/integrations/email")
    async def remove_email_integration() -> dict[str, bool]:
        config = store.load()
        email_credentials.delete(config.server_id)
        config.smtp_host = None
        config.smtp_sender = None
        store.save(config)
        return {"configured": False}

    @app.patch("/api/v1/household/name")
    async def rename_household(body: HouseholdNameRequest) -> dict[str, str]:
        config = store.load()
        if config.node_mode != "host":
            raise HTTPException(status_code=409, detail="This device is not a host")
        household_name = body.household_name.strip()
        if not household_name:
            raise HTTPException(status_code=422, detail="Household name is required")
        config.server_name = household_name
        store.save(config)
        return {"household_name": config.server_name}

    @app.post("/api/v1/household/invitations")
    async def create_household_invitation(
        body: HouseholdInvitationRequest,
    ) -> dict[str, object]:
        config = store.load()
        owner = await asyncio.to_thread(household.owner)
        if owner is None:
            raise HTTPException(
                status_code=409,
                detail="Enable private remote access and bind the owner first",
            )
        manual_share_url = (body.tailscale_share_url or "").strip()
        if manual_share_url:
            parsed_share = urlparse(manual_share_url)
            if (
                parsed_share.scheme != "https"
                or parsed_share.hostname not in {"login.tailscale.com", "tailscale.com"}
                or "/invite/" not in parsed_share.path
            ):
                raise HTTPException(
                    status_code=422,
                    detail="Paste the HTTPS share link copied from Tailscale's Share dialog",
                )
        network_client = tailscale_client(config.server_id)
        automatic_invites = tailscale_invitation_ready(config.server_id)
        if (
            not manual_share_url
            and (
                network_client is None
                or not automatic_invites
                or not config.tailscale_device_id
            )
        ):
            raise HTTPException(
                status_code=409,
                detail=(
                    "Paste a Tailscale machine share link, or connect a user-owned "
                    "Tailscale API access token for automatic invitations."
                ),
            )
        if not config.onboarding_base_url or not config.tailscale_remote_url:
            raise HTTPException(
                status_code=409,
                detail="The public onboarding page is not configured",
            )
        try:
            invitation = await asyncio.to_thread(
                household.invite,
                body.email,
                body.display_name,
                actor=str(owner["login"]),
                lifetime_days=body.lifetime_days,
            )
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        try:
            if manual_share_url:
                invite_id = f"manual-{secrets.token_hex(12)}"
                invite_url = manual_share_url
            else:
                assert network_client is not None
                assert config.tailscale_device_id is not None
                network_invite = await asyncio.to_thread(
                    network_client.create_device_invite,
                    config.tailscale_device_id,
                )
                invite_id = str(network_invite.get("id") or "")
                invite_url = str(network_invite.get("inviteUrl") or "")
            if not invite_id or not invite_url.startswith("https://"):
                raise TailscaleApiError("Tailscale returned an incomplete invitation.")
            join_url = onboarding_url(
                config.onboarding_base_url,
                household=config.server_name,
                invite_url=invite_url,
                dashboard_url=config.tailscale_remote_url,
                email=str(invitation["email"]),
                expires_at=str(invitation["expires_at"]),
            )
            invitation = await asyncio.to_thread(
                household.attach_network_invite,
                str(invitation["id"]),
                tailscale_invite_id=invite_id,
                tailscale_invite_url=invite_url,
                onboarding_url=join_url,
                actor=str(owner["login"]),
            )
        except (TailscaleApiError, ValueError) as exc:
            await asyncio.to_thread(
                household.cancel_invitation,
                str(invitation["id"]),
                actor=str(owner["login"]),
            )
            raise HTTPException(status_code=502, detail=str(exc)) from exc
        sent = False
        password = email_credentials.get(config.server_id)
        if (
            body.send_email
            and password
            and config.smtp_host
            and config.smtp_sender
        ):
            try:
                await asyncio.to_thread(
                    send_invitation_email,
                    smtp_host=config.smtp_host,
                    smtp_port=config.smtp_port,
                    sender=config.smtp_sender,
                    password=password,
                    use_tls=config.smtp_use_tls,
                    recipient=str(invitation["email"]),
                    display_name=(
                        str(invitation["display_name"])
                        if invitation.get("display_name")
                        else None
                    ),
                    household=config.server_name,
                    join_url=join_url,
                )
                sent = True
            except Exception as exc:
                logger.warning("Invitation email delivery failed: %s", type(exc).__name__)
        await asyncio.to_thread(
            household.mark_email,
            str(invitation["id"]),
            sent=sent,
            actor=str(owner["login"]),
        )
        updated = await asyncio.to_thread(
            household.invitation,
            str(invitation["id"]),
        )
        return {
            "invitation": updated,
            "email_sent": sent,
            "email_draft": invitation_email_draft(
                str(invitation["email"]),
                config.server_name,
                join_url,
            ),
            "mailto_url": (
                None
                if sent
                else mailto_url(
                    str(invitation["email"]),
                    config.server_name,
                    join_url,
                )
            ),
        }

    @app.get("/api/v1/household/invitations/{invitation_id}/qr")
    async def household_invitation_qr(invitation_id: str) -> Response:
        invitation = await asyncio.to_thread(household.invitation, invitation_id)
        if not invitation or not invitation.get("onboarding_url"):
            raise HTTPException(status_code=404, detail="Invitation not found")
        code = qrcode.QRCode(
            version=None,
            error_correction=qrcode.constants.ERROR_CORRECT_M,
            box_size=8,
            border=3,
        )
        code.add_data(str(invitation["onboarding_url"]))
        code.make(fit=True)
        image = code.make_image(fill_color="#11171d", back_color="#f4c95d")
        output = BytesIO()
        image.save(output)
        return Response(
            output.getvalue(),
            media_type="image/png",
            headers={"Cache-Control": "no-store"},
        )

    @app.delete("/api/v1/household/invitations/{invitation_id}")
    async def cancel_household_invitation(invitation_id: str) -> dict[str, object]:
        config = store.load()
        owner = await asyncio.to_thread(household.owner)
        if owner is None:
            raise HTTPException(status_code=409, detail="No household owner is configured")
        invitation = await asyncio.to_thread(
            household.cancel_invitation,
            invitation_id,
            actor=str(owner["login"]),
        )
        if invitation is None:
            raise HTTPException(status_code=404, detail="Pending invitation not found")
        network_client = tailscale_client(config.server_id)
        network_revoked = False
        network_invite_id = str(invitation.get("tailscale_invite_id") or "")
        if (
            network_client is not None
            and network_invite_id
            and not network_invite_id.startswith("manual-")
        ):
            try:
                await asyncio.to_thread(
                    network_client.delete_device_invite,
                    network_invite_id,
                )
                network_revoked = True
            except TailscaleApiError:
                logger.warning("Could not revoke the corresponding Tailscale invitation")
        return {"cancelled": True, "network_revoked": network_revoked}

    @app.post("/api/v1/household/requests/{request_id}/approve")
    async def approve_household_request(request_id: str) -> dict[str, str]:
        if store.load().node_mode != "host":
            raise HTTPException(status_code=409, detail="This device is not a host")
        owner = await asyncio.to_thread(household.owner)
        remote_approved = False
        if owner:
            remote_approved = await asyncio.to_thread(
                household.decide,
                request_id,
                approve=True,
                actor=str(owner["login"]),
            )
        if remote_approved:
            return {"status": "approved"}
        approved = await asyncio.to_thread(
            pairing.decide,
            request_id,
            approve=True,
        )
        if not approved:
            raise HTTPException(
                status_code=409,
                detail="This request is no longer pending",
            )
        return {"status": "approved"}

    @app.post("/api/v1/household/requests/{request_id}/deny")
    async def deny_household_request(request_id: str) -> dict[str, str]:
        if store.load().node_mode != "host":
            raise HTTPException(status_code=409, detail="This device is not a host")
        owner = await asyncio.to_thread(household.owner)
        remote_denied = False
        if owner:
            remote_denied = await asyncio.to_thread(
                household.decide,
                request_id,
                approve=False,
                actor=str(owner["login"]),
            )
        if remote_denied:
            return {"status": "denied"}
        denied = await asyncio.to_thread(
            pairing.decide,
            request_id,
            approve=False,
        )
        if not denied:
            raise HTTPException(
                status_code=409,
                detail="This request is no longer pending",
            )
        return {"status": "denied"}

    @app.post("/api/v1/household/members/{member_id}/update")
    async def update_household_viewer(
        member_id: str, body: ViewerUpdateRequest
    ) -> dict[str, object]:
        config = store.load()
        owner = await asyncio.to_thread(household.owner)
        if config.node_mode != "host" or not owner:
            raise HTTPException(status_code=403, detail="Household owner required")
        if not config.remote_access_enabled or not config.tailscale_remote_url:
            raise HTTPException(status_code=409, detail="Enable private remote access first")
        try:
            base = normalize_remote_url(config.tailscale_remote_url)
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc

        login = await asyncio.to_thread(
            household.approved_viewer,
            member_id,
            actor=str(owner["login"]),
            refresh=body.action == "refresh",
        )
        if not login:
            raise HTTPException(status_code=404, detail="Approved viewer not found")
        if body.action == "refresh":
            return {"requested": True}

        # A unique navigation path bypasses cached Home Screen pages. It conveys
        # no authority. The portal checks the viewer's identity on every request.
        link_id = body.link_id if body.action == "email" and body.link_id else secrets.token_hex(8)
        url = f"{base}/refresh/{__version__}/{link_id}"
        try:
            address = Address(addr_spec=normalize_login(login))
            if address.addr_spec != login or not address.domain:
                raise ValueError
        except (HeaderParseError, ValueError, IndexError) as exc:
            if body.action == "link":
                return {"url": url, "link_id": link_id, "draft": None}
            raise HTTPException(status_code=422, detail="Use Copy link for this viewer") from exc
        draft = dashboard_update_draft(login, url)
        if body.action == "link":
            return {"url": url, "link_id": link_id, "draft": draft}

        password = await asyncio.to_thread(email_credentials.get, config.server_id)
        if not password or not config.smtp_host or not config.smtp_sender:
            raise HTTPException(status_code=409, detail="Set up direct email first")
        try:
            await asyncio.to_thread(
                send_dashboard_update,
                smtp_host=config.smtp_host,
                smtp_port=config.smtp_port,
                sender=config.smtp_sender,
                password=password,
                draft=draft,
            )
        except Exception as exc:
            logger.warning("Dashboard email delivery failed: %s", type(exc).__name__)
            raise HTTPException(
                status_code=502,
                detail="Could not confirm delivery. Check your sender or copy the link.",
            ) from exc
        return {"sent": True}

    @app.delete("/api/v1/household/members/{client_id}")
    async def revoke_household_member(client_id: str) -> dict[str, bool]:
        if store.load().node_mode != "host":
            raise HTTPException(status_code=409, detail="This device is not a host")
        owner = await asyncio.to_thread(household.owner)
        remote_revoked = False
        network_invite_id = await asyncio.to_thread(
            household.network_invite_for_member,
            client_id,
        )
        if owner:
            remote_revoked = await asyncio.to_thread(
                household.revoke,
                client_id,
                actor=str(owner["login"]),
            )
        if remote_revoked:
            config = store.load()
            network_client = tailscale_client(config.server_id)
            network_revoked = False
            if (
                network_client is not None
                and network_invite_id
                and not network_invite_id.startswith("manual-")
            ):
                try:
                    await asyncio.to_thread(
                        network_client.delete_device_invite,
                        network_invite_id,
                    )
                    network_revoked = True
                except TailscaleApiError:
                    logger.warning(
                        "HelioSlate access was revoked, but the accepted Tailscale "
                        "share requires review"
                    )
            return {
                "revoked": True,
                "network_revoked": network_revoked,
                "network_review_required": bool(
                    network_invite_id and not network_revoked
                ),
            }
        revoked = await asyncio.to_thread(pairing.revoke, client_id)
        if not revoked:
            raise HTTPException(status_code=404, detail="Dashboard not found")
        return {"revoked": True}

    @app.get("/api/v1/collection")
    async def collection_state() -> dict[str, bool]:
        return {"paused": collector.paused}

    @app.post("/api/v1/collection/pause")
    async def pause_collection() -> dict[str, bool]:
        collector.pause()
        return {"paused": True}

    @app.post("/api/v1/collection/resume")
    async def resume_collection() -> dict[str, bool]:
        collector.resume()
        return {"paused": False}

    @app.get("/api/v1/setup/status")
    async def setup_status() -> dict[str, Any]:
        config = store.load()
        return {
            "node_mode": config.node_mode,
            "server_name": config.server_name,
            "remote_server_url": config.remote_server_url,
            "host": config.pvs_host,
            "certificate_trusted": bool(config.approved_fingerprint),
            "credential_stored": credentials.get(config.pvs_host) is not None,
            "mode": config.adapter_mode,
            "history_enabled": config.history_enabled,
            "poll_seconds": config.poll_seconds,
        }

    @app.post("/api/v1/setup/host")
    async def set_host(body: HostRequest) -> dict[str, str]:
        config = store.load()
        old_host = config.pvs_host
        config.pvs_host = body.host
        if old_host != body.host:
            config.approved_fingerprint = None
            config.approved_certificate_pem = None
            config.certificate_approved_at = None
            config.adapter_mode = "fixture"
        store.save(config)
        return {"host": config.pvs_host}

    @app.post("/api/v1/setup/probe")
    async def probe() -> Any:
        config = store.load()
        started = asyncio.get_running_loop().time()
        try:
            payload = await PublicPvsProbe(config.pvs_host).firmware()
        except Exception as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc
        return {
            "reachable": True,
            "latency_ms": round(
                (asyncio.get_running_loop().time() - started) * 1000,
                1,
            ),
            "response": payload,
        }

    @app.post("/api/v1/setup/discover")
    async def discover() -> dict[str, object]:
        config = store.load()
        candidates = await discover_pvs(config.pvs_host)
        return {"candidates": candidates}

    @app.post("/api/v1/setup/certificate/inspect")
    async def inspect() -> Any:
        try:
            return await inspect_certificate(store.load().pvs_host)
        except Exception as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc

    @app.post("/api/v1/setup/certificate/trust")
    async def trust(body: TrustRequest) -> dict[str, str]:
        config = store.load()
        try:
            identity = await inspect_certificate(config.pvs_host)
        except Exception as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc
        if identity.fingerprint != body.fingerprint:
            raise HTTPException(status_code=409, detail="Certificate changed before approval")
        config.approved_fingerprint = identity.fingerprint
        config.approved_certificate_pem = identity.pem
        config.certificate_approved_at = datetime.now(UTC).isoformat()
        store.save(config)
        return {"fingerprint": identity.fingerprint}

    @app.post("/api/v1/setup/credential")
    async def save_credential(body: CredentialRequest) -> dict[str, bool]:
        try:
            await verify_owner_credential(body.credential.upper())
        except (CertificateChangedError, CertificateNotTrustedError) as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        except Exception as exc:
            raise HTTPException(
                status_code=401,
                detail=(
                    "The gateway rejected those five characters. Use the final five "
                    "characters of the PVS gateway serial, including any letter."
                ),
            ) from exc
        credentials.set(store.load().pvs_host, body.credential.upper())
        return {"stored": True}

    @app.post("/api/v1/setup/credential/automatic")
    async def save_automatic_credential() -> dict[str, object]:
        config = store.load()
        if not config.approved_fingerprint or not config.approved_certificate_pem:
            raise HTTPException(status_code=409, detail="Trust the PVS certificate first")
        try:
            credential = await PublicPvsProbe(config.pvs_host).owner_credential(
                config.approved_fingerprint,
                config.approved_certificate_pem,
            )
            await verify_owner_credential(credential)
        except (CertificateChangedError, CertificateNotTrustedError) as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        except Exception:
            return {
                "stored": False,
                "automatic": False,
                "manual_required": True,
                "message": (
                    "HelioSlate found the gateway, but this firmware did not provide "
                    "a usable serial automatically. Follow one of the instructions below."
                ),
            }
        credentials.set(config.pvs_host, credential)
        return {
            "stored": True,
            "automatic": True,
            "manual_required": False,
            "message": "The gateway was identified and authenticated automatically.",
        }

    @app.delete("/api/v1/setup/credential")
    async def forget_credential() -> dict[str, bool]:
        credentials.delete(store.load().pvs_host)
        config = store.load()
        config.adapter_mode = "fixture"
        store.save(config)
        return {"deleted": True}

    @app.post("/api/v1/setup/mode")
    async def set_mode(body: ModeRequest) -> dict[str, str]:
        config = store.load()
        if body.mode == "live":
            if not config.approved_fingerprint:
                raise HTTPException(status_code=409, detail="Trust the PVS certificate first")
            if credentials.get(config.pvs_host) is None:
                raise HTTPException(status_code=409, detail="Store the owner credential first")
        config.adapter_mode = body.mode
        store.save(config)
        if body.mode == "live":
            try:
                await collector.refresh()
            except Exception as exc:
                config.adapter_mode = "fixture"
                store.save(config)
                raise HTTPException(status_code=502, detail=str(exc)) from exc
        return {"mode": config.adapter_mode}

    @app.get("/api/v1/diagnostics")
    async def diagnostics() -> FileResponse:
        destination = app_data / "exports" / "HelioSlate-Diagnostics.zip"
        config = store.load()
        await asyncio.to_thread(
            create_diagnostics_zip,
            destination,
            config,
            collector.latest,
            history.recent(24 * 30),
            collector.last_error,
        )
        return FileResponse(
            destination,
            filename="HelioSlate-Diagnostics.zip",
            media_type="application/zip",
        )

    selected_static = static_dir or packaged_static_dir()
    if selected_static.exists():
        assets = selected_static / "assets"
        if assets.exists():
            app.mount("/assets", StaticFiles(directory=assets), name="assets")

        @app.get("/{path:path}", include_in_schema=False)
        async def frontend(path: str) -> FileResponse:
            candidate = selected_static / path
            if path and candidate.is_file() and selected_static in candidate.parents:
                headers = {"Cache-Control": "no-store"} if path in {
                    "sw.js", "manifest.webmanifest", "index.html"
                } else None
                return FileResponse(candidate, headers=headers)
            return FileResponse(
                selected_static / "index.html", headers={"Cache-Control": "no-store"}
            )

    return app


app = create_app()
