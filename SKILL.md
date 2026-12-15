---
name: asd-ste100
description: >-
  Translate, rewrite, or audit English technical documentation to comply with
  ASD-STE100 Issue 9 (Simplified Technical English, January 2025) using a
  token-efficient local dictionary analyzer and compliance verifier. Use when
  the user asks to convert text to Simplified Technical English (STE), rewrite
  procedures/manuals/descriptions per ASD-STE100, or check text for STE
  compliance.
---

# ASD-STE100 Issue 9 — Simplified Technical English Translator

Translate and verify technical English against **ASD-STE100 Issue 9 (January 2025)** with minimal token usage.

> **Token-Efficiency Rule**: NEVER read `source/ASD-STE100_ISSUE9.md` (624 KB) or `data/ste100_dict.json` (693 KB) wholesale into context. Always run `scripts/ste_tool.py` locally so only the exact dictionary entries and rule violations for the current text enter context.

## Token-Efficient Translation Workflow

Determine the text mode first:
- **`procedural`** (default): instructions, work steps, maintenance procedures, installation guides (max **20 words/sentence**).
- **`descriptive`**: system descriptions, theory of operation, notes, overviews (max **25 words/sentence**).

### Step 1 — Local Pre-Analysis (Zero LLM Tokens for Dictionary Lookup)

Run the analyzer from this skill's directory (pass `--tn` or `--glossary` if the user gave project-specific Technical Nouns/Verbs):

```bash
python3 scripts/ste_tool.py analyze --mode procedural --text "<input text>"
# Or from a file:
python3 scripts/ste_tool.py analyze --mode descriptive --file path/to/doc.md --glossary project_tn.txt
```

For long documents (> 400 words), split into consistent chunks first:

```bash
python3 scripts/ste_tool.py chunk --mode procedural --file path/to/manual.md --max-words 350
```

### Step 2 — Rewrite to STE Using Only the Delta Report + Core Rules

Rewrite the text applying:
1. Every substitution in `UNAPPROVED WORDS` / `UNAPPROVED PHRASES` from Step 1.
2. Correct part of speech and approved meaning for every item in `POS / MEANING TRAPS` (e.g., `CHECK` is noun-only, `DAMAGE` is noun-only, `TEST` is noun-only).
3. Keep `OUT-OF-DICTIONARY WORDS` **only** if they qualify as an approved **Technical Noun** (Rule 1.5, 22 categories) or **Technical Verb** (Rule 1.12, 4 categories); otherwise replace with STE words.
4. Apply the core writing rules below (for edge cases, consult [references/rules-summary.md](./references/rules-summary.md) or run `python3 scripts/ste_tool.py lookup <word> --examples`).

### Step 3 — Local Post-Verification (Tight 1-Pass Fix Loop)

Run `verify` on your translated STE output:

```bash
python3 scripts/ste_tool.py verify --mode procedural --text "<translated STE text>"
```

- Exit code `0` (`RESULT: PASS`): double-check any remaining POS traps and TN/TV words, then deliver the translated text.
- Exit code `1` (`RESULT: FAIL`): fix only the flagged lines and re-run `verify` once.

## Core ASD-STE100 Issue 9 Rules (Quick Reference)

- **Words (Sec 1)**: Use only STE dictionary words (exact approved POS, meaning, and listed verb/adj forms), valid Technical Nouns (Rule 1.5 — never as verbs, Rule 1.7), and valid Technical Verbs (Rule 1.12 — never as nouns, Rule 1.13). American English spelling (Rule 1.14). Keep terminology consistent (Rules 1.11, 9.4).
- **Multi-word Nouns (Sec 2)**: Max **3 words** (Rule 2.1). Break longer noun clusters with prepositions (`of`, `on`, `in`, `for`). Official TNs > 3 words: write in full once, then use a shorter form or approved abbreviation (Rule 2.2).
- **Verbs (Sec 3)**: Only **6 forms**: infinitive, imperative, simple present, simple past, simple future (`will` + infinitive), past participle **only as an adjective** (Rules 3.1–3.3). No complex auxiliaries (`shall`, `should`, `may`, `would`, `could`, `have to`, `has been`, `is being` — Rule 3.4). No `-ing` verbs (Rule 3.5: only as TN or TN modifier). **Active voice** (Rule 3.6; passive allowed in descriptive text only when agent is unknown). Use action verbs, not nominalizations (Rule 3.7: write `Measure the length`, not `Take a measurement of the length`).
- **Sentences (Sec 4)**: Short, clear, no omitted words or contractions (Rule 4.2). Use vertical lists for complex items (Rule 4.3). Use articles (`the`, `a`, `an`) or demonstratives (`this`, `these`) before nouns (Rule 4.5).
- **Procedural (Sec 5)**: Max **20 words/sentence** (Rule 5.1). **One instruction per sentence** unless simultaneous (Rule 5.2). **Imperative mood** (Rule 5.3; avoid `must` except safety/critical conditions). Put **condition first**, then comma, then command (Rule 5.4: `When the surface is dry, apply the primer.`). Notes give information only, never instructions (Rule 5.5).
- **Descriptive (Sec 6)**: Max **25 words/sentence** (Rule 6.3). One topic per paragraph (Rule 6.5). Max **6 sentences/paragraph** (Rule 6.6).
- **Safety (Sec 7)**: Identify risk level (`WARNING` = injury/death, `CAUTION` = equipment damage — Rule 7.1). Start with clear command/condition (Rule 7.2), then explain the risk/result (Rule 7.3).
- **Punctuation & Word Count (Sec 8)**: **No semicolons `;`** (Rule 8.1). Hyphenate directly related words (Rule 8.2). Word count: colon before list ends sentence (Rule 8.4); parenthetical `(...)` = 1 word (Rule 8.5); number + unit (`5 V`, `800 kPa`) = 1 word (Rule 8.6.2); hyphenated word = 1 word (Rule 8.7).
- **Practices & GRs (Sec 9)**: Restructure when word-for-word fails (Rule 9.1). No phrasal verbs (Rule 9.3). Keep `that` after verbs like `make sure that` (GR-1). Avoid ambiguous `with` / `this` / pronouns (GR-2..4). No Latin abbreviations (`e.g.`, `i.e.`, `etc.` — GR-6). Gender-neutral language only — no `he`/`she` (GR-7).

## Resources & Maintenance

- Compact rules reference: [references/rules-summary.md](./references/rules-summary.md)
- Dictionary lookup: `python3 scripts/ste_tool.py lookup <word1> <word2> --examples`
- Rebuild JSON index from `source/ASD-STE100_ISSUE9.md`: `python3 scripts/build_dict.py`
- Original specification archive: `source/ASD-STE100_ISSUE9.md` and `source/ASD-STE100_ISSUE9.pdf` (reference only when needed).
