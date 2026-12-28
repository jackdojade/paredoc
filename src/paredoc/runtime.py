# Required Notice: Copyright 2026 Viktar Hryhoryeu
"""Python 3.9-compatible runtime and uv-tool discovery helpers."""

from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Optional, Tuple

MIN_RUNTIME_PYTHON: Tuple[int, int] = (3, 10)


def is_runtime_compatible() -> bool:
    return sys.version_info[:2] >= MIN_RUNTIME_PYTHON


def find_uv_tool_python(package_name: str = "paredoc") -> Optional[Path]:
    """Locate a Python interpreter inside a `uv tool install <package>` environment."""
    uv_tools = Path.home() / ".local" / "share" / "uv" / "tools" / package_name
    candidate = uv_tools / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    return candidate if candidate.is_file() else None
