---
name: paredoc
description: >-
  Independent BYO-spec authoring aid to draft, check, and verify English
  technical docs against ASD-STE100 Issue 9 (Simplified Technical English,
  January 2025) using a local, zero-dependency dictionary analyzer and delta
  verifier that minimizes LLM token usage. Use when the user asks to draft or
  check technical text for Simplified Technical English (STE) compliance.
license: PolyForm-Noncommercial-1.0.0
compatibility: >-
  Python 3.10+ (thin launchers Python 3.9+). Zero third-party dependencies.
  Requires a user-supplied local ASD-STE100 Issue 9 copy (BYO-spec).
  Works on macOS, Linux, and Windows.
metadata:
  author: Viktar Hryhoryeu
  version: "1.0.0"
  homepage: https://paredoc.jackdojade.top
  repository: https://github.com/jackdojade/paredoc
---

# paredoc — BYO-Spec Simplified Technical English (ASD-STE100 Issue 9) Authoring Aid

Draft and check English technical documentation against **ASD-STE100 Issue 9 (January 2025)** locally with minimal token usage.

> **Disclaimer & Confidentiality**: `paredoc` is an independent authoring aid and is **not** endorsed, certified, or authorized by ASD or STEMG. `ASD-STE100` and `Simplified Technical English` are European Union registered trademarks of ASD. The local `paredoc` CLI runs 100% offline, but any LLM rewriting sends text to your chosen model runtime — use a local/in-house model for proprietary or safety-critical documentation. Final STE compliance and technical accuracy remain the responsibility of a human author.

> **Token-Efficiency Rule**: NEVER read `paredoc_dict.json` (~689 KB) into context. Always run the `paredoc` CLI (or `python3 <skill-dir>/src/paredoc/cli.py` from a source checkout; `install.py` symlinks resolve cleanly).

## Step 0 — Ensure Local BYO-Spec Dictionary Is Ready

`paredoc` does **not** redistribute the ASD-STE100 specification or dictionary. Check status first:

```bash
paredoc init --status
```

If no local dictionary is found:
1. Request a free official PDF copy of ASD-STE100 Issue 9 from ASD/STEMG: https://www.asd-ste100.org/STE_downloads.html#article02-2l
2. Build your local index (`~/.local/share/paredoc/paredoc_dict.json`, or `%LOCALAPPDATA%\paredoc\paredoc_dict.json` on Windows; override via `--output`, `--dict`, or `PAREDOC_DICT`):
   - **Recommended (100% offline, highest table fidelity via `/reapmd`)**:
     ```bash
     reapmd export --input ASD-STE100_ISSUE9.pdf
     paredoc init --from-md ASD-STE100_ISSUE9.md
     # Or in one step when reapmd is on PATH:
     paredoc init --from-pdf ASD-STE100_ISSUE9.pdf
     ```
   - **Generic alternative (no `reapmd` required)**:
     ```bash
     pip install pdfplumber   # or pymupdf
     paredoc init --from-pdf ASD-STE100_ISSUE9.pdf --generic
     # Or convert the PDF to Markdown tables with any tool (Docling, Marker, Pandoc, etc.):
     paredoc init --from-md <converted.md>
     ```

## Workflow

Choose text mode first:
- **`procedural`** (default): instructions, steps, procedures (max **20 w/sentence**).
- **`descriptive`**: descriptions, theory, notes, overviews (max **25 w/sentence**).

### Step 1 — Pre-Analyze Locally

Use the installed `paredoc` command when available, or set `PAREDOC="python3 <skill-dir>/src/paredoc/cli.py"`.

```bash
paredoc analyze --mode procedural --text "<input>"
paredoc analyze --mode descriptive --file doc.md --glossary project_tn.txt
# Long docs (>400w): shared header + per-chunk line-ranged deltas (~1.0x input, ~0.75x --compact)
paredoc chunk --mode procedural --file manual.md --max-words 350
```

Flags (`analyze`, `verify`, and `chunk`):
- `--tn "A,B"` / `--glossary file`: approved Technical Nouns/Verbs.
- `--dict path`: override local BYO-spec dictionary path (default: `PAREDOC_DICT` or user data dir).
- `--ui`: GUI/modal line-delimited strings (prevents fake 6.3/6.6 merges; keeps real sentence errors).
- `--compact`: hard violations only — lowest tokens (in default mode still surfaces review-item counts).
- `--auto`: automated/unattended output (omits human-review invitations; matches CI/script mode). Default mode invites human review.
- `--verbose`: full explanatory headers and empty JSON fields.
- `--json` / `--examples`: compact JSON / STE examples from your local BYO-spec index (supported on `chunk` too).

### Step 2 — Draft Rewrite Using Delta Report + Core Rules

Apply:
1. Every substitution in `UNAPPROVED WORDS` / `UNAPPROVED PHRASES`.
2. Approved POS/meaning for every `POS / MEANING TRAPS` item (e.g., `CHECK`, `DAMAGE`, `TEST` are noun-only).
3. Keep `OUT-OF-DICTIONARY` words (`TN/TV` in `chunk`) **only** if valid **Technical Nouns** (Rule 1.5, 22 categories) or **Technical Verbs** (Rule 1.12, 4 categories); otherwise replace with STE words.
4. Core rules below (edge cases: [references/rules-summary.md](./references/rules-summary.md) or `paredoc lookup <word> --examples`).

### Step 3 — Verify Locally & Invite Human Review

```bash
# Default (invites human review):
paredoc verify --mode procedural --text "<draft STE>"
# Automated / unattended script mode (omits human-review invitation):
paredoc verify --mode procedural --auto --text "<draft STE>"
```

Use the same `--ui` / `--glossary` / `--tn` / `--compact` flags as Step 1.
- Exit `1` (`RESULT: FAIL`): fix only flagged lines and re-run `verify` once.
- Exit `0` (`RESULT: PASS`): deliver the result as an **STE-assisted draft for human review** (unless the user explicitly requested automated `--auto` batch output), and explicitly note:
  1. Any remaining `POS / MEANING TRAPS` or uncheckable semantic/structure rules (topic sentences, one-instruction-per-sentence clarity, factual accuracy).
  2. Any assumed `TN`/`TV` words not supplied in `--glossary` / `--tn`.
  3. Any safety instructions (`WARNING` / `CAUTION`) or numeric limits requiring mandatory human engineering review.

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

## Related Documents

Required Notice: Copyright 2027 Viktar Hryhoryeu

- [Writing Rules Summary](./references/rules-summary.md)
- [Deployment Guide](./references/deployment.md)
- [LICENSE](./LICENSE) and [NOTICE](./NOTICE)
- [CONTRIBUTING.md](./CONTRIBUTING.md)
