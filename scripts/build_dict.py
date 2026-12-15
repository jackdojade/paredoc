#!/usr/bin/env python3
"""Parse source/ASD-STE100_ISSUE9.md into a compact JSON index (data/ste100_dict.json).

Zero external dependencies (Python 3.9+ stdlib only).
"""

import json
import re
import sys
from pathlib import Path
from typing import Dict, List, Optional, Tuple

REPO_ROOT = Path(__file__).resolve().parent.parent
SOURCE_MD = REPO_ROOT / "source" / "ASD-STE100_ISSUE9.md"
OUT_JSON = REPO_ROOT / "data" / "ste100_dict.json"

POS_RE = re.compile(
    r"^(?P<head>.+?)\s*\((?P<pos>n|v|adj|adv|prep|conj|pron|art|TN|TV|prefix)\)(?P<rest>.*)$"
)

PHRASE_ONLY_MAP = {
    "FOR EXAMPLE": ("FOR EXAMPLE", "phr", True),
    "such as": ("such as", "phr", False),
}

# Common irregular/plural helpers are augmented by explicit dictionary forms
FORM_WORD_RE = re.compile(r"\b[A-Z][A-Z\-]+\b")


def split_md_row(line: str) -> List[str]:
    """Split a markdown table row into stripped cells."""
    s = line.strip()
    if s.startswith("|"):
        s = s[1:]
    if s.endswith("|"):
        s = s[:-1]
    return [c.strip() for c in s.split("|")]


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
    forms: List[str] = [head.lower()]
    cleaned = rest.replace("No other verb forms.", "").replace("No other forms.", "")
    # Remove parenthetical notes like "(also ARE, WERE)" -> keep uppercase tokens
    for tok in FORM_WORD_RE.findall(cleaned):
        low = tok.lower()
        if low not in forms:
            forms.append(low)
    return forms


def parse_recurring_errors(lines: List[str]) -> List[Dict[str, str]]:
    errors: List[Dict[str, str]] = []
    in_section = False
    for line in lines:
        if "#### List of recurring errors" in line:
            in_section = True
            continue
        if in_section and line.startswith("<!-- Page 147"):
            break
        if in_section and line.startswith("|"):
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
        if "#### List of approved verbs" in line:
            in_section = True
            continue
        if in_section and line.startswith("<!-- Page 148"):
            break
        if in_section and line.startswith("|"):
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
    """Parse Part 2 dictionary tables starting at Page 149."""
    start_idx = 0
    for i, line in enumerate(lines):
        if "<!-- Page 149 -->" in line:
            start_idx = i
            break

    entries: List[dict] = []
    index_by_key: Dict[Tuple[str, str, bool], dict] = {}
    unparsed_rows: List[str] = []

    col_map: Optional[Dict[str, List[int]]] = None
    last_entry: Optional[dict] = None

    for lineno in range(start_idx, len(lines)):
        line = lines[lineno].strip()
        if not line.startswith("|"):
            continue
        cells = split_md_row(line)
        if not cells or is_separator_row(cells):
            continue

        # Detect table header row
        first_low = cells[0].lower()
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
                    target = "meanings" if last_entry["approved"] else "alternatives"
                    if meaning_cell not in last_entry[target]:
                        last_entry[target].append(meaning_cell)
                if ste_ex and ste_ex not in last_entry["ste_examples"]:
                    last_entry["ste_examples"].append(ste_ex)
                if non_ste_ex and non_ste_ex not in last_entry["non_ste_examples"]:
                    last_entry["non_ste_examples"].append(non_ste_ex)
            continue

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
                    target = "meanings" if last_entry["approved"] else "alternatives"
                    if meaning_cell not in last_entry[target]:
                        last_entry[target].append(meaning_cell)
                continue
            else:
                unparsed_rows.append(f"L{lineno + 1}: {raw_word}")
                continue
        else:
            head = re.sub(r"\s+", " ", m.group("head")).strip()
            pos = m.group("pos").strip()
            rest = m.group("rest").strip()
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

        if meaning_cell:
            target = "meanings" if approved else "alternatives"
            if meaning_cell not in entry[target]:
                entry[target].append(meaning_cell)
        if ste_ex and ste_ex not in entry["ste_examples"]:
            entry["ste_examples"].append(ste_ex)
        if non_ste_ex and non_ste_ex not in entry["non_ste_examples"]:
            entry["non_ste_examples"].append(non_ste_ex)

        last_entry = entry

    approved_entries = [e for e in entries if e["approved"]]
    unapproved_entries = [e for e in entries if not e["approved"]]
    return approved_entries, unapproved_entries, unparsed_rows


def build_inflection_index(approved_entries: List[dict]) -> Dict[str, List[str]]:
    """Map inflected forms -> list of approved lemmas (including regular noun plurals)."""
    infl: Dict[str, List[str]] = {}

    def add(form: str, lemma: str) -> None:
        form = form.lower().strip()
        if not form:
            return
        lst = infl.setdefault(form, [])
        if lemma not in lst:
            lst.append(lemma)

    for e in approved_entries:
        lemma = e["lemma"]
        pos = e["pos"]
        for f in e.get("forms", [lemma]):
            add(f, lemma)
        # Regular plural nouns (Rule 1.4 / Dictionary Intro: plural of countable nouns is permitted)
        if pos == "n" and " " not in lemma:
            if lemma.endswith(("s", "x", "z", "ch", "sh")):
                add(lemma + "es", lemma)
            elif lemma.endswith("y") and len(lemma) > 1 and lemma[-2] not in "aeiou":
                add(lemma[:-1] + "ies", lemma)
            else:
                add(lemma + "s", lemma)
        # Regular -ly adverbs from adjectives (Dictionary Intro p. 136)
        if pos == "adj" and " " not in lemma:
            if lemma.endswith("y") and len(lemma) > 2:
                add(lemma[:-1] + "ily", lemma)
            elif lemma.endswith("le") and len(lemma) > 2:
                add(lemma[:-1] + "y", lemma)
            elif lemma.endswith("ic"):
                add(lemma + "ally", lemma)
            else:
                add(lemma + "ly", lemma)
    return infl


def main() -> int:
    if not SOURCE_MD.exists():
        print(f"Error: source markdown not found at {SOURCE_MD}", file=sys.stderr)
        return 1

    lines = SOURCE_MD.read_text(encoding="utf-8").splitlines()
    recurring_errors = parse_recurring_errors(lines)
    approved_verbs = parse_approved_verbs(lines)
    approved_entries, unapproved_entries, unparsed = parse_dictionary(lines)
    inflection_index = build_inflection_index(approved_entries)

    payload = {
        "standard": "ASD-STE100 Issue 9 (January 2025)",
        "stats": {
            "approved_entries": len(approved_entries),
            "unapproved_entries": len(unapproved_entries),
            "unique_approved_lemmas": len({e["lemma"] for e in approved_entries}),
            "unique_unapproved_lemmas": len({e["lemma"] for e in unapproved_entries}),
            "approved_verbs_list": len(approved_verbs),
            "recurring_errors": len(recurring_errors),
        },
        "recurring_errors": recurring_errors,
        "approved_verbs": approved_verbs,
        "approved": approved_entries,
        "unapproved": unapproved_entries,
        "inflections": inflection_index,
    }

    OUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    OUT_JSON.write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")

    print(f"Wrote {OUT_JSON} ({OUT_JSON.stat().st_size / 1024:.1f} KB)")
    print(json.dumps(payload["stats"], indent=2))
    if unparsed:
        print(f"Unparsed rows ({len(unparsed)}):")
        for row in unparsed[:30]:
            print("  ", row)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
