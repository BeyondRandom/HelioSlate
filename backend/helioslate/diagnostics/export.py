from __future__ import annotations

import json
import platform
import tempfile
import zipfile
from pathlib import Path
from typing import Any

from helioslate import __version__
from helioslate.config import AppConfig
from helioslate.domain.models import Snapshot
from helioslate.security.redaction import contains_suspicious_secret, redact


def create_diagnostics_zip(
    destination: Path,
    config: AppConfig,
    snapshot: Snapshot | None,
    history: list[dict[str, Any]],
    last_error: str | None,
) -> Path:
    with tempfile.TemporaryDirectory(prefix="helioslate-diagnostics-") as directory:
        root = Path(directory)
        application = {
            "helioslate_version": __version__,
            "windows_version": platform.platform(),
            "python_version": platform.python_version(),
            "adapter_mode": config.adapter_mode,
            "pvs_address": config.pvs_host,
            "approved_fingerprint_suffix": (
                config.approved_fingerprint[-17:]
                if config.approved_fingerprint
                else None
            ),
            "history_sample_count": len(history),
            "last_error": last_error,
        }
        files = {
            "application.json": application,
            "snapshot.json": snapshot.model_dump(mode="json") if snapshot else None,
            "history.json": history,
        }
        for filename, payload in files.items():
            text = json.dumps(redact(payload), indent=2) + "\n"
            if contains_suspicious_secret(text):
                raise RuntimeError(f"Diagnostic secret scan failed for {filename}")
            (root / filename).write_text(text, encoding="utf-8")

        destination.parent.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(destination, "w", zipfile.ZIP_DEFLATED) as archive:
            for file in sorted(root.iterdir()):
                archive.write(file, file.name)
    return destination

