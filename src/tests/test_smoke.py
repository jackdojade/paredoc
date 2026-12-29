# Required Notice: Copyright 2027 Viktar Hryhoryeu
"""Stdlib unit and smoke tests for paredoc (runs cleanly without a BYO-spec dict)."""

from __future__ import annotations

import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

SRC_DIR = Path(__file__).resolve().parent.parent
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from paredoc import __version__
from paredoc.cli import build_parser, main
from paredoc.runtime import find_uv_tool_python, is_runtime_compatible

SYNTHETIC_GENERIC_MD = """# Synthetic Test Dictionary

## List of recurring errors

| Non-STE | STE |
| --- | --- |
| ensure (v) | MAKE SURE THAT |

## List of approved verbs

| A | B |
| --- | --- |
| INSTALL | CHECK |

## Part 2 Dictionary

| Word (part of speech) | Approved meaning / ALTERNATIVES | STE example | Non-STE example |
| --- | --- | --- | --- |
| THE (art) | Definite article | Install the cover. | |
| INSTALL (v), INSTALLS, INSTALLED | To put in place | Install the cover. | |
| COVER (n) | Protective lid | Install the cover. | |
| CHECK (n) | Inspection | Do a check. | |
| check (v) | DO A CHECK | Do a check. | Check the cover. |
| ensure (v) | MAKE SURE THAT | Make sure that it fits. | Ensure it fits. |
"""


class SmokeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._tmpdir = tempfile.TemporaryDirectory(prefix="paredoc_smoke_")
        cls.tmp_path = Path(cls._tmpdir.name)
        cls.md_path = cls.tmp_path / "synthetic_spec.md"
        cls.dict_path = cls.tmp_path / "paredoc_dict.json"
        cls.md_path.write_text(SYNTHETIC_GENERIC_MD, encoding="utf-8")
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = main(["init", "--from-md", str(cls.md_path), "--output", str(cls.dict_path)])
        assert rc == 0, f"Synthetic init failed: {buf.getvalue()}"

    @classmethod
    def tearDownClass(cls) -> None:
        cls._tmpdir.cleanup()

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

    def test_init_status_reports_built_dict(self) -> None:
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = main(["init", "--status", "--output", str(self.dict_path)])
        self.assertEqual(rc, 0)
        self.assertIn("BYO-spec dictionary:", buf.getvalue())

    def test_missing_dict_returns_actionable_byo_error(self) -> None:
        missing = self.tmp_path / "does_not_exist.json"
        err = io.StringIO()
        with redirect_stderr(err):
            rc = main(["verify", "--dict", str(missing), "--text", "Install the cover."])
        self.assertEqual(rc, 2)
        msg = err.getvalue()
        self.assertIn("BYO-spec", msg)
        self.assertIn("reapmd", msg)
        self.assertIn("--generic", msg)

    def test_verify_default_invites_human_review(self) -> None:
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = main(
                ["verify", "--dict", str(self.dict_path), "--mode", "procedural", "--text", "Install the cover."]
            )
        self.assertEqual(rc, 0)
        out = buf.getvalue()
        self.assertIn("RESULT: PASS", out)
        self.assertIn("human review required", out)

    def test_verify_auto_mode_omits_review_invitation(self) -> None:
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = main(
                [
                    "verify",
                    "--dict",
                    str(self.dict_path),
                    "--mode",
                    "procedural",
                    "--auto",
                    "--text",
                    "Install the cover.",
                ]
            )
        self.assertEqual(rc, 0)
        out = buf.getvalue()
        self.assertIn("RESULT: PASS", out)
        self.assertNotIn("human review required", out)

    def test_compact_surfaces_review_items_unless_auto(self) -> None:
        # "widget" is out-of-dictionary (unknown=1)
        buf_default = io.StringIO()
        with redirect_stdout(buf_default):
            rc1 = main(
                [
                    "verify",
                    "--dict",
                    str(self.dict_path),
                    "--mode",
                    "procedural",
                    "--compact",
                    "--text",
                    "Install the widget.",
                ]
            )
        self.assertEqual(rc1, 0)
        self.assertIn("REVIEW ITEMS: unknown=1", buf_default.getvalue())

        buf_auto = io.StringIO()
        with redirect_stdout(buf_auto):
            rc2 = main(
                [
                    "verify",
                    "--dict",
                    str(self.dict_path),
                    "--mode",
                    "procedural",
                    "--compact",
                    "--auto",
                    "--text",
                    "Install the widget.",
                ]
            )
        self.assertEqual(rc2, 0)
        self.assertNotIn("REVIEW ITEMS:", buf_auto.getvalue())

    def test_json_includes_review_mode(self) -> None:
        buf1 = io.StringIO()
        with redirect_stdout(buf1):
            main(["verify", "--dict", str(self.dict_path), "--json", "--text", "Install the cover."])
        self.assertEqual(json.loads(buf1.getvalue())["review_mode"], "human_review")

        buf2 = io.StringIO()
        with redirect_stdout(buf2):
            main(["verify", "--dict", str(self.dict_path), "--json", "--auto", "--text", "Install the cover."])
        self.assertEqual(json.loads(buf2.getvalue())["review_mode"], "auto")

    def test_urls_and_code_blocks_excluded_from_checks(self) -> None:
        sample = """# Example

[![Install the cover](https://img.youtube.com/vi/abc123/hqdefault.jpg)](https://www.youtube.com/watch?v=abc123)

https://drive.google.com/drive/folders/12345?usp=drive_link

<https://example.org/ensure/check> and www.example.com/ensure/watch.

[ref1]: https://example.net/ensure/drive "Ensure"

Install the cover with `ensure_cover()` and ``check --ensure`` and <code>ensure()</code>.

```python
# ensure this code block is ignored even with blank lines

def ensure_watch():
    return "check drive"
```

````markdown
```bash
ensure --check
```
````

<pre>
ensure_pre_block();
</pre>
"""
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = main(
                [
                    "verify",
                    "--dict",
                    str(self.dict_path),
                    "--mode",
                    "descriptive",
                    "--json",
                    "--auto",
                    "--text",
                    sample,
                ]
            )
        self.assertEqual(rc, 0, buf.getvalue())
        data = json.loads(buf.getvalue())
        self.assertEqual(data.get("unapproved_words", {}), {})
        self.assertEqual(data.get("structural_issues", []), [])
        self.assertEqual(data.get("pos_meaning_traps", {}), {})
        unknowns = [w.lower() for w in data.get("unknown_words", [])]
        for noise in ("https", "youtube", "watch", "drive", "google", "ensure", "python", "bash", "hqdefault", "ref1", "code"):
            self.assertNotIn(noise, unknowns)

    def test_chunk_does_not_split_fenced_code_blocks(self) -> None:
        sample = (
            "Install the cover.\n\n"
            "```python\n"
            "def ensure_a():\n"
            "    return 1\n\n"
            "def ensure_b():\n"
            "    return 2\n"
            "```\n\n"
            "Install the cover.\n"
        )
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = main(
                [
                    "chunk",
                    "--dict",
                    str(self.dict_path),
                    "--mode",
                    "procedural",
                    "--max-words",
                    "5",
                    "--json",
                    "--auto",
                    "--text",
                    sample,
                ]
            )
        self.assertEqual(rc, 0, buf.getvalue())
        data = json.loads(buf.getvalue())
        self.assertEqual(data["shared"].get("unapproved_words", {}), {})
        for ch in data["chunks"]:
            self.assertEqual(ch.get("structural_issues", []), [])


if __name__ == "__main__":
    unittest.main()
