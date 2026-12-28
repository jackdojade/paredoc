#!/usr/bin/env python3
# Required Notice: Copyright 2026 Viktar Hryhoryeu
"""Thin Python 3.9-compatible CLI entrypoint for paredoc."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import List, Optional

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from paredoc.paredoc import build_parser, main as _paredoc_main


def main(argv: Optional[List[str]] = None) -> int:
    return _paredoc_main(argv)


if __name__ == "__main__":
    raise SystemExit(main())
