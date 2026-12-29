from __future__ import annotations

import ctypes
import json
import logging
import socket
import ssl
import sys
import threading
import time
import traceback
import urllib.request
import webbrowser
from collections.abc import Callable
from pathlib import Path

import uvicorn
from PIL import Image, ImageDraw

from helioslate.config import ConfigStore, default_data_dir
from helioslate.main import create_app
from helioslate.network.onboarding import ONBOARDING_LOCAL_PORT, create_onboarding_app
from helioslate.network.tailscale import TailscaleFunnelError, enable_onboarding_funnel
from helioslate.network.tls import (
    ensure_server_certificate,
    hardened_server_ssl_context,
    local_addresses,
)
from helioslate.pvs.credentials import NetworkCredentialStore

logger = logging.getLogger(__name__)


def configure_logging() -> Path:
    log_path = default_data_dir() / "logs" / "helioslate.log"
    log_path.parent.mkdir(parents=True, exist_ok=True)
    # Per-poll HTTP successes can grow into a multi-gigabyte log on an
    # always-on host. Keep errors and warnings without recording every URL.
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
        handlers=[logging.FileHandler(log_path, encoding="utf-8")],
        force=True,
    )

    def log_thread_exception(args: threading.ExceptHookArgs) -> None:
        if args.exc_value is None:
            logger.error(
                "Unhandled exception in thread %s",
                args.thread.name if args.thread else "unknown",
            )
            return
        logger.error(
            "Unhandled exception in thread %s",
            args.thread.name if args.thread else "unknown",
            exc_info=(args.exc_type, args.exc_value, args.exc_traceback),
        )

    threading.excepthook = log_thread_exception
    return log_path


def find_loopback_port(preferred: int = 0) -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as server:
        if 1024 <= preferred <= 65535:
            try:
                server.bind(("127.0.0.1", preferred))
                return preferred
            except OSError:
                pass
        server.bind(("127.0.0.1", 0))
        return int(server.getsockname()[1])


def previous_dashboard_port() -> int:
    # Keep a Home Screen installation's origin stable after host upgrades,
    # including an upgrade that stops the previous process without cleanup.
    for filename in ("runtime.json", "dashboard-port.json"):
        try:
            payload = json.loads((default_data_dir() / filename).read_text(encoding="utf-8"))
            port = int(payload["port"])
            if 1024 <= port <= 65535:
                return port
        except (OSError, ValueError, KeyError, TypeError):
            continue
    return 0


def acquire_single_instance() -> object | None:
    if sys.platform != "win32":
        return object()
    kernel32 = ctypes.windll.kernel32
    handle = kernel32.CreateMutexW(None, False, "Local\\HelioSlate.Application")
    if not handle or kernel32.GetLastError() == 183:
        return None
    return int(handle)


def runtime_file() -> Path:
    return default_data_dir() / "runtime.json"


def open_existing_instance() -> bool:
    try:
        payload = json.loads(runtime_file().read_text(encoding="utf-8"))
        port = int(payload["port"])
        with urllib.request.urlopen(  # noqa: S310 - fixed loopback URL
            f"http://127.0.0.1:{port}/api/v1/health",
            timeout=1,
        ) as response:
            if response.status == 200:
                webbrowser.open(f"http://127.0.0.1:{port}/")
                return True
    except (OSError, ValueError, KeyError, json.JSONDecodeError):
        return False
    return False


def tray_image() -> Image.Image:
    image = Image.new("RGBA", (64, 64), (12, 16, 20, 255))
    draw = ImageDraw.Draw(image)
    draw.ellipse((20, 20, 44, 44), fill=(244, 201, 93, 255))
    for angle in range(0, 360, 45):
        import math

        radians = math.radians(angle)
        start = (32 + math.cos(radians) * 18, 32 + math.sin(radians) * 18)
        end = (32 + math.cos(radians) * 25, 32 + math.sin(radians) * 25)
        draw.line((start, end), fill=(244, 201, 93, 255), width=4)
    return image


def local_post(url: str, path: str) -> None:
    request = urllib.request.Request(  # noqa: S310 - fixed loopback URL
        f"{url.rstrip('/')}{path}",
        data=b"",
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=3):  # noqa: S310 - fixed loopback URL
        pass


def quick_status(url: str) -> str:
    try:
        with urllib.request.urlopen(  # noqa: S310 - fixed loopback URL
            f"{url.rstrip('/')}/api/v1/snapshot",
            timeout=3,
        ) as response:
            payload = json.loads(response.read())
        flow = payload["flow"]
        solar = format_power(flow["solar_w"]["value"])
        home = format_power(flow["home_w"]["value"])
        exported = format_power(flow["grid_export_w"]["value"])
        return f"HelioSlate • Solar {solar} • Home {home} • Export {exported}"
    except (OSError, ValueError, KeyError, TypeError, json.JSONDecodeError):
        return "HelioSlate • Local solar collection"


def format_power(value: object) -> str:
    if not isinstance(value, int | float):
        return "—"
    if value >= 1000:
        return f"{value / 1000:.1f} kW"
    return f"{round(value)} W"


def set_start_with_windows(enabled: bool) -> None:
    if sys.platform != "win32":
        return
    import winreg

    key_path = r"Software\Microsoft\Windows\CurrentVersion\Run"
    with winreg.OpenKey(
        winreg.HKEY_CURRENT_USER,
        key_path,
        0,
        winreg.KEY_SET_VALUE,
    ) as key:
        if enabled:
            executable = Path(sys.executable)
            winreg.SetValueEx(
                key,
                "HelioSlate",
                0,
                winreg.REG_SZ,
                f'"{executable}" --minimized',
            )
        else:
            try:
                winreg.DeleteValue(key, "HelioSlate")
            except FileNotFoundError:
                pass


def run_tray(url: str, stop: Callable[[], None]) -> None:
    try:
        import pystray  # type: ignore[import-untyped]
    except ImportError:
        return

    icon: pystray.Icon
    status_stop = threading.Event()

    def open_dashboard(_: object = None, __: object = None) -> None:
        webbrowser.open(url)

    def exit_application(_: object = None, __: object = None) -> None:
        status_stop.set()
        stop()
        icon.stop()

    def pause_collection(_: object = None, __: object = None) -> None:
        local_post(url, "/api/v1/collection/pause")

    def resume_collection(_: object = None, __: object = None) -> None:
        local_post(url, "/api/v1/collection/resume")

    def export_diagnostics(_: object = None, __: object = None) -> None:
        webbrowser.open(f"{url.rstrip('/')}/api/v1/diagnostics")

    def open_settings(_: object = None, __: object = None) -> None:
        webbrowser.open(f"{url.rstrip('/')}/#settings")

    def enable_autostart(_: object = None, __: object = None) -> None:
        set_start_with_windows(True)

    icon = pystray.Icon(
        "HelioSlate",
        tray_image(),
        "HelioSlate",
        menu=pystray.Menu(
            pystray.MenuItem("Open Dashboard", open_dashboard, default=True),
            pystray.MenuItem("Pause Collection", pause_collection),
            pystray.MenuItem("Resume Collection", resume_collection),
            pystray.MenuItem("Start with Windows", enable_autostart),
            pystray.MenuItem("Export Diagnostics", export_diagnostics),
            pystray.MenuItem("Settings", open_settings),
            pystray.MenuItem("Exit", exit_application),
        ),
    )

    def update_status() -> None:
        while not status_stop.wait(15):
            icon.title = quick_status(url)[:127]

    icon.title = quick_status(url)[:127]
    status_thread = threading.Thread(
        target=update_status,
        name="HelioSlate tray status",
        daemon=True,
    )
    status_thread.start()
    try:
        icon.run()
    finally:
        status_stop.set()


def main() -> None:
    configure_logging()
    logger.info("Starting HelioSlate %s", sys.argv)
    mutex = acquire_single_instance()
    if mutex is None:
        open_existing_instance()
        return
    config_store = ConfigStore()
    config = config_store.load()
    preferred = previous_dashboard_port()
    if preferred in {config.remote_portal_port, config.lan_port, ONBOARDING_LOCAL_PORT}:
        preferred = 0
    port = find_loopback_port(preferred)
    url = f"http://127.0.0.1:{port}/"
    application = create_app(config_store=config_store)
    server = uvicorn.Server(
        uvicorn.Config(
            application,
            host="127.0.0.1",
            port=port,
            log_level="warning",
            access_log=False,
            log_config=None,
        )
    )
    thread = threading.Thread(target=server.run, name="HelioSlate API", daemon=True)
    thread.start()
    lan_server: uvicorn.Server | None = None
    lan_thread: threading.Thread | None = None
    remote_server: uvicorn.Server | None = None
    remote_thread: threading.Thread | None = None
    onboarding_server: uvicorn.Server | None = None
    onboarding_thread: threading.Thread | None = None
    if config.node_mode == "host":
        key_password = NetworkCredentialStore().get_or_create_key_password(
            config.server_id
        )
        certificate_path, key_path, fingerprint = ensure_server_certificate(
            default_data_dir() / "network",
            config.server_id,
            key_password,
        )
        lan_server = uvicorn.Server(
            uvicorn.Config(
                application,
                host="0.0.0.0",  # noqa: S104 - paired TLS API intentionally uses LAN
                port=config.lan_port,
                log_level="warning",
                access_log=False,
                log_config=None,
                lifespan="off",
                ssl_certfile=str(certificate_path),
                ssl_keyfile=str(key_path),
                ssl_keyfile_password=key_password,
                ssl_context_factory=hardened_server_ssl_context,
                server_header=False,
                proxy_headers=False,
                limit_concurrency=64,
                backlog=64,
            )
        )
        lan_thread = threading.Thread(
            target=lan_server.run,
            name="HelioSlate paired server",
            daemon=True,
        )
        lan_thread.start()
        addresses = ", ".join(
            f"https://{address}:{config.lan_port}"
            for address in sorted(local_addresses())
            if not address.is_loopback
        )
        logger.info(
            "Paired server %s listening at %s (certificate %s)",
            config.server_id,
            addresses or "no private LAN address",
            fingerprint,
        )
        remote_server = uvicorn.Server(
            uvicorn.Config(
                application,
                host="127.0.0.1",
                port=config.remote_portal_port,
                log_level="warning",
                access_log=False,
                log_config=None,
                lifespan="off",
                server_header=False,
                proxy_headers=False,
                limit_concurrency=64,
                backlog=64,
            )
        )
        remote_thread = threading.Thread(
            target=remote_server.run,
            name="HelioSlate private remote portal",
            daemon=True,
        )
        remote_thread.start()
        onboarding_server = uvicorn.Server(
            uvicorn.Config(
                create_onboarding_app(),
                host="127.0.0.1",
                port=ONBOARDING_LOCAL_PORT,
                log_level="warning",
                access_log=False,
                log_config=None,
                lifespan="off",
                server_header=False,
                proxy_headers=False,
                limit_concurrency=32,
                backlog=32,
            )
        )
        onboarding_thread = threading.Thread(
            target=onboarding_server.run,
            name="HelioSlate public invitation helper",
            daemon=True,
        )
        onboarding_thread.start()
        if config.onboarding_funnel_enabled:
            def restore_funnel() -> None:
                for _ in range(50):
                    if onboarding_server and onboarding_server.started:
                        break
                    time.sleep(0.1)
                try:
                    enable_onboarding_funnel()
                except TailscaleFunnelError as exc:
                    logger.warning("Could not restore the invitation Funnel: %s", exc)

            threading.Thread(
                target=restore_funnel,
                name="HelioSlate Funnel restore",
                daemon=True,
            ).start()
        if config.remote_access_enabled:
            logger.info(
                "Private remote portal listening at %s",
                config.tailscale_remote_url
                or f"127.0.0.1:{config.remote_portal_port}",
            )
    for _ in range(50):
        if server.started:
            break
        time.sleep(0.1)
    runtime_file().parent.mkdir(parents=True, exist_ok=True)
    if server.started:
        (default_data_dir() / "dashboard-port.json").write_text(
            json.dumps({"port": port}), encoding="utf-8"
        )
    runtime_file().write_text(
        json.dumps(
            {
                "port": port,
                "node_mode": config.node_mode,
                "lan_port": config.lan_port if config.node_mode == "host" else None,
            }
        ),
        encoding="utf-8",
    )
    if "--minimized" not in sys.argv:
        webbrowser.open(url)

    def stop() -> None:
        server.should_exit = True
        if lan_server:
            lan_server.should_exit = True
        if remote_server:
            remote_server.should_exit = True
        if onboarding_server:
            onboarding_server.should_exit = True

    try:
        run_tray(url, stop)
        stop()
        thread.join(timeout=8)
        if thread.is_alive():
            server.force_exit = True
            thread.join(timeout=2)
        if lan_thread:
            lan_thread.join(timeout=5)
        if remote_thread:
            remote_thread.join(timeout=5)
        if onboarding_thread:
            onboarding_thread.join(timeout=5)
    except KeyboardInterrupt:
        stop()
        thread.join(timeout=5)
    finally:
        try:
            runtime_file().unlink()
        except FileNotFoundError:
            pass


if __name__ == "__main__":
    # Check the frozen TLS libraries without starting collection or touching user data.
    if "--check-runtime" in sys.argv:
        try:
            ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
            ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        except (OSError, RuntimeError):
            sys.exit(1)
        sys.exit(0)
    try:
        main()
    except BaseException:
        crash_path = default_data_dir() / "logs" / "startup-crash.log"
        crash_path.parent.mkdir(parents=True, exist_ok=True)
        crash_path.write_text(traceback.format_exc(), encoding="utf-8")
        raise
