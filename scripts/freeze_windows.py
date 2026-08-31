from __future__ import annotations

import sys
from pathlib import Path

from cx_Freeze import Executable, setup

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

build_options = {
    "build_exe": str(ROOT / "dist" / "HelioSlate"),
    "include_files": [
        (str(ROOT / "frontend" / "dist"), "lib/helioslate/static"),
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

setup(
    name="HelioSlate",
    version="0.13.10",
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
