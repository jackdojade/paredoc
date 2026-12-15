#!/usr/bin/env python3
"""Token-efficient ASD-STE100 Issue 9 analyzer, verifier, lookup, and chunker.

Designed to minimize LLM token usage by running deterministic dictionary lookups
and structural rule checks locally before and after LLM rewriting.
Zero external dependencies (Python 3.9+ stdlib only).
"""

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple

REPO_ROOT = Path(__file__).resolve().parent.parent
DICT_PATH = REPO_ROOT / "data" / "ste100_dict.json"

# Rule 4.2: Contractions
CONTRACTION_RE = re.compile(
    r"\b(?:don't|doesn't|didn't|won't|wouldn't|can't|couldn't|shouldn't|shan't|"
    r"isn't|aren't|wasn't|weren't|hasn't|haven't|hadn't|it's|that's|there's|"
    r"here's|you're|we're|they're|i'm|you've|we've|they've|you'll|we'll|they'll|"
    r"let's|what's|who's|mustn't)\b",
    re.IGNORECASE,
)

# GR-6: Latin abbreviations
LATIN_ABBR_RE = re.compile(r"\b(?:e\.g\.|i\.e\.|etc\.|vs\.|cf\.|viz\.|et al\.)", re.IGNORECASE)

# GR-7: Gender-specific pronouns
GENDER_PRONOUN_RE = re.compile(
    r"\b(?:he|she|him|her|his|hers|himself|herself)\b", re.IGNORECASE
)

# Rules 3.2, 3.4, 3.6: Forbidden modals & complex auxiliary verb constructions
COMPLEX_VERB_RE = re.compile(
    r"\b(?:shall|should|may|might|would|could|ought\s+to|have\s+to|has\s+to|had\s+to|"
    r"need\s+to|needs\s+to|needed\s+to|has\s+been|have\s+been|had\s+been|"
    r"is\s+being|are\s+being|was\s+being|were\s+being|will\s+be\s+\w+ed|"
    r"will\s+have|would\s+have|could\s+have|should\s+have|must\s+have)\b",
    re.IGNORECASE,
)

# Common approved words ending in -ing (not verb participles)
ALLOWED_ING_WORDS = {
    "during", "something", "nothing", "everything", "anything", "thing", "things",
    "ring", "rings", "o-ring", "o-rings", "spring", "springs", "string", "wing",
    "wings", "bearing", "bearings", "housing", "housings", "wiring", "coating",
    "sealing", "lining", "tubing", "piping", "ceiling", "building", "morning",
    "evening", "warning", "warnings", "caution", "opening", "openings", "closing",
    "coupling", "couplings", "fitting", "fittings", "bushing", "bushings",
    "packing", "backing", "spacing", "timing", "rating", "setting", "settings",
    "reading", "readings", "marking", "markings", "grounding", "bonding",
    "shielding", "insulating", "lubricating", "cleaning", "cooling", "heating",
    "lighting", "landing", "steering", "braking", "remaining", "following",
}

# Number + unit of measurement (Rule 8.6.2: counts as 1 word)
NUM_UNIT_RE = re.compile(
    r"\b\d+(?:[.,]\d+)?\s*(?:mm|cm|m|km|in|ft|yd|mi|mg|g|kg|lb|oz|ml|l|L|"
    r"kPa|MPa|Pa|bar|psi|Nm|N·m|N|kN|W|kW|MW|mW|V|kV|mV|A|mA|Hz|kHz|MHz|GHz|"
    r"ohm|Ω|°C|°F|K|%|rpm|knots|s|ms|min|h|hr|hrs|deg)\b"
)

# Parenthetical expression (Rule 8.5: counts as 1 word)
PAREN_RE = re.compile(r"\([^()]*\)")

WORD_TOKEN_RE = re.compile(r"[A-Za-z][A-Za-z0-9'\-]*")


class STEDictionary:
    def __init__(self, path: Path = DICT_PATH):
        if not path.exists():
            raise FileNotFoundError(
                f"Dictionary index not found at {path}. Run scripts/build_dict.py first."
            )
        raw = json.loads(path.read_text(encoding="utf-8"))
        self.standard = raw.get("standard", "ASD-STE100 Issue 9")
        self.approved_by_lemma: Dict[str, List[dict]] = {}
        self.unapproved_by_lemma: Dict[str, List[dict]] = {}
        self.inflections: Dict[str, List[str]] = raw.get("inflections", {})
        self.approved_verbs: Set[str] = set(raw.get("approved_verbs", []))
        self.multiword_unapproved: List[Tuple[str, re.Pattern, List[dict]]] = []

        for e in raw.get("approved", []):
            self.approved_by_lemma.setdefault(e["lemma"], []).append(e)
        for e in raw.get("unapproved", []):
            self.unapproved_by_lemma.setdefault(e["lemma"], []).append(e)

        # Build multi-word unapproved phrase patterns
        seen_phrases: Set[str] = set()
        for lemma, entries in self.unapproved_by_lemma.items():
            # Handle entries like "case (in case of)" -> extract phrase inside parens or spaces
            phrases = []
            m = re.search(r"\(([^)]+)\)", lemma)
            if m:
                inner = m.group(1).strip()
                if " " in inner:
                    phrases.append(inner)
                else:
                    base = re.sub(r"\s*\([^)]+\)", "", lemma).strip()
                    if base:
                        phrases.append(f"{base} {inner}")
            elif " " in lemma:
                phrases.append(lemma)
            for p in phrases:
                if p not in seen_phrases and len(p) > 2:
                    seen_phrases.add(p)
                    pat = re.compile(r"\b" + re.escape(p) + r"\b", re.IGNORECASE)
                    self.multiword_unapproved.append((p, pat, entries))

    def lookup_word(self, word: str) -> Tuple[List[dict], List[dict]]:
        """Return (approved_entries, unapproved_entries) for a word or inflected form."""
        w = word.lower().strip()
        app = list(self.approved_by_lemma.get(w, []))
        unapp = list(self.unapproved_by_lemma.get(w, []))

        # Check inflections for approved forms
        if not app and w in self.inflections:
            for lemma in self.inflections[w]:
                for e in self.approved_by_lemma.get(lemma, []):
                    if e not in app:
                        app.append(e)

        # Check simple inflections for unapproved words (e.g., ensures -> ensure, rotating -> rotate)
        if not unapp and not app:
            for stem in self._candidate_stems(w):
                if stem in self.unapproved_by_lemma:
                    for e in self.unapproved_by_lemma[stem]:
                        if e not in unapp:
                            unapp.append(e)
                    break
        return app, unapp

    @staticmethod
    def _candidate_stems(w: str) -> List[str]:
        stems: List[str] = []
        if len(w) <= 3:
            return stems
        if w.endswith("ies") and len(w) > 4:
            stems.append(w[:-3] + "y")
        if w.endswith("es") and len(w) > 4:
            stems.append(w[:-2])
            stems.append(w[:-1])
        if w.endswith("s") and not w.endswith("ss"):
            stems.append(w[:-1])
        if w.endswith("ed") and len(w) > 4:
            stems.append(w[:-2])
            stems.append(w[:-1])
            if w.endswith("ied"):
                stems.append(w[:-3] + "y")
            if len(w) > 5 and w[-3] == w[-4]:
                stems.append(w[:-3])
        if w.endswith("ing") and len(w) > 5:
            stems.append(w[:-3])
            stems.append(w[:-3] + "e")
            if len(w) > 6 and w[-4] == w[-5]:
                stems.append(w[:-4])
        if w.endswith("ly") and len(w) > 4:
            stems.append(w[:-2])
            if w.endswith("ily"):
                stems.append(w[:-3] + "y")
        return stems


def count_ste_words(sentence: str) -> int:
    """Count words according to ASD-STE100 Rules 8.5, 8.6, and 8.7."""
    s = sentence.strip()
    if not s:
        return 0
    # Strip markdown list markers / numbering at start (e.g., "1. ", "- ", "* ")
    s = re.sub(r"^\s*(?:[-*•]|\d+[.)]|[a-zA-Z][.)])\s+", "", s)
    # Rule 8.5: parenthetical text counts as 1 word
    s = PAREN_RE.sub(" PAREN_UNIT ", s)
    # Rule 8.6.2: number + unit counts as 1 word
    s = NUM_UNIT_RE.sub(" NUM_UNIT ", s)
    # Rule 8.7: hyphenated words stay single tokens (split on whitespace, strip outer punct)
    tokens = [t.strip(".,;:!?\"'“”‘’[]{}<>") for t in s.split()]
    tokens = [t for t in tokens if t and any(ch.isalnum() for ch in t)]
    return len(tokens)


def split_paragraphs_and_sentences(text: str) -> List[List[str]]:
    """Split text into paragraphs and sentences, honoring Rule 8.4 (colon before list)."""
    raw_paras = re.split(r"\n\s*\n", text.strip())
    result: List[List[str]] = []
    for para in raw_paras:
        lines = [ln.strip() for ln in para.splitlines() if ln.strip()]
        if not lines:
            continue
        # Skip pure markdown headings from sentence-length checks
        if len(lines) == 1 and lines[0].startswith("#"):
            continue
        sentences: List[str] = []
        buf: List[str] = []
        for ln in lines:
            # Vertical list item or line ending in colon (Rule 8.4)
            is_list_item = bool(re.match(r"^(?:[-*•]|\d+[.)]|[a-zA-Z][.)])\s+", ln))
            if is_list_item:
                if buf:
                    sentences.extend(_split_sentences_in_block(" ".join(buf)))
                    buf = []
                sentences.extend(_split_sentences_in_block(ln))
            elif ln.endswith(":"):
                buf.append(ln)
                sentences.extend(_split_sentences_in_block(" ".join(buf)))
                buf = []
            else:
                buf.append(ln)
        if buf:
            sentences.extend(_split_sentences_in_block(" ".join(buf)))
        if sentences:
            result.append(sentences)
    return result


def _split_sentences_in_block(block: str) -> List[str]:
    # Protect common abbreviations and decimals from sentence splitting
    protected = re.sub(r"\b(e\.g|i\.e|etc|vs|cf|Fig|No|Rev|Dr|Mr|Ms)\.", r"\1<DOT>", block)
    protected = re.sub(r"(\d)\.(\d)", r"\1<DOT>\2", protected)
    parts = re.split(r"(?<=[.!?])\s+", protected.strip())
    return [p.replace("<DOT>", ".").strip() for p in parts if p.strip()]


def load_glossary(glossary_path: Optional[str], inline_tn: Optional[str]) -> Set[str]:
    terms: Set[str] = set()
    if glossary_path:
        p = Path(glossary_path)
        if p.exists():
            for line in p.read_text(encoding="utf-8").splitlines():
                line = line.split("#", 1)[0].strip()
                if line:
                    terms.add(line.lower())
                    for tok in WORD_TOKEN_RE.findall(line):
                        terms.add(tok.lower())
    if inline_tn:
        for item in inline_tn.split(","):
            item = item.strip()
            if item:
                terms.add(item.lower())
                for tok in WORD_TOKEN_RE.findall(item):
                    terms.add(tok.lower())
    return terms


def analyze_text(
    text: str,
    ste_dict: STEDictionary,
    mode: str = "procedural",
    glossary: Optional[Set[str]] = None,
    include_examples: bool = False,
) -> dict:
    max_words = 20 if mode == "procedural" else 25
    glossary = glossary or set()
    paragraphs = split_paragraphs_and_sentences(text)

    structural_issues: List[dict] = []
    unapproved_found: Dict[str, List[dict]] = {}
    dual_traps: Dict[str, dict] = {}
    unknown_words: Set[str] = set()
    ing_flags: Set[str] = set()
    phrase_hits: Dict[str, List[dict]] = {}

    total_sentences = 0
    for p_idx, sents in enumerate(paragraphs, 1):
        if len(sents) > 6:
            structural_issues.append(
                {
                    "rule": "6.6",
                    "loc": f"P{p_idx}",
                    "msg": f"Paragraph has {len(sents)} sentences (max 6).",
                }
            )
        for s_idx, sent in enumerate(sents, 1):
            total_sentences += 1
            loc = f"P{p_idx}.S{s_idx}"
            wc = count_ste_words(sent)
            if wc > max_words:
                rule_id = "5.1" if mode == "procedural" else "6.3"
                structural_issues.append(
                    {
                        "rule": rule_id,
                        "loc": loc,
                        "msg": f"{wc} words (max {max_words} in {mode}): \"{sent[:90]}{'...' if len(sent) > 90 else ''}\"",
                    }
                )
            if ";" in sent:
                structural_issues.append(
                    {"rule": "8.1", "loc": loc, "msg": "Semicolon (;) is not permitted."}
                )
            for m in CONTRACTION_RE.finditer(sent):
                structural_issues.append(
                    {"rule": "4.2", "loc": loc, "msg": f"Contraction '{m.group(0)}' not permitted."}
                )
            for m in LATIN_ABBR_RE.finditer(sent):
                structural_issues.append(
                    {"rule": "GR-6", "loc": loc, "msg": f"Latin abbreviation '{m.group(0)}' — use English."}
                )
            for m in GENDER_PRONOUN_RE.finditer(sent):
                structural_issues.append(
                    {"rule": "GR-7", "loc": loc, "msg": f"Gender-specific pronoun '{m.group(0)}' not permitted."}
                )
            for m in COMPLEX_VERB_RE.finditer(sent):
                structural_issues.append(
                    {
                        "rule": "3.2/3.4",
                        "loc": loc,
                        "msg": f"Non-STE modal/auxiliary '{m.group(0)}'.",
                    }
                )

    # Multi-word unapproved phrases
    for phrase, pat, entries in ste_dict.multiword_unapproved:
        if pat.search(text):
            phrase_hits[phrase] = entries

    # Word-level scan
    seen_tokens: Set[str] = set()
    for m in WORD_TOKEN_RE.finditer(text):
        raw_tok = m.group(0)
        low = raw_tok.lower().strip("'")
        if not low or low in seen_tokens:
            continue
        seen_tokens.add(low)

        # Skip pure acronyms/codes/part numbers (ALL CAPS with >=2 chars or digits, e.g. USB, MFMU, TS9867)
        if any(ch.isdigit() for ch in raw_tok) or (raw_tok.isupper() and len(raw_tok) >= 2 and low not in ste_dict.approved_by_lemma and low not in ste_dict.unapproved_by_lemma):
            continue
        if low in glossary:
            continue

        # Handle possessive 's
        base_low = low[:-2] if low.endswith("'s") else low
        if base_low in glossary:
            continue

        app, unapp = ste_dict.lookup_word(base_low)

        # Check -ing rule (3.5)
        if base_low.endswith("ing") and len(base_low) > 4 and base_low not in ALLOWED_ING_WORDS:
            if not app:
                ing_flags.add(base_low)

        if unapp and not app:
            unapproved_found[base_low] = unapp
        elif app and unapp:
            # Word is approved in one POS/meaning but unapproved in another (e.g., check (n) vs check (v))
            dual_traps[base_low] = {"approved": app, "unapproved": unapp}
        elif app:
            # Check if approved entry has "For other meanings, use:" trap
            other_notes = []
            for e in app:
                for mn in e.get("meanings", []):
                    if "for other meanings" in mn.lower() or "do not use" in mn.lower():
                        other_notes.append(f"{e['word']} ({e['pos']}): {mn}")
            if other_notes:
                dual_traps[base_low] = {"approved": app, "unapproved": [], "notes": other_notes}
        else:
            # Not in dictionary -> candidate Technical Noun / Technical Verb or unlisted non-STE word
            if len(base_low) > 1:
                unknown_words.add(raw_tok)

    def summarize_unapproved(entries: List[dict]) -> dict:
        alts = []
        examples = []
        pos_list = []
        for e in entries:
            if e["pos"] not in pos_list:
                pos_list.append(e["pos"])
            for a in e.get("alternatives", []):
                if a not in alts:
                    alts.append(a)
            if include_examples and e.get("ste_examples"):
                examples.append(e["ste_examples"][0])
        res = {"pos": pos_list, "alternatives": alts[:6]}
        if include_examples and examples:
            res["ste_example"] = examples[0]
        return res

    return {
        "mode": mode,
        "max_words_per_sentence": max_words,
        "stats": {
            "paragraphs": len(paragraphs),
            "sentences": total_sentences,
            "structural_issues": len(structural_issues),
            "unapproved_words": len(unapproved_found),
            "unapproved_phrases": len(phrase_hits),
            "pos_meaning_traps": len(dual_traps),
            "ing_forms": len(ing_flags),
            "unknown_words": len(unknown_words),
        },
        "structural_issues": structural_issues,
        "unapproved_phrases": {k: summarize_unapproved(v) for k, v in sorted(phrase_hits.items())},
        "unapproved_words": {k: summarize_unapproved(v) for k, v in sorted(unapproved_found.items())},
        "pos_meaning_traps": {
            k: {
                "approved_pos": [f"{e['word']} ({e['pos']})" for e in v["approved"]],
                "unapproved_pos": [
                    f"{e['word']} ({e['pos']}) -> {', '.join(e.get('alternatives', [])[:3])}"
                    for e in v["unapproved"]
                ],
                "notes": v.get("notes", []),
            }
            for k, v in sorted(dual_traps.items())
        },
        "ing_forms": sorted(ing_flags),
        "unknown_words": sorted(unknown_words, key=str.lower),
    }


def format_compact_report(report: dict, verify_mode: bool = False) -> str:
    """Format analysis in an ultra-token-efficient plain-text layout for LLMs."""
    st = report["stats"]
    lines: List[str] = []
    header = "STE-VERIFY" if verify_mode else "STE-ANALYZE"
    lines.append(
        f"[{header}] mode={report['mode']} (max {report['max_words_per_sentence']}w/sent) "
        f"paras={st['paragraphs']} sents={st['sentences']} "
        f"issues={st['structural_issues']} unapproved={st['unapproved_words'] + st['unapproved_phrases']} "
        f"traps={st['pos_meaning_traps']} ing={st['ing_forms']} unknown={st['unknown_words']}"
    )

    if report["structural_issues"]:
        lines.append("\nSTRUCTURAL ISSUES:")
        for iss in report["structural_issues"]:
            lines.append(f"- [{iss['rule']}] {iss['loc']}: {iss['msg']}")

    if report["unapproved_phrases"]:
        lines.append("\nUNAPPROVED PHRASES -> STE ALTERNATIVES:")
        for phr, info in report["unapproved_phrases"].items():
            alts = " | ".join(info["alternatives"]) if info["alternatives"] else "Rewrite"
            lines.append(f"- {phr} ({'/'.join(info['pos'])}) -> {alts}")

    if report["unapproved_words"]:
        lines.append("\nUNAPPROVED WORDS -> STE ALTERNATIVES:")
        for w, info in report["unapproved_words"].items():
            alts = " | ".join(info["alternatives"]) if info["alternatives"] else "Rewrite"
            ex = f"  [ex: {info['ste_example']}]" if info.get("ste_example") else ""
            lines.append(f"- {w} ({'/'.join(info['pos'])}) -> {alts}{ex}")

    if report["pos_meaning_traps"]:
        lines.append("\nPOS / MEANING TRAPS (check usage):")
        for w, info in report["pos_meaning_traps"].items():
            parts = []
            if info["approved_pos"]:
                parts.append("OK: " + ", ".join(info["approved_pos"]))
            if info["unapproved_pos"]:
                parts.append("NO: " + "; ".join(info["unapproved_pos"]))
            if info["notes"]:
                parts.append("NOTE: " + "; ".join(info["notes"]))
            lines.append(f"- {w}: " + " | ".join(parts))

    if report["ing_forms"]:
        lines.append("\n-ING FORMS (Rule 3.5: only allowed as TN or TN modifier):")
        lines.append("- " + ", ".join(report["ing_forms"]))

    if report["unknown_words"]:
        lines.append("\nOUT-OF-DICTIONARY WORDS (keep only if valid TN [Rule 1.5] or TV [Rule 1.12]):")
        lines.append("- " + ", ".join(report["unknown_words"]))

    if (
        not report["structural_issues"]
        and not report["unapproved_words"]
        and not report["unapproved_phrases"]
    ):
        lines.append("\nRESULT: PASS (0 hard violations; verify POS traps and TN/TV words if listed).")
    elif verify_mode:
        lines.append("\nRESULT: FAIL (fix listed violations and re-run verify).")

    return "\n".join(lines)


def cmd_lookup(args: argparse.Namespace, ste_dict: STEDictionary) -> int:
    for word in args.words:
        app, unapp = ste_dict.lookup_word(word)
        print(f"=== {word} ===")
        if not app and not unapp:
            print("  Not in STE dictionary (valid only as Technical Noun [Rule 1.5] or Technical Verb [Rule 1.12]).")
            continue
        for e in app:
            forms = f" | forms: {', '.join(e['forms'])}" if len(e.get("forms", [])) > 1 else ""
            no_other = " [no other forms]" if e.get("no_other_forms") else ""
            print(f"  APPROVED: {e['word']} ({e['pos']}){forms}{no_other}")
            for m in e.get("meanings", []):
                print(f"    meaning: {m}")
            if args.examples:
                for ex in e.get("ste_examples", [])[:2]:
                    print(f"    STE: {ex}")
        for e in unapp:
            alts = " | ".join(e.get("alternatives", []))
            print(f"  UNAPPROVED: {e['word']} ({e['pos']}) -> {alts}")
            if args.examples:
                for ex in e.get("ste_examples", [])[:2]:
                    print(f"    STE: {ex}")
                for ex in e.get("non_ste_examples", [])[:1]:
                    print(f"    Non-STE: {ex}")
    return 0


def read_input_text(args: argparse.Namespace) -> str:
    if getattr(args, "text", None):
        return args.text
    if getattr(args, "file", None):
        return Path(args.file).read_text(encoding="utf-8")
    return sys.stdin.read()


def cmd_analyze(args: argparse.Namespace, ste_dict: STEDictionary) -> int:
    text = read_input_text(args)
    glossary = load_glossary(args.glossary, args.tn)
    report = analyze_text(text, ste_dict, mode=args.mode, glossary=glossary, include_examples=args.examples)
    if args.json:
        print(json.dumps(report, indent=2, ensure_ascii=False))
    else:
        print(format_compact_report(report, verify_mode=False))
    return 0


def cmd_verify(args: argparse.Namespace, ste_dict: STEDictionary) -> int:
    text = read_input_text(args)
    glossary = load_glossary(args.glossary, args.tn)
    report = analyze_text(text, ste_dict, mode=args.mode, glossary=glossary, include_examples=False)
    if args.json:
        print(json.dumps(report, indent=2, ensure_ascii=False))
    else:
        print(format_compact_report(report, verify_mode=True))
    hard_errors = (
        report["stats"]["structural_issues"]
        + report["stats"]["unapproved_words"]
        + report["stats"]["unapproved_phrases"]
    )
    return 0 if hard_errors == 0 else 1


def cmd_chunk(args: argparse.Namespace, ste_dict: STEDictionary) -> int:
    """Split a long document into token-efficient chunks with per-chunk delta analysis."""
    text = read_input_text(args)
    glossary = load_glossary(args.glossary, args.tn)
    max_chunk_words = args.max_words
    paras = [p.strip() for p in re.split(r"\n\s*\n", text.strip()) if p.strip()]

    chunks: List[str] = []
    cur: List[str] = []
    cur_words = 0
    for p in paras:
        pw = len(p.split())
        if cur and (p.startswith("#") or cur_words + pw > max_chunk_words):
            chunks.append("\n\n".join(cur))
            cur = [p]
            cur_words = pw
        else:
            cur.append(p)
            cur_words += pw
    if cur:
        chunks.append("\n\n".join(cur))

    print(f"[STE-CHUNK] total_chunks={len(chunks)} mode={args.mode} max_chunk_words={max_chunk_words}")
    for i, ch in enumerate(chunks, 1):
        rep = analyze_text(ch, ste_dict, mode=args.mode, glossary=glossary, include_examples=False)
        print(f"\n--- CHUNK {i}/{len(chunks)} ({len(ch.split())} words) ---")
        print(format_compact_report(rep, verify_mode=False))
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Token-efficient ASD-STE100 Issue 9 analyzer, verifier, and dictionary tool."
    )
    sub = parser.add_subparsers(dest="cmd", required=True)

    for name, fn in [("analyze", cmd_analyze), ("verify", cmd_verify)]:
        p = sub.add_parser(name, help=f"{name.capitalize()} English text against ASD-STE100 Issue 9.")
        p.add_argument("--text", help="Inline text to process.")
        p.add_argument("--file", help="Path to input text/markdown file (defaults to stdin).")
        p.add_argument("--mode", choices=["procedural", "descriptive"], default="procedural")
        p.add_argument("--glossary", help="Path to newline-separated approved Technical Nouns/Verbs.")
        p.add_argument("--tn", help="Comma-separated approved Technical Nouns/Verbs.")
        p.add_argument("--examples", action="store_true", help="Include STE examples in output.")
        p.add_argument("--json", action="store_true", help="Output JSON.")
        p.set_defaults(func=fn)

    pl = sub.add_parser("lookup", help="Look up words in the ASD-STE100 Issue 9 dictionary.")
    pl.add_argument("words", nargs="+", help="Words to look up.")
    pl.add_argument("--examples", action="store_true", help="Show STE / Non-STE examples.")
    pl.set_defaults(func=cmd_lookup)

    pc = sub.add_parser("chunk", help="Split a long document into token-efficient chunks with STE analysis.")
    pc.add_argument("--file", help="Path to input file (defaults to stdin).")
    pc.add_argument("--text", help="Inline text.")
    pc.add_argument("--mode", choices=["procedural", "descriptive"], default="procedural")
    pc.add_argument("--max-words", type=int, default=350, help="Target max words per chunk.")
    pc.add_argument("--glossary", help="Path to approved Technical Nouns/Verbs file.")
    pc.add_argument("--tn", help="Comma-separated approved Technical Nouns/Verbs.")
    pc.set_defaults(func=cmd_chunk)

    args = parser.parse_args()
    ste_dict = STEDictionary()
    return args.func(args, ste_dict)


if __name__ == "__main__":
    raise SystemExit(main())
