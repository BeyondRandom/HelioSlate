from __future__ import annotations

import sys
from pathlib import Path
from unittest.mock import patch
from zipfile import ZipFile

from cx_Freeze import Executable, setup

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

build_options = {
    "build_exe": str(ROOT / "dist" / "HelioSlate"),
    "include_files": [
        (str(ROOT / "frontend" / "dist"), "lib/helioslate/static"),
    ],
    # Keep tracebacks useful without embedding absolute paths from this computer.
    # Namespace packages have no root file, so also map the import directories.
    "replace_paths": [
        ("*", Path(".")),
        *((entry, Path(".")) for entry in sys.path if Path(entry).is_absolute()),
    ],
    "include_msvcr": True,
    "packages": [
        "helioslate",
        "sqlalchemy.dialects.sqlite",
        "uvicorn",
        "win32ctypes.core",
        "win32ctypes.pywin32",
    ],
    "includes": [
        "keyring.backends.Windows",
    ],
    "excludes": [
        "mypy",
        "pydantic.mypy",
        "pydantic.v1.mypy",
        "pytest",
        "ruff",
        "tkinter",
    ],
    "silent_level": 1,
}

# cx_Freeze writes the host name into BUILD_CONSTANTS even when constants
# are supplied explicitly. Scope the substitution to the build process.
with patch("socket.gethostname", return_value="build-host"):
    setup(
        name="HelioSlate",
        version="0.14.0",
        description="Private, local-first SunPower PVS6 monitoring dashboard",
        options={"build_exe": build_options},
        executables=[
            Executable(
                script=str(ROOT / "backend" / "helioslate" / "launcher.py"),
                base="gui",
                target_name="HelioSlate.exe",
                icon=str(ROOT / "packaging" / "icons" / "helioslate.ico"),
                copyright="Copyright (c) HelioSlate contributors",
            )
        ],
    )

# cx_Freeze copies local package metadata into library.zip. An editable install
# can include an absolute source URL and metadata from a prior app version.
library = Path(build_options["build_exe"]) / "lib" / "library.zip"
clean = library.with_suffix(".tmp")
with ZipFile(library) as source, ZipFile(clean, "w") as target:
    for entry in source.infolist():
        package, _, filename = entry.filename.partition("/")
        if package.endswith(".dist-info") and (
            filename == "direct_url.json" or package.startswith("helioslate-")
        ):
            continue
        target.writestr(entry, source.read(entry))
clean.replace(library)
