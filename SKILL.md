---
name: paredoc
description: >-
  Translate, rewrite, and verify English technical docs against ASD-STE100
  Issue 9 (Simplified Technical English, January 2025) using a local,
  zero-dependency dictionary analyzer and delta verifier that minimizes LLM
  token usage. Use when the user asks to convert text to Simplified Technical
  English (STE), rewrite procedures/manuals/descriptions per ASD-STE100, or
  check text for STE compliance.
---

# paredoc — Simplified Technical English (ASD-STE100 Issue 9) Tool

Translate and verify English against **ASD-STE100 Issue 9 (January 2025)** with minimal token usage.

> **Token-Efficiency Rule**: NEVER read `references/ASD-STE100_ISSUE9.md` (640 KB) or `src/paredoc/paredoc_dict.json` (689 KB) into context. Always run `<skill-dir>/src/paredoc/paredoc.py` (works from any cwd; `install.sh` symlinks resolve cleanly).

## Workflow

Choose text mode first:
- **`procedural`** (default): instructions, steps, procedures (max **20 w/sentence**).
- **`descriptive`**: descriptions, theory, notes, overviews (max **25 w/sentence**).

### Step 1 — Pre-Analyze Locally

Set `PAREDOC="<skill-dir>/src/paredoc/paredoc.py"` (absolute path to this skill's directory).

```bash
python3 "$PAREDOC" analyze --mode procedural --text "<input>"
python3 "$PAREDOC" analyze --mode descriptive --file doc.md --glossary project_tn.txt
# Long docs (>400w): shared header + per-chunk line-ranged deltas (~1.0x input, ~0.75x --compact)
python3 "$PAREDOC" chunk --mode procedural --file manual.md --max-words 350
```

Flags (`analyze`, `verify`, and `chunk`):
- `--tn "A,B"` / `--glossary file`: approved Technical Nouns/Verbs.
- `--ui`: GUI/modal line-delimited strings (prevents fake 6.3/6.6 merges; keeps real sentence errors).
- `--compact`: hard violations only — lowest tokens for batch/repeated runs.
- `--verbose`: full explanatory headers and empty JSON fields.
- `--json` / `--examples`: compact JSON / official STE examples (supported on `chunk` too).

### Step 2 — Rewrite Using Delta Report + Core Rules

Apply:
1. Every substitution in `UNAPPROVED WORDS` / `UNAPPROVED PHRASES`.
2. Approved POS/meaning for every `POS / MEANING TRAPS` item (e.g., `CHECK`, `DAMAGE`, `TEST` are noun-only).
3. Keep `OUT-OF-DICTIONARY` words (`TN/TV` in `chunk`) **only** if valid **Technical Nouns** (Rule 1.5, 22 categories) or **Technical Verbs** (Rule 1.12, 4 categories); otherwise replace with STE words.
4. Core rules below (edge cases: [references/rules-summary.md](./references/rules-summary.md) or `python3 "$PAREDOC" lookup <word> --examples`).

### Step 3 — Verify Locally (1-Pass Fix Loop)

```bash
python3 "$PAREDOC" verify --mode procedural --text "<translated STE>"
```

Use the same `--ui` / `--glossary` / `--tn` / `--compact` flags as Step 1.
- Exit `0` (`RESULT: PASS`): double-check remaining POS traps and TN/TV words, then deliver.
- Exit `1` (`RESULT: FAIL`): fix only flagged lines and re-run `verify` once.

## Core ASD-STE100 Issue 9 Rules

- **Words (Sec 1)**: Dictionary words only (exact POS, meaning, listed forms), valid TNs (1.5; never verbs, 1.7), valid TVs (1.12; never nouns, 1.13). American spelling (1.14). Consistent terms (1.11, 9.4).
- **Multi-word Nouns (Sec 2)**: Max **3 words** (2.1); break longer clusters with prepositions (`of`, `on`, `in`, `for`). Official TNs >3w: full form once, then shorter form/approved abbr (2.2).
- **Verbs (Sec 3)**: **6 forms** only: infinitive, imperative, simple present/past/future (`will` + infinitive), past participle **as adjective only** (3.1–3.3). No complex auxiliaries (`shall`, `should`, `may`, `would`, `could`, `have to`, `has been`, `is being` — 3.4). No `-ing` verbs (3.5: TN/TN modifier only). **Active voice** (3.6; passive in descriptive only if agent unknown). Action verbs, not nominalizations (3.7: `Measure the length`, not `Take a measurement of the length`).
- **Sentences (Sec 4)**: Short, clear; no omissions or contractions (4.2). Vertical lists for complex items (4.3). Articles (`the`, `a`, `an`) or demonstratives (`this`, `these`) before nouns (4.5).
- **Procedural (Sec 5)**: Max **20 w/sentence** (5.1). One instruction/sentence unless simultaneous (5.2). **Imperative mood** (5.3; `must` only for safety/critical). **Condition first**, comma, command (5.4: `When the surface is dry, apply the primer.`). Notes = info only, no instructions (5.5).
- **Descriptive (Sec 6)**: Max **25 w/sentence** (6.3). One topic/paragraph (6.5). Max **6 sentences/paragraph** (6.6).
- **Safety (Sec 7)**: `WARNING` = injury/death, `CAUTION` = damage (7.1). Command/condition first (7.2), then risk/result (7.3).
- **Punctuation & Count (Sec 8)**: **No semicolons `;`** (8.1). Hyphenate directly related words (8.2). Count: colon before list ends sentence (8.4); `(...)` = 1w (8.5); number + unit (`5 V`, `800 kPa`) = 1w (8.6.2); hyphenated word = 1w (8.7).
- **Practices & GRs (Sec 9)**: Restructure freely (9.1). No phrasal verbs (9.3). Keep `that` after verbs like `make sure that` (GR-1). Avoid ambiguous `with`/`this`/pronouns (GR-2..4). No Latin abbrs (`e.g.`, `i.e.`, `etc.` — GR-6). Gender-neutral only, no `he`/`she` (GR-7).

## Resources

- Rules summary: [references/rules-summary.md](./references/rules-summary.md)
- Lookup: `python3 "$PAREDOC" lookup <w1> <w2> --examples`
- Rebuild JSON from `references/ASD-STE100_ISSUE9.md`: `python3 <skill-dir>/src/paredoc/build_dict.py`
- Source archive: `references/ASD-STE100_ISSUE9.md` and `references/ASD-STE100_ISSUE9.pdf`
