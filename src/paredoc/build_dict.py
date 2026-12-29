#!/usr/bin/env python3
# Required Notice: Copyright 2026 Viktar Hryhoryeu
"""Build a local paredoc dictionary index (paredoc_dict.json) from a user-supplied
ASD-STE100 Issue 9 Markdown or PDF copy (BYO-spec).

Zero external dependencies (Python 3.10+ stdlib only).
Optional PDF conversion backends:
  - Recommended: reapmd CLI (100% offline, highest table fidelity)
  - Generic fallback: pdfplumber or PyMuPDF (fitz), or any Markdown converter via --from-md
"""

from __future__ import annotations

import argparse
import importlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Dict, List, Optional, Tuple

PACKAGE_DIR = Path(__file__).resolve().parent
REPO_ROOT = PACKAGE_DIR.parent.parent
DEFAULT_LOCAL_SOURCE_MD = REPO_ROOT / "private" / "source" / "ASD-STE100_ISSUE9.md"
OFFICIAL_DOWNLOAD_URL = "https://www.asd-ste100.org/STE_downloads.html#article02-2l"


def default_dict_path() -> Path:
    """Return the OS-appropriate user-writable path for the local BYO-spec dictionary."""
    if os.name == "nt":
        base = Path(os.environ.get("LOCALAPPDATA") or (Path.home() / "AppData" / "Local"))
        return base / "paredoc" / "paredoc_dict.json"
    xdg = os.environ.get("XDG_DATA_HOME", "").strip()
    base = Path(xdg).expanduser() if xdg else (Path.home() / ".local" / "share")
    return base / "paredoc" / "paredoc_dict.json"


def resolve_dict_path(explicit: Optional[str] = None) -> Path:
    """Resolve the dictionary path: --dict > PAREDOC_DICT > user data dir > package dir."""
    if explicit:
        return Path(explicit).expanduser()
    env_path = os.environ.get("PAREDOC_DICT", "").strip()
    if env_path:
        return Path(env_path).expanduser()
    user_path = default_dict_path()
    if user_path.is_file():
        return user_path
    pkg_path = PACKAGE_DIR / "paredoc_dict.json"
    if pkg_path.is_file():
        return pkg_path
    return user_path


def missing_dict_instructions(target_path: Path) -> str:
    """Return an actionable BYO-spec setup message when paredoc_dict.json is not present."""
    return (
        f"Local BYO-spec dictionary not found at: {target_path}\n"
        "paredoc does not redistribute the copyrighted ASD-STE100 specification or dictionary.\n\n"
        "Quick setup (Bring Your Own Spec):\n"
        f"  1. Request a free official copy of ASD-STE100 Issue 9 from ASD/STEMG:\n"
        f"     {OFFICIAL_DOWNLOAD_URL}\n"
        "  2. Build your local dictionary index (choose one):\n"
        "     - Recommended (100% offline, highest table fidelity with reapmd):\n"
        "         reapmd export --input ASD-STE100_ISSUE9.pdf\n"
        "         paredoc init --from-md ASD-STE100_ISSUE9.md\n"
        "       (Or run `paredoc init --from-pdf ASD-STE100_ISSUE9.pdf` when `reapmd` is on PATH.)\n"
        "     - Generic (no reapmd required):\n"
        "         pip install pdfplumber && paredoc init --from-pdf ASD-STE100_ISSUE9.pdf --generic\n"
        "       Or convert the PDF to Markdown tables with any tool (Docling, Marker, Pandoc, etc.)\n"
        "       and run: paredoc init --from-md <converted.md>\n"
    )

INLINE_IMAGE_RE = re.compile(r"!\[[^]]*\]\([^)]*\)")

POS_RE = re.compile(
    r"^(?P<head>.+?)\s*\((?P<pos>n|v|adj|adv|prep|conj|pron|art|TN|TV|prefix)\)(?P<rest>.*)$"
)

PHRASE_ONLY_MAP = {
    "FOR EXAMPLE": ("FOR EXAMPLE", "phr", True),
    "such as": ("such as", "phr", False),
}

# Common irregular/plural helpers are augmented by explicit dictionary forms
FORM_WORD_RE = re.compile(r"\b[A-Z][A-Z\-]+\b")

# Headwords where OCR split a single unhyphenated word across PDF lines
OCR_HYPHEN_WRAP_RE = re.compile(r"(?<=[A-Za-z])-\s+(?=[A-Za-z])")

# Non-modal regular verbs whose Issue 9 PDF table row omitted -s/-ed forms
NON_MODAL_REGULAR_FALLBACK_EXCLUDE = {"can", "cannot", "must"}

# Uncountable / irregular nouns where naive +s/+es produces bogus forms
UNCOUNTABLE_NOUNS = {"data", "equipment", "information", "contents"}
IRREGULAR_NOUN_PLURALS = {"life": ["lives"]}

# Leading bleed-over prefix from previous row's "No other verb forms."
LEADING_FORMS_RE = re.compile(r"^forms\.\s+(?=\S)", re.IGNORECASE)

# Split "For other" / "meanings, use: ..." continuation
SPLIT_NOTE_PREFIX_RE = re.compile(
    r"\b(?:for other|for safety|for lights|for electrical|you can)\s*$", re.IGNORECASE
)
TRAILING_USE_RE = re.compile(r"\buse:\s*$", re.IGNORECASE)


def repair_ocr_hyphens(
    text: str, is_headword: bool = False, wrapped_map: Optional[Dict[str, str]] = None
) -> str:
    """Repair PDF line-wrap hyphen-space artifacts (e.g. 'ELECTROMAG- NETIC')."""
    if "- " not in text:
        return text
    if is_headword:
        return OCR_HYPHEN_WRAP_RE.sub("", text)
    if wrapped_map:
        def _repl(match: re.Match) -> str:
            raw = match.group(0)
            key = raw.lower()
            if key in wrapped_map:
                target = wrapped_map[key]
                return target.upper() if raw.isupper() else target
            return OCR_HYPHEN_WRAP_RE.sub("-", raw)

        return re.sub(r"[A-Za-z]+-\s+[A-Za-z]+", _repl, text)
    return OCR_HYPHEN_WRAP_RE.sub("-", text)


def clean_meaning_cell(text: str, wrapped_map: Optional[Dict[str, str]] = None) -> str:
    """Normalize OCR artifacts inside meaning/alternative cells."""
    text = repair_ocr_hyphens(text, is_headword=False, wrapped_map=wrapped_map)
    text = re.sub(r"\s+", " ", text).strip()
    # Fix OCR '(WITH A FILE (TN)' -> '(WITH A FILE [TN])' when paren is unclosed
    if text.count("(") > text.count(")") and re.search(r"\((TN|TV)\)\s*$", text):
        text = re.sub(r"\((TN|TV)\)\s*$", r"[\1])", text)
    return text


def split_md_row(line: str) -> List[str]:
    """Split a markdown table row into stripped cells, removing inline image tags."""
    s = line.strip()
    if s.startswith("|"):
        s = s[1:]
    if s.endswith("|"):
        s = s[:-1]
    return [re.sub(r"\s+", " ", INLINE_IMAGE_RE.sub("", c)).strip() for c in s.split("|")]


def is_separator_row(cells: List[str]) -> bool:
    return all(re.fullmatch(r":?-{2,}:?", c.strip()) for c in cells if c.strip() != "") and any(
        "-" in c for c in cells
    )


def is_approved_headword(head: str) -> bool:
    """In ASD-STE100, approved words are in UPPERCASE and unapproved in lowercase."""
    letters = [ch for ch in head if ch.isalpha()]
    if not letters:
        return False
    return all(ch.isupper() for ch in letters)


def extract_forms(head: str, pos: str, rest: str, approved: bool) -> List[str]:
    """Extract explicitly permitted inflected forms from column 1."""
    if not approved:
        return []
    head_low = head.lower()
    forms: List[str] = [head_low]
    cleaned = rest.replace("No other verb forms.", "").replace("No other forms.", "")
    cleaned = re.sub(r"\bno other(?:\s+verb)?\s*$", "", cleaned, flags=re.IGNORECASE).strip()

    if " " in head_low:
        # Multi-word approved entries (e.g. "COME ON (v), COMES ON, CAME ON"):
        # keep full multi-word phrases so particles like "on"/"off"/"sure" never leak.
        no_parens = re.sub(r"\([^)]*\)", "", cleaned)
        for chunk in no_parens.split(","):
            phrase = re.sub(r"\s+", " ", chunk).strip()
            if not phrase:
                continue
            # Require uppercase letters only (with spaces/hyphens) for approved forms
            if all(ch.isupper() or ch in " -" for ch in phrase):
                low = phrase.lower()
                if low not in forms:
                    forms.append(low)
        return forms

    # Single-word approved entries: extract uppercase tokens (e.g. "(BETTER, BEST)", "ALSO ARE")
    for tok in FORM_WORD_RE.findall(cleaned):
        low = tok.lower()
        if low not in forms:
            forms.append(low)
    return forms


def regular_verb_forms(lemma: str) -> List[str]:
    """Generate regular -s/-ed forms for approved regular verbs missing PDF form lists."""
    out = [lemma]
    if lemma.endswith("e"):
        out.append(lemma + "s")
        out.append(lemma + "d")
    elif lemma.endswith("y") and len(lemma) > 1 and lemma[-2] not in "aeiou":
        out.append(lemma[:-1] + "ies")
        out.append(lemma[:-1] + "ied")
    elif lemma.endswith(("s", "x", "z", "ch", "sh", "o")):
        out.append(lemma + "es")
        out.append(lemma + "ed")
    else:
        out.append(lemma + "s")
        out.append(lemma + "ed")
    return out


def finalize_notes(items: List[str]) -> List[str]:
    """Merge split 'For other / meanings, use:' notes and trailing 'use:' lists."""
    if not items:
        return items

    # Pass 1: join line-wrapped fragments like 'For other' + 'meanings, use: START (v)'
    pass1: List[str] = []
    i = 0
    while i < len(items):
        cur = items[i]
        while (
            i + 1 < len(items)
            and SPLIT_NOTE_PREFIX_RE.search(cur)
            and items[i + 1]
            and items[i + 1][0].islower()
        ):
            cur = f"{cur} {items[i + 1]}"
            i += 1
        pass1.append(cur)
        i += 1

    # Pass 2: join trailing 'use:' notes with the replacement entries that follow
    pass2: List[str] = []
    i = 0
    while i < len(pass1):
        cur = pass1[i]
        if TRAILING_USE_RE.search(cur) and i + 1 < len(pass1):
            reps: List[str] = []
            j = i + 1
            while j < len(pass1):
                nxt = pass1[j]
                # Stop if another numbered definition or new 'For ... use:' note begins
                if re.match(r"^\d+\.\s", nxt) or re.search(r"\bfor\b.*\buse:", nxt, re.IGNORECASE):
                    break
                reps.append(nxt)
                j += 1
            if reps:
                cur = f"{cur} {', '.join(reps)}"
                i = j
                pass2.append(cur)
                continue
        pass2.append(cur)
        i += 1
    return pass2


def _heading_text(line: str) -> str:
    """Return normalized lowercase heading text without Markdown '#' or emphasis."""
    return re.sub(r"[#*_`]+", "", line).strip().lower()


def _is_heading_named(line: str, target: str) -> bool:
    """True when `line` is a Markdown heading (or bold title) matching `target`."""
    stripped = line.strip()
    if stripped.startswith("|") or stripped.startswith("- {"):
        return False
    if stripped.startswith("#"):
        return _heading_text(stripped) == target
    if stripped.startswith("**") and stripped.endswith("**"):
        return _heading_text(stripped) == target
    return False


def parse_recurring_errors(lines: List[str]) -> List[Dict[str, str]]:
    errors: List[Dict[str, str]] = []
    in_section = False
    for line in lines:
        if not in_section:
            if _is_heading_named(line, "list of recurring errors"):
                in_section = True
            continue
        if (
            line.startswith("<!-- Page 147")
            or _is_heading_named(line, "list of approved verbs")
            or ("word (part of speech)" in line.lower() and line.lstrip().startswith("|"))
        ):
            break
        if line.lstrip().startswith("|"):
            cells = split_md_row(line)
            if len(cells) >= 2 and not is_separator_row(cells):
                if cells[0].lower() == "non-ste":
                    continue
                if cells[0] and cells[1]:
                    errors.append({"non_ste": cells[0], "ste": cells[1]})
    return errors


def parse_approved_verbs(lines: List[str]) -> List[str]:
    verbs: List[str] = []
    in_section = False
    for line in lines:
        if not in_section:
            if _is_heading_named(line, "list of approved verbs"):
                in_section = True
            continue
        if (
            line.startswith("<!-- Page 148")
            or ("word (part of speech)" in line.lower() and line.lstrip().startswith("|"))
        ):
            break
        if line.lstrip().startswith("|"):
            cells = split_md_row(line)
            if is_separator_row(cells):
                continue
            for c in cells:
                c = c.strip()
                if not c or len(c) == 1 or c == "X, Y, Z":
                    continue
                if all(ch.isupper() or ch in " -" for ch in c):
                    verbs.append(c.lower())
    return sorted(set(verbs))


def parse_dictionary(lines: List[str]) -> Tuple[List[dict], List[dict], List[str]]:
    """Parse Part 2 dictionary tables (works with reapmd page markers or generic Markdown)."""
    start_idx = -1
    for i, line in enumerate(lines):
        if "<!-- Page 149 -->" in line:
            start_idx = i
            break
    if start_idx < 0:
        for i, line in enumerate(lines):
            s = line.strip().lower()
            if s.startswith("|") and (
                "word (part of speech)" in s
                or ("approved meaning" in s and "alternatives" in s)
            ):
                start_idx = i
                break
    if start_idx < 0:
        start_idx = 0

    entries: List[dict] = []
    index_by_key: Dict[Tuple[str, str, bool], dict] = {}
    unparsed_rows: List[str] = []

    col_map: Optional[Dict[str, List[int]]] = None
    last_entry: Optional[dict] = None
    wrapped_headword_map: Dict[str, str] = {}

    for lineno in range(start_idx, len(lines)):
        line = lines[lineno].strip()
        if not line.startswith("|"):
            continue
        cells = split_md_row(line)
        if not cells or is_separator_row(cells):
            continue

        # Detect table header row (including split headers like Page 399 L7364)
        first_low = cells[0].lower()
        if (
            "word (part of speech)" in first_low
            or first_low == "word"
            or first_low in ("(part of speech)", "part of speech")
        ):
            if "word (part of speech)" in first_low or first_low == "word":
                col_map = {"word": [0], "meaning": [], "ste": [], "non_ste": []}
                for idx, h in enumerate(cells):
                    hl = h.lower()
                    if idx == 0:
                        continue
                    elif "approved meaning" in hl or "alternatives" in hl:
                        col_map["meaning"].append(idx)
                    elif "non-ste" in hl:
                        col_map["non_ste"].append(idx)
                    elif "ste example" in hl:
                        col_map["ste"].append(idx)
                # Fallback for unexpected headers
                if not col_map["meaning"] and len(cells) >= 2:
                    col_map["meaning"] = [1]
                if not col_map["ste"] and len(cells) >= 3:
                    col_map["ste"] = [len(cells) - 2]
                if not col_map["non_ste"] and len(cells) >= 4:
                    col_map["non_ste"] = [len(cells) - 1]
            continue

        if col_map is None:
            continue

        def get_cell(indices: List[int]) -> str:
            vals = []
            for idx in indices:
                if idx < len(cells) and cells[idx]:
                    if cells[idx] not in vals:
                        vals.append(cells[idx])
            return " ".join(vals).strip()

        raw_word = cells[0].strip() if cells else ""
        meaning_cell = get_cell(col_map["meaning"])
        ste_ex = get_cell(col_map["ste"])
        non_ste_ex = get_cell(col_map["non_ste"])

        # Continuation row (empty column 1)
        if not raw_word:
            if last_entry is not None:
                if meaning_cell:
                    mc = clean_meaning_cell(meaning_cell, wrapped_headword_map)
                    target = "meanings" if last_entry["approved"] else "alternatives"
                    if mc and mc not in last_entry[target]:
                        last_entry[target].append(mc)
                if ste_ex:
                    se = repair_ocr_hyphens(ste_ex, wrapped_map=wrapped_headword_map)
                    if se not in last_entry["ste_examples"]:
                        last_entry["ste_examples"].append(se)
                if non_ste_ex:
                    nse = repair_ocr_hyphens(non_ste_ex, wrapped_map=wrapped_headword_map)
                    if nse not in last_entry["non_ste_examples"]:
                        last_entry["non_ste_examples"].append(nse)
            continue

        # Handle OCR bleed where 'forms.' from the previous row's 'No other verb forms.'
        # prefixed the next entry's headword (e.g. L5927 'forms. GOOD (adj)', L7258 'forms. steadily (adv)')
        if LEADING_FORMS_RE.match(raw_word):
            if last_entry is not None:
                last_entry["no_other_forms"] = True
            raw_word = LEADING_FORMS_RE.sub("", raw_word, count=1).strip()

        m = POS_RE.match(raw_word)
        if not m:
            if raw_word in PHRASE_ONLY_MAP:
                head, pos, approved = PHRASE_ONLY_MAP[raw_word]
                rest = ""
            # Handle rare OCR splits where col 0 is continuation text (e.g., "No other verb forms.", "forms.")
            elif last_entry is not None and (
                "no other" in raw_word.lower()
                or raw_word.lower() in ("forms.", "verb forms.")
                or raw_word.startswith("(")
                or raw_word.startswith("also ")
            ):
                if "forms." in raw_word.lower():
                    last_entry["no_other_forms"] = True
                extra_forms = extract_forms(
                    last_entry["word"], last_entry["pos"], raw_word, last_entry["approved"]
                )
                for f in extra_forms:
                    if f not in last_entry["forms"]:
                        last_entry["forms"].append(f)
                if meaning_cell:
                    mc = clean_meaning_cell(meaning_cell, wrapped_headword_map)
                    target = "meanings" if last_entry["approved"] else "alternatives"
                    if mc and mc not in last_entry[target]:
                        last_entry[target].append(mc)
                if ste_ex:
                    se = repair_ocr_hyphens(ste_ex, wrapped_map=wrapped_headword_map)
                    if se not in last_entry["ste_examples"]:
                        last_entry["ste_examples"].append(se)
                if non_ste_ex:
                    nse = repair_ocr_hyphens(non_ste_ex, wrapped_map=wrapped_headword_map)
                    if nse not in last_entry["non_ste_examples"]:
                        last_entry["non_ste_examples"].append(nse)
                continue
            else:
                unparsed_rows.append(f"L{lineno + 1}: {raw_word}")
                continue
        else:
            raw_head = re.sub(r"\s+", " ", m.group("head")).strip()
            raw_head = re.sub(r"\s+\)", ")", re.sub(r"\(\s+", "(", raw_head))
            # Track OCR hyphen-space headword wraps so matching examples are repaired too
            if "- " in raw_head:
                for hw_wrap in re.findall(r"[A-Za-z]+-\s+[A-Za-z]+", raw_head):
                    wrapped_headword_map[hw_wrap.lower()] = OCR_HYPHEN_WRAP_RE.sub("", hw_wrap).lower()
            head = repair_ocr_hyphens(raw_head, is_headword=True)
            pos = m.group("pos").strip()
            rest = repair_ocr_hyphens(m.group("rest").strip(), is_headword=True)
            approved = is_approved_headword(head)
            # Handle "MATT (or MATTE)" -> approved headword with alternate spelling
            if head == "MATT (or MATTE)":
                head = "MATT"
                rest = "MATTE " + rest
                approved = True
        key = (head.lower(), pos, approved)

        if key in index_by_key:
            entry = index_by_key[key]
        else:
            entry = {
                "word": head.upper() if approved else head.lower(),
                "lemma": head.lower(),
                "pos": pos,
                "approved": approved,
                "forms": extract_forms(head, pos, rest, approved),
                "no_other_forms": "no other" in rest.lower(),
                "meanings": [] if approved else None,
                "alternatives": None if approved else [],
                "ste_examples": [],
                "non_ste_examples": [],
            }
            # Remove None keys for compactness
            entry = {k: v for k, v in entry.items() if v is not None}
            index_by_key[key] = entry
            entries.append(entry)

        # Repair cross-row unclosed-paren spill (e.g. L4850 APPLY -> L4851 appoint)
        if meaning_cell and last_entry is not None and last_entry is not entry:
            prev_target = "meanings" if last_entry["approved"] else "alternatives"
            prev_list = last_entry.get(prev_target, [])
            if prev_list and prev_list[-1].count("(") > prev_list[-1].count(")") and ")" in meaning_cell:
                m_spill = re.match(
                    r"^([^()]*\)\s*(?:[a-z][^A-Z]*?\s+)?)(?=[A-Z]{2,}|$)", meaning_cell
                )
                if m_spill:
                    spill = clean_meaning_cell(m_spill.group(1), wrapped_headword_map)
                    if spill:
                        prev_list[-1] = f"{prev_list[-1]} {spill}".strip()
                    meaning_cell = meaning_cell[m_spill.end():].strip()

        if meaning_cell:
            mc = clean_meaning_cell(meaning_cell, wrapped_headword_map)
            target = "meanings" if approved else "alternatives"
            if mc and mc not in entry[target]:
                entry[target].append(mc)
        if ste_ex:
            se = repair_ocr_hyphens(ste_ex, wrapped_map=wrapped_headword_map)
            if se not in entry["ste_examples"]:
                entry["ste_examples"].append(se)
        if non_ste_ex:
            nse = repair_ocr_hyphens(non_ste_ex, wrapped_map=wrapped_headword_map)
            if nse not in entry["non_ste_examples"]:
                entry["non_ste_examples"].append(nse)

        last_entry = entry

    # Post-pass: fill regular verb forms omitted in Issue 9 PDF table (ACTIVATE, DEACTIVATE)
    # and merge split/trailing 'use:' notes in meanings and alternatives.
    for e in entries:
        if (
            e["approved"]
            and e["pos"] == "v"
            and " " not in e["lemma"]
            and len(e.get("forms", [])) == 1
            and not e.get("no_other_forms")
            and e["lemma"] not in NON_MODAL_REGULAR_FALLBACK_EXCLUDE
        ):
            e["forms"] = regular_verb_forms(e["lemma"])
        if "meanings" in e:
            e["meanings"] = finalize_notes(e["meanings"])
        if "alternatives" in e:
            e["alternatives"] = finalize_notes(e["alternatives"])

    approved_entries = [e for e in entries if e["approved"]]
    unapproved_entries = [e for e in entries if not e["approved"]]
    return approved_entries, unapproved_entries, unparsed_rows


def build_inflection_index(
    approved_entries: List[dict], unapproved_entries: List[dict]
) -> Tuple[Dict[str, List[str]], Dict[str, List[str]]]:
    """Map single-word inflected forms -> list of approved lemmas, and keep multi-word forms separate.

    Per Issue 9 p. 136, -ly adverbs are NOT auto-generated from adjectives because
    many generated forms are either unapproved (e.g. 'badly', 'highly', 'nearly')
    or invalid/different in meaning (e.g. 'manily', 'hardly', 'barely', 'shortly').
    Approved -ly adverbs are explicit entries in Part 2.
    """
    infl: Dict[str, List[str]] = {}
    mw_infl: Dict[str, List[str]] = {}
    app_lemmas = {e["lemma"] for e in approved_entries}
    unapp_only_lemmas = {e["lemma"] for e in unapproved_entries} - app_lemmas

    def add(target: Dict[str, List[str]], form: str, lemma: str) -> None:
        form = form.lower().strip()
        if not form:
            return
        lst = target.setdefault(form, [])
        if lemma not in lst:
            lst.append(lemma)

    for e in approved_entries:
        lemma = e["lemma"]
        pos = e["pos"]
        for f in e.get("forms", [lemma]):
            f_clean = f.lower().strip()
            if " " in f_clean:
                add(mw_infl, f_clean, lemma)
            else:
                add(infl, f_clean, lemma)
        # Regular plural nouns (Rule 1.4 / Dictionary Intro: plural of countable nouns is permitted)
        if pos == "n" and " " not in lemma and lemma not in UNCOUNTABLE_NOUNS:
            if lemma in IRREGULAR_NOUN_PLURALS:
                for p in IRREGULAR_NOUN_PLURALS[lemma]:
                    if p not in unapp_only_lemmas:
                        add(infl, p, lemma)
            else:
                if lemma.endswith(("s", "x", "z", "ch", "sh")):
                    plural = lemma + "es"
                elif lemma.endswith("y") and len(lemma) > 1 and lemma[-2] not in "aeiou":
                    plural = lemma[:-1] + "ies"
                else:
                    plural = lemma + "s"
                if plural not in unapp_only_lemmas:
                    add(infl, plural, lemma)
    return infl, mw_infl


def build_from_markdown(source_md: Path, out_json: Path) -> Tuple[dict, List[str]]:
    """Parse an ASD-STE100 Issue 9 Markdown file and write paredoc_dict.json."""
    if not source_md.is_file():
        raise FileNotFoundError(f"Source Markdown not found: {source_md}")

    lines = source_md.read_text(encoding="utf-8").splitlines()
    recurring_errors = parse_recurring_errors(lines)
    approved_verbs = parse_approved_verbs(lines)
    approved_entries, unapproved_entries, unparsed = parse_dictionary(lines)
    if not approved_entries and not unapproved_entries:
        raise ValueError(
            f"No ASD-STE100 dictionary table rows were found in {source_md}. "
            "Ensure the Markdown contains Part 2 tables with a 'Word (part of speech)' header."
        )

    inflection_index, multiword_inflection_index = build_inflection_index(
        approved_entries, unapproved_entries
    )

    payload = {
        "standard": "ASD-STE100 Issue 9 (January 2025)",
        "stats": {
            "approved_entries": len(approved_entries),
            "unapproved_entries": len(unapproved_entries),
            "unique_approved_lemmas": len({e["lemma"] for e in approved_entries}),
            "unique_unapproved_lemmas": len({e["lemma"] for e in unapproved_entries}),
            "approved_verbs_list": len(approved_verbs),
            "recurring_errors": len(recurring_errors),
            "inflections": len(inflection_index),
            "multiword_inflections": len(multiword_inflection_index),
            "unparsed_rows": len(unparsed),
        },
        "recurring_errors": recurring_errors,
        "approved_verbs": approved_verbs,
        "approved": approved_entries,
        "unapproved": unapproved_entries,
        "inflections": inflection_index,
        "multiword_inflections": multiword_inflection_index,
    }

    out_json.parent.mkdir(parents=True, exist_ok=True)
    out_json.write_text(
        json.dumps(payload, ensure_ascii=False, separators=(",", ":")),
        encoding="utf-8",
    )
    return payload, unparsed


def find_reapmd_command() -> Optional[List[str]]:
    """Locate an installed `reapmd` CLI executable if available on PATH."""
    exe = shutil.which("reapmd")
    if exe:
        return [exe]
    return None


def _table_to_md(rows: List[List[Optional[str]]]) -> List[str]:
    """Convert extracted PDF table rows into GFM pipe-table lines."""
    md_lines: List[str] = []
    if not rows:
        return md_lines
    width = max(len(r) for r in rows if r)
    if width < 2:
        return md_lines
    for idx, raw_row in enumerate(rows):
        if not raw_row:
            continue
        cells = [
            re.sub(r"\s+", " ", (c or "").replace("|", "/")).strip()
            for c in list(raw_row) + [""] * (width - len(raw_row))
        ]
        if not any(cells):
            continue
        md_lines.append("| " + " | ".join(cells) + " |")
        if idx == 0:
            md_lines.append("| " + " | ".join(["---"] * width) + " |")
    return md_lines


def extract_tables_generic_pdf(pdf_path: Path, out_md: Path) -> str:
    """Generic PDF-to-Markdown table extractor using pdfplumber or PyMuPDF (fitz)."""
    md_lines: List[str] = []

    try:
        pdfplumber = importlib.import_module("pdfplumber")
    except ImportError:
        pdfplumber = None

    if pdfplumber is not None:
        with pdfplumber.open(str(pdf_path)) as pdf:
            for page_no, page in enumerate(pdf.pages, 1):
                md_lines.append(f"\n<!-- Page {page_no} -->\n")
                text = page.extract_text() or ""
                for heading in ("List of recurring errors", "List of approved verbs"):
                    if heading.lower() in text.lower():
                        md_lines.append(f"#### {heading}\n")
                for tbl in page.extract_tables() or []:
                    md_lines.extend(_table_to_md(tbl))
                    md_lines.append("")
        out_md.write_text("\n".join(md_lines), encoding="utf-8")
        return "pdfplumber"

    try:
        fitz = importlib.import_module("fitz")
    except ImportError:
        fitz = None

    if fitz is not None:
        doc = fitz.open(str(pdf_path))
        try:
            for page_no, page in enumerate(doc, 1):
                md_lines.append(f"\n<!-- Page {page_no} -->\n")
                text = page.get_text("text") or ""
                for heading in ("List of recurring errors", "List of approved verbs"):
                    if heading.lower() in text.lower():
                        md_lines.append(f"#### {heading}\n")
                if hasattr(page, "find_tables"):
                    finder = page.find_tables()
                    for tbl in getattr(finder, "tables", []) or []:
                        md_lines.extend(_table_to_md(tbl.extract()))
                        md_lines.append("")
        finally:
            doc.close()
        out_md.write_text("\n".join(md_lines), encoding="utf-8")
        return "pymupdf"

    raise RuntimeError(
        "No PDF-to-Markdown backend found.\n"
        "Choose one of these options:\n"
        "  1. Recommended (100% offline, highest table fidelity):\n"
        "     Install `reapmd` (`pip install reapmd` or `uv tool install reapmd`, or use the /reapmd skill),\n"
        "     then run `paredoc init --from-pdf <ASD-STE100_ISSUE9.pdf>`.\n"
        "  2. Generic Python PDF extractor:\n"
        "     Run `pip install pdfplumber` (or `pip install pymupdf`),\n"
        "     then run `paredoc init --from-pdf <ASD-STE100_ISSUE9.pdf> --generic`.\n"
        "  3. Any external Markdown converter (Docling, Marker, Pandoc, etc.):\n"
        "     Convert the official PDF to Markdown tables, then run `paredoc init --from-md <converted.md>`."
    )


def build_from_pdf(
    pdf_path: Path,
    out_json: Path,
    *,
    prefer_generic: bool = False,
    keep_md: Optional[Path] = None,
) -> Tuple[dict, List[str], str]:
    """Convert a user-supplied ASD-STE100 PDF to Markdown and build paredoc_dict.json."""
    if not pdf_path.is_file():
        raise FileNotFoundError(f"Source PDF not found: {pdf_path}")

    with tempfile.TemporaryDirectory(prefix="paredoc_init_") as tmpdir:
        tmp_dir = Path(tmpdir)
        reapmd_cmd = None if prefer_generic else find_reapmd_command()
        if reapmd_cmd is not None:
            backend = "reapmd"
            cmd = [*reapmd_cmd, "export", "--input", str(pdf_path), "--output", str(tmp_dir)]
            res = subprocess.run(cmd, capture_output=True, text=True)
            if res.returncode != 0:
                raise RuntimeError(
                    f"reapmd export failed (exit {res.returncode}):\n"
                    f"{(res.stderr or res.stdout).strip()}"
                )
            md_candidates = sorted(tmp_dir.glob("*.md"))
            if not md_candidates:
                raise RuntimeError(f"reapmd did not produce a Markdown file in {tmp_dir}")
            md_path = md_candidates[0]
        else:
            md_path = tmp_dir / f"{pdf_path.stem}.md"
            backend = extract_tables_generic_pdf(pdf_path, md_path)

        if keep_md is not None:
            keep_md.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(md_path, keep_md)

        payload, unparsed = build_from_markdown(md_path, out_json)
        return payload, unparsed, backend


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="Build local paredoc_dict.json from a user-supplied ASD-STE100 Issue 9 Markdown or PDF file."
    )
    src = parser.add_mutually_exclusive_group()
    src.add_argument("--from-md", type=Path, help="Path to converted ASD-STE100 Issue 9 Markdown file.")
    src.add_argument("--from-pdf", type=Path, help="Path to official ASD-STE100 Issue 9 PDF file.")
    parser.add_argument(
        "--output",
        type=Path,
        default=None,
        help=f"Destination JSON path (default: {default_dict_path()}).",
    )
    parser.add_argument(
        "--generic",
        action="store_true",
        help="Skip reapmd and use generic PDF extraction (pdfplumber/PyMuPDF) with --from-pdf.",
    )
    parser.add_argument(
        "--keep-md",
        type=Path,
        default=None,
        help="Optional path to save intermediate Markdown when using --from-pdf.",
    )
    args = parser.parse_args(argv)
    out_json = (args.output or default_dict_path()).expanduser()

    try:
        if args.from_pdf is not None:
            payload, unparsed, backend = build_from_pdf(
                args.from_pdf.expanduser(),
                out_json,
                prefer_generic=args.generic,
                keep_md=args.keep_md.expanduser() if args.keep_md else None,
            )
            print(f"Converted PDF via {backend} and wrote {out_json} ({out_json.stat().st_size / 1024:.1f} KB)")
        else:
            source_md = (args.from_md or DEFAULT_LOCAL_SOURCE_MD).expanduser()
            payload, unparsed = build_from_markdown(source_md, out_json)
            print(f"Wrote {out_json} ({out_json.stat().st_size / 1024:.1f} KB)")
    except (FileNotFoundError, RuntimeError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    print(json.dumps(payload["stats"], indent=2))
    if unparsed:
        print(f"Unparsed rows ({len(unparsed)}):")
        for row in unparsed[:30]:
            print("  ", row)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
