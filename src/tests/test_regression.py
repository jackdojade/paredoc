#!/usr/bin/env python3
"""Zero-dependency regression suite for paredoc.

Run from the repository root:
    python3 -m unittest discover -s src/tests -v
"""

import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Optional

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
SRC_DIR = REPO_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from paredoc.build_dict import resolve_dict_path

DICT_PATH = resolve_dict_path()
HAS_BYO_DICT = DICT_PATH.is_file()
SKIP_BYO_MSG = (
    f"Local BYO-spec dictionary not built at {DICT_PATH}. "
    "Run `paredoc init --from-md <ASD-STE100_ISSUE9.md>` or `--from-pdf <pdf>` to run full regression tests."
)
PAREDOC_CLI = REPO_ROOT / "src" / "paredoc" / "paredoc.py"
RULES_SUMMARY = REPO_ROOT / "references" / "rules-summary.md"
FIXTURE_PATH = REPO_ROOT / "src" / "tests" / "fixtures" / "standard_examples.json"


def run_cli(*args: str, stdin_text: Optional[str] = None) -> subprocess.CompletedProcess:
    cmd = [sys.executable, str(PAREDOC_CLI), *args]
    return subprocess.run(
        cmd,
        input=stdin_text,
        text=True,
        capture_output=True,
        timeout=15,
        cwd=str(REPO_ROOT),
    )


def _balanced_parens(text: str) -> bool:
    depth = 0
    for ch in text:
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
            if depth < 0:
                return False
    return depth == 0


@unittest.skipUnless(HAS_BYO_DICT, SKIP_BYO_MSG)
class TestDictionaryIntegrity(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw = DICT_PATH.read_text(encoding="utf-8")
        cls.data = json.loads(cls.raw)

    def test_top_level_schema_and_stats(self):
        for key in (
            "standard",
            "stats",
            "recurring_errors",
            "approved_verbs",
            "approved",
            "unapproved",
            "inflections",
            "multiword_inflections",
        ):
            self.assertIn(key, self.data, f"Missing top-level key: {key}")

        stats = self.data["stats"]
        self.assertEqual(stats.get("unparsed_rows", 0), 0)
        self.assertEqual(len(self.data["recurring_errors"]), 39)
        self.assertGreaterEqual(len(self.data["approved_verbs"]), 200)
        self.assertGreaterEqual(len(self.data["approved"]), 800)
        self.assertGreaterEqual(len(self.data["unapproved"]), 1250)
        self.assertGreaterEqual(len(self.data["multiword_inflections"]), 20)
        # Compact JSON serialization (no multi-line pretty printing)
        self.assertNotIn("\n  ", self.raw[:2000])

    def test_no_ocr_wraps_or_parser_artifacts(self):
        hyphen_space_re = re.compile(r"[A-Za-z]-\s+[A-Za-z]")
        bad_wraps = []
        bad_parens = []
        bad_trailing_use = []
        bad_alt_leak = []
        bad_forms_prefix = []

        for section in ("approved", "unapproved"):
            for entry in self.data[section]:
                lemma = entry.get("lemma", "") or ""
                word = entry.get("word", "") or ""
                if hyphen_space_re.search(lemma) or hyphen_space_re.search(word):
                    bad_wraps.append((section, word, lemma))
                if lemma.lower().startswith("forms.") or word.lower().startswith("forms."):
                    bad_forms_prefix.append((section, word, lemma))
                meanings = entry.get("meanings", []) or []
                alts = entry.get("alternatives", []) or []
                for m in meanings:
                    if re.search(r"\buse:\s*$", m, re.IGNORECASE):
                        bad_trailing_use.append((section, word, m))
                    if "ALTERNATIVES" in m:
                        bad_alt_leak.append((section, word, m))
                for alt in alts:
                    if "ALTERNATIVES" in alt:
                        bad_alt_leak.append((section, word, alt))
                    if not _balanced_parens(alt):
                        bad_parens.append((section, word, alt))

        self.assertEqual(bad_wraps, [], f"OCR hyphen-space wraps: {bad_wraps}")
        self.assertEqual(bad_parens, [], f"Unbalanced parens in alternatives: {bad_parens}")
        self.assertEqual(bad_trailing_use, [], f"Truncated trailing 'use:' notes: {bad_trailing_use}")
        self.assertEqual(bad_alt_leak, [], f"'ALTERNATIVES' leakage: {bad_alt_leak}")
        self.assertEqual(bad_forms_prefix, [], f"'forms.' headword bleed: {bad_forms_prefix}")

    def test_known_entry_fixes(self):
        app_by_lemma = {}
        for entry in self.data["approved"]:
            app_by_lemma.setdefault(entry["lemma"], []).append(entry)
        unapp_by_lemma = {}
        for entry in self.data["unapproved"]:
            unapp_by_lemma.setdefault(entry["lemma"], []).append(entry)
        infl = self.data["inflections"]
        mw_infl = self.data["multiword_inflections"]

        # GOOD / BETTER / BEST approved (source L5927)
        self.assertIn("good", app_by_lemma)
        self.assertIn("better", infl)
        self.assertIn("best", infl)
        self.assertIn("good", infl["better"])
        self.assertIn("good", infl["best"])

        # STEADILY unapproved (source L7258)
        self.assertIn("steadily", unapp_by_lemma)

        # Repaired OCR hyphen-space headwords
        for word in (
            "counterclockwise",
            "electromagnetic",
            "electromagnetically",
            "interchangeable",
            "unsatisfactorily",
            "unsatisfactory",
        ):
            self.assertIn(word, app_by_lemma, f"Missing repaired headword: {word}")

        # ACTIVATE / DEACTIVATE forms present
        self.assertIn("activates", infl)
        self.assertIn("activated", infl)
        self.assertIn("deactivates", infl)
        self.assertIn("deactivated", infl)

        # CAN / COULD approved
        self.assertIn("can", app_by_lemma)
        self.assertIn("could", infl)
        self.assertIn("can", infl["could"])

        # EAT continuation examples preserved
        eat_entries = app_by_lemma.get("eat", [])
        self.assertTrue(eat_entries)
        self.assertTrue(any(e.get("ste_examples") for e in eat_entries))

        # Multi-word inflections separated from single-word inflections
        for key in infl:
            self.assertNotIn(" ", key, f"Space found in single-word inflections: {key}")
        self.assertIn("comes on", mw_infl)
        self.assertIn("went off", mw_infl)
        self.assertIn("made sure", mw_infl)

        # Previously masked -ly adverbs remain unapproved
        for adv in (
            "alternatively",
            "badly",
            "dangerously",
            "generally",
            "highly",
            "nearly",
            "primarily",
            "sharply",
        ):
            self.assertIn(adv, unapp_by_lemma, f"Expected unapproved adverb: {adv}")
            self.assertNotIn(adv, app_by_lemma, f"Unapproved adverb wrongly approved: {adv}")
            self.assertNotIn(adv, infl, f"Unapproved adverb masked by inflections: {adv}")


@unittest.skipUnless(HAS_BYO_DICT, SKIP_BYO_MSG)
class TestIssue9StandardBenchmark(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fixture = json.loads(FIXTURE_PATH.read_text(encoding="utf-8"))
        src_dir = str(REPO_ROOT / "src")
        if src_dir not in sys.path:
            sys.path.insert(0, src_dir)
        from paredoc import paredoc as paredoc_mod

        cls.paredoc = paredoc_mod
        cls.ste_dict = paredoc_mod.STEDictionary(DICT_PATH)

    def test_word_count_rules_8_4_to_8_7(self):
        wrong = []
        checked = 0
        for entry in self.fixture["entries"]:
            wc = entry.get("expected_word_count_ste")
            if wc is None:
                continue
            checked += 1
            if entry.get("rule_id") == "8.4":
                first_sent = self.paredoc.split_paragraphs_and_sentences(entry["ste"])[0][0]
                got = self.paredoc.count_ste_words(first_sent)
            else:
                got = self.paredoc.count_ste_words(entry["ste"])
            if got != wc:
                wrong.append((entry["id"], entry["rule_id"], got, wc, entry["ste"]))
        self.assertGreaterEqual(checked, 14)
        self.assertEqual(wrong, [], f"Word count mismatches: {wrong}")

    def test_standard_examples_regression_thresholds(self):
        entries = self.fixture["entries"]
        fns_checked = []
        fns_all = []
        fps_structural = []
        fps_dict = []

        for entry in entries:
            mode = entry.get("mode", "procedural")
            if entry.get("non_ste"):
                rep = self.paredoc.analyze_text(
                    entry["non_ste"], self.ste_dict, mode=mode
                )
                if not _report_has_hard_failure(rep):
                    fns_all.append(entry["id"])
                    if entry.get("check_verify", True):
                        fns_checked.append((entry["id"], entry["rule_id"], entry["non_ste"]))

            rep_ste = self.paredoc.analyze_text(
                entry["ste"], self.ste_dict, mode=mode
            )
            if _report_has_hard_failure(rep_ste):
                if rep_ste.get("structural_issues"):
                    fps_structural.append((entry["id"], entry["rule_id"], rep_ste["structural_issues"]))
                else:
                    fps_dict.append((entry["id"], entry["rule_id"]))

        self.assertEqual(
            fps_structural,
            [],
            f"Unexpected structural false positives on valid Issue 9 STE: {fps_structural}",
        )
        # Preserve Issue 9 ground truth: these 15 are unapproved Part 2 words
        # appearing in verbatim examples without TN tags; do not regress higher.
        self.assertLessEqual(
            len(fps_dict),
            15,
            f"Dict false positives increased ({len(fps_dict)} > 15): {fps_dict}",
        )
        self.assertLessEqual(
            len(fns_checked),
            16,
            f"Checked false negatives increased ({len(fns_checked)} > 16): {fns_checked}",
        )
        self.assertLessEqual(len(fns_all), 22)


def _report_has_hard_failure(rep: dict) -> bool:
    return bool(
        rep.get("structural_issues")
        or rep.get("unapproved_words")
        or rep.get("unapproved_phrases")
    )


@unittest.skipUnless(HAS_BYO_DICT, SKIP_BYO_MSG)
class TestRuleAndCLIRegressions(unittest.TestCase):
    def test_text_empty_does_not_block(self):
        proc = run_cli("verify", "--mode", "procedural", "--text", "")
        self.assertEqual(proc.returncode, 0)
        self.assertIn("RESULT: PASS", proc.stdout)

    def test_all_caps_seen_tokens_bug(self):
        text = "The ENSURES indicator glows. This step ensures safety."
        proc = run_cli("verify", "--mode", "descriptive", "--text", text)
        self.assertEqual(proc.returncode, 1)
        self.assertIn("ensures", proc.stdout.lower())

    def test_contractions_curly_and_ascii(self):
        for s in (
            "Don\u2019t remove the panel.",
            "It'll stop the motor.",
            "He's ready for the task.",
            "You could've checked the valve.",
        ):
            proc = run_cli("verify", "--mode", "procedural", "--text", s)
            self.assertEqual(proc.returncode, 1, f"Expected FAIL for: {s}\n{proc.stdout}")

    def test_multiword_unapproved_inflected_and_noun_prep_guard(self):
        for bad in (
            "The system shuts down.",
            "The circuit consists of two resistors.",
            "This leak accounted for the drop.",
        ):
            proc = run_cli("verify", "--mode", "descriptive", "--text", bad)
            self.assertEqual(proc.returncode, 1, f"Expected FAIL for: {bad}\n{proc.stdout}")

        ok = run_cli("verify", "--mode", "descriptive", "--text", "The switch on the panel is open.")
        self.assertEqual(ok.returncode, 0, f"Unexpected FAIL on noun+prep:\n{ok.stdout}")

    def test_must_have_lexical_vs_perfect_aux(self):
        for ok_txt in (
            "You must have 4 frames.",
            "You must have the tool.",
        ):
            proc = run_cli("verify", "--mode", "descriptive", "--text", ok_txt)
            self.assertEqual(proc.returncode, 0, f"Lexical 'must have' FP: {ok_txt}\n{proc.stdout}")

        # In procedural mode, 'you must' correctly triggers Rule 5.3 (imperative)
        p53 = run_cli("verify", "--mode", "procedural", "--text", "You must have the tool.")
        self.assertEqual(p53.returncode, 1)
        self.assertIn("5.3", p53.stdout)
        self.assertNotIn("3.4", p53.stdout)

        for bad_txt in (
            "You must have completed the test.",
            "The unit must have been tested.",
            "The operator must have done the procedure.",
        ):
            proc = run_cli("verify", "--mode", "procedural", "--text", bad_txt)
            self.assertEqual(proc.returncode, 1, f"Perfect 'must have' FN: {bad_txt}\n{proc.stdout}")
            self.assertIn("3.4", proc.stdout)

    def test_passive_vs_approved_permitted_adjective(self):
        bad = run_cli("verify", "--mode", "procedural", "--text", "The bolt is tightened by the technician.")
        self.assertEqual(bad.returncode, 1)
        self.assertIn("3.6", bad.stdout)

        ok = run_cli("verify", "--mode", "descriptive", "--text", "A value of 2 mm is permitted.")
        self.assertEqual(ok.returncode, 0, f"Approved 'permitted (adj)' FP:\n{ok.stdout}")

    def test_british_spelling_quotes_and_ing(self):
        bad_uk = run_cli("verify", "--mode", "descriptive", "--text", "The colour of the cable is red.")
        self.assertEqual(bad_uk.returncode, 1)
        self.assertIn("1.14", bad_uk.stdout)

        ok_quoted = run_cli("verify", "--mode", "descriptive", "--text", 'The label says "colour".')
        self.assertEqual(ok_quoted.returncode, 0, f"Quoted UK word FP:\n{ok_quoted.stdout}")

        bad_ing = run_cli("verify", "--mode", "procedural", "--text", "Using a tool, remove the bolt.")
        self.assertEqual(bad_ing.returncode, 1)
        self.assertIn("3.5", bad_ing.stdout)

    def test_glossary_preserves_multiword_tn(self):
        with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False) as tf:
            tf.write("main landing gear\n")
            gpath = tf.name
        try:
            proc = run_cli(
                "verify",
                "--mode",
                "descriptive",
                "--glossary",
                gpath,
                "--text",
                "The main pump is open.",
            )
            self.assertEqual(proc.returncode, 1, f"Glossary wrongly whitelisted 'main':\n{proc.stdout}")
            self.assertIn("main", proc.stdout.lower())
        finally:
            os.unlink(gpath)

    def test_ui_mode_paths_flags_pipes_and_settings_ground_truth(self):
        # Windows paths, CLI flags, domains, scripts stripped in --ui
        ui_ok = "\n".join(
            [
                r"Folder: %LOCALAPPDATA%\xprobe\profile",
                r"Path: C:\Users\test\xprobe\profile",
                "Flag: --reset-profile",
                "URL: buycoffee.to",
                "Run start.sh or start.vbs.",
            ]
        )
        proc = run_cli("verify", "--ui", "--mode", "descriptive", "--text", ui_ok)
        self.assertEqual(proc.returncode, 0, f"UI path/flag FP:\n{proc.stdout}")

        # Pipe-delimited table row splits into cells (no fake 6.3 length error)
        pipe_row = (
            "VisECAD pair | Cross-probe, SCH, PCB, 3D, AR | "
            "Full cross-probe with pin links, net links, and two files. | "
            "If one file is missing, cross-probe cannot operate."
        )
        proc_pipe = run_cli("verify", "--ui", "--mode", "descriptive", "--text", pipe_row)
        self.assertNotIn("[6.3]", proc_pipe.stdout, f"Pipe row merged into fake 6.3:\n{proc_pipe.stdout}")

        # Installing… fails 3.5 in --ui
        proc_prog = run_cli("verify", "--ui", "--mode", "descriptive", "--text", "Installing\u2026")
        self.assertEqual(proc_prog.returncode, 1)
        self.assertIn("3.5", proc_prog.stdout)

        # Standard ground truth preserved: unapproved UI title 'Settings' still fails
        proc_settings = run_cli("verify", "--ui", "--mode", "descriptive", "--text", "Settings")
        self.assertEqual(proc_settings.returncode, 1)
        self.assertIn("settings", proc_settings.stdout.lower())

    def test_token_efficiency_chunk_and_json(self):
        src_text = RULES_SUMMARY.read_text(encoding="utf-8")
        p_chunk = run_cli("chunk", "--mode", "descriptive", "--file", str(RULES_SUMMARY), "--max-words", "350")
        self.assertEqual(p_chunk.returncode, 0)
        self.assertLessEqual(
            len(p_chunk.stdout),
            int(len(src_text) * 1.15),
            f"chunk output bloated: {len(p_chunk.stdout)} vs input {len(src_text)}",
        )

        p_compact = run_cli(
            "chunk", "--mode", "descriptive", "--file", str(RULES_SUMMARY), "--max-words", "350", "--compact"
        )
        self.assertEqual(p_compact.returncode, 0)
        self.assertLessEqual(
            len(p_compact.stdout),
            int(len(src_text) * 0.85),
            f"chunk --compact bloated: {len(p_compact.stdout)} vs input {len(src_text)}",
        )

        p_json = run_cli(
            "analyze",
            "--mode",
            "procedural",
            "--json",
            "--text",
            "Ensure that you verify the colour of the panel before removal.",
        )
        self.assertIn(p_json.returncode, (0, 1))
        parsed = json.loads(p_json.stdout)
        self.assertIsInstance(parsed, dict)
        self.assertNotIn("\n  ", p_json.stdout)


if __name__ == "__main__":
    unittest.main()
