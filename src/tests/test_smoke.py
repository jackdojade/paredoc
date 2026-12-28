# Required Notice: Copyright 2026 Viktar Hryhoryeu
"""Stdlib unit and smoke tests for paredoc."""

from __future__ import annotations

import io
import sys
import unittest
from contextlib import redirect_stdout
from pathlib import Path

SRC_DIR = Path(__file__).resolve().parent.parent
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from paredoc import __version__
from paredoc.cli import build_parser, main
from paredoc.runtime import find_uv_tool_python, is_runtime_compatible


class SmokeTests(unittest.TestCase):
    def test_version_string_nonempty(self) -> None:
        self.assertTrue(__version__)

    def test_runtime_compatible_returns_bool(self) -> None:
        self.assertIsInstance(is_runtime_compatible(), bool)

    def test_find_uv_tool_python_returns_optional_path(self) -> None:
        res = find_uv_tool_python("paredoc")
        self.assertTrue(res is None or isinstance(res, Path))

    def test_parser_builds(self) -> None:
        parser = build_parser()
        self.assertEqual(parser.prog, "paredoc")

    def test_cli_version_flag(self) -> None:
        buf = io.StringIO()
        with redirect_stdout(buf):
            with self.assertRaises(SystemExit) as cm:
                main(["--version"])
        self.assertEqual(cm.exception.code, 0)
        self.assertIn(f"paredoc {__version__}", buf.getvalue())

    def test_cli_verify_pass_smoke(self) -> None:
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = main(["verify", "--mode", "procedural", "--text", "Install the cover."])
        self.assertEqual(rc, 0)
        self.assertIn("RESULT: PASS", buf.getvalue())


if __name__ == "__main__":
    unittest.main()
