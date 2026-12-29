<p>
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/jackdojade/paredoc/main/assets/logo-horizontal-transparent-light-text.svg" />
    <source media="(prefers-color-scheme: light)" srcset="https://raw.githubusercontent.com/jackdojade/paredoc/main/assets/logo-horizontal-transparent-dark-text.svg" />
    <img alt="paredoc logo" src="https://raw.githubusercontent.com/jackdojade/paredoc/main/assets/logo-horizontal-transparent-dark-text.svg" width="248" />
  </picture>
</p>

# paredoc

> Local BYO-spec authoring aid for drafting and checking ASD-STE100 Issue 9 prose — in a fraction of the tokens.

`paredoc` is an independent, zero-dependency Python CLI and agent skill for **Antigravity**, **Codex**, and **Claude Code** that checks English technical text locally against your own copy of **ASD-STE100 Issue 9 (January 2025)**, so LLMs focus only on flagged deltas while human writers remain in control.

## Disclaimer & Responsible AI Use

- **Non-Endorsement**: `paredoc` is an independent authoring aid. It is **not** endorsed, certified, validated, or authorized by ASD or the Simplified Technical English Maintenance Group (STEMG).
- **Trademarks**: `ASD-STE100` and `Simplified Technical English` are European Union registered trademarks owned by ASD.
- **Human Oversight**: Automated checkers and AI tools assist technical writers but do not replace STE-trained human review. By default, `paredoc` invites human review of meaning, POS traps, Technical Nouns/Verbs, safety statements, and uncheckable rules; pass `--auto` for unattended/CI script output.
- **Confidentiality**: The `paredoc` CLI runs 100% offline with zero network calls. When used as an agent skill with an external cloud LLM, input text is sent to your chosen model provider — use a local or in-house model for proprietary or safety-critical documentation.

## Why Token-Efficient?

The full ASD-STE100 Issue 9 specification is ~640 KB (~160k tokens). Instead of loading the dictionary or manual into an LLM prompt, `paredoc`:

1. Builds a local Part 2 dictionary index (`paredoc_dict.json`) on your machine from your own official ASD-STE100 Issue 9 copy (**Bring Your Own Spec** — no ASD copyrighted text is redistributed).
2. Runs deterministic local analysis (`paredoc analyze`) to check sentence word limits (Rules 5.1, 6.3, 8.4–8.7), paragraph limits (Rule 6.6), punctuation/contractions/Latin abbreviations/gendered pronouns/complex auxiliaries, and emits **only** the unapproved words and POS traps present in the input text.
3. Verifies drafted STE output locally (`paredoc verify`) with exit code `0` on 0 automated hard violations (inviting human review by default, or concise output with `--auto`) and exit code `1` on remaining hard violations.

## Installation

### PyPI

```bash
pip install paredoc
# or isolated CLI install with uv:
uv tool install paredoc
```

### Portable Source Archive (Scope A) & Local Skill Install

Download `paredoc-v0.1.0.zip` from [GitHub Releases](https://github.com/jackdojade/paredoc/releases) (or clone the repository) and install the skill into Antigravity (`~/.gemini/config/skills/` & `~/.agents/skills/`), Codex (`~/.codex/skills/`), and Claude Code (`~/.claude/skills/`):

```bash
python3 src/install.py
```

## BYO-Spec Setup (Required Once)

`paredoc` does **not** bundle the ASD-STE100 specification or dictionary. Build your local index once from your own official copy:

1. **Obtain the free official PDF** from ASD/STEMG: https://www.asd-ste100.org/STE_downloads.html#article02-2l
2. **Build your local index** (saved by default to `~/.local/share/paredoc/paredoc_dict.json` on macOS/Linux or `%LOCALAPPDATA%\paredoc\paredoc_dict.json` on Windows; override via `--output`, `--dict`, or `PAREDOC_DICT`):

   **Recommended (100% offline, highest table fidelity via [`reapmd`](https://github.com/jackdojade/reapmd) / `/reapmd` skill):**
   ```bash
   reapmd export --input ASD-STE100_ISSUE9.pdf
   paredoc init --from-md ASD-STE100_ISSUE9.md

   # Or in one step when `reapmd` is on PATH:
   paredoc init --from-pdf ASD-STE100_ISSUE9.pdf
   ```

   **Generic alternative (no `reapmd` required):**
   ```bash
   # Option A — generic Python PDF table extractor:
   pip install pdfplumber   # or pymupdf
   paredoc init --from-pdf ASD-STE100_ISSUE9.pdf --generic

   # Option B — any external PDF-to-Markdown converter (Docling, Marker, Pandoc, etc.):
   paredoc init --from-md /path/to/converted_ste100.md
   ```

3. **Verify setup:**
   ```bash
   paredoc init --status
   ```

## CLI Usage (Aligned with Agent Workflow)

Run `paredoc <command> [options]` (or `python3 <skill-dir>/src/paredoc/cli.py <command> [options]` for skill-only installs where `paredoc` is not on `PATH`).

### Step-by-Step Workflow Commands

```bash
# Step 0 — Check version & local BYO-spec dictionary status
paredoc --version
paredoc init --status

# Step 1 — Pre-analyze locally (reads --file, --text, or stdin)
paredoc analyze --mode procedural --file input.md --tn "PCB,MCU,regulator"
paredoc analyze --mode descriptive --file doc.md --glossary project_tn.txt
# Long docs (>400 words): shared header + per-chunk line-ranged deltas
paredoc chunk --mode descriptive --file manual.md --max-words 350

# Step 2 — Draft rewrite using the delta report (look up edge cases as needed)
paredoc lookup ensure rotate above check --examples

# Step 3 — Verify drafted output locally (use the same flags as Step 1)
paredoc verify --mode procedural --file output_ste.md --tn "PCB,MCU,regulator"
# Automated / unattended CI mode (omits human-review invitation lines):
paredoc verify --mode procedural --auto --compact --file output_ste.md --tn "PCB,MCU,regulator"
```

### Subcommands

| Command | Syntax | Purpose |
|---|---|---|
| `init` | `paredoc init (--from-pdf FILE \| --from-md FILE \| --status) [options]` | Build or verify your local BYO-spec dictionary index. |
| `analyze` | `paredoc analyze [options]` | Pre-analyze input text and emit a compact delta report (always exits `0` when dictionary is ready). |
| `verify` | `paredoc verify [options]` | Verify drafted text: exits `0` on 0 automated hard violations, `1` if hard violations remain. |
| `chunk` | `paredoc chunk [options]` | Split a long document (>400 words) into line-ranged chunks with one shared vocabulary header. |
| `lookup` | `paredoc lookup WORD [WORD ...] [--examples] [--dict PATH]` | Look up specific words (and optional STE/Non-STE examples) in your local dictionary. |

**Exit codes**: `0` = success / pass, `1` = hard violations remain (`verify`), `2` = local BYO-spec dictionary not found (run `paredoc init`).

### Options for `analyze`, `verify`, and `chunk`

| Option | Default | Description |
|---|---|---|
| `--file PATH` | `stdin` | Input text or Markdown file (reads from `stdin` if neither `--file` nor `--text` is given). |
| `--text STRING` | *(none)* | Inline text to check directly on the command line. |
| `--mode {procedural,descriptive}` | `procedural` | `procedural`: max 20 words/sentence; `descriptive`: max 25 words/sentence. |
| `--tn "A,B,..."` | *(none)* | Comma-separated approved Technical Nouns/Verbs (single or multi-word). |
| `--glossary PATH` | *(none)* | Path to a newline-separated file of approved Technical Nouns/Verbs (`#` comments allowed). |
| `--dict PATH` | `PAREDOC_DICT` or user data dir | Override path to local `paredoc_dict.json`. |
| `--max-words N` | `350` | **(`chunk` only)** Target maximum words per chunk. |
| `--ui` | `off` | GUI/modal mode: treat each line independently and ignore file paths, CLI flags, and extensions. |
| `--compact` | `off` | Emit hard violations only (still prints a 1-line `REVIEW ITEMS` count unless `--auto` is also set). |
| `--auto` | `off` | Automated/CI mode: omit human-review invitation lines and set `"review_mode":"auto"` in JSON. |
| `--json` | `off` | Emit compact JSON output (includes `"review_mode": "human_review" \| "auto"`). |
| `--examples` | `off` | Include STE/Non-STE examples from your local dictionary index. |
| `--verbose` | `off` | Include explanatory headers and empty JSON fields. |

### Options for `init`

| Option | Default | Description |
|---|---|---|
| `--from-pdf PATH` | *(none)* | Build index from your local official PDF (uses `reapmd` if on `PATH`, else generic fallback). |
| `--from-md PATH` | *(none)* | Build index from converted Markdown (`reapmd` or any Markdown table converter). |
| `--status` | `off` | Print the active dictionary path and entry counts without modifying files. |
| `--output PATH` | `~/.local/share/paredoc/paredoc_dict.json` (`%LOCALAPPDATA%\paredoc\paredoc_dict.json` on Windows) | Custom destination path for the built JSON index. |
| `--generic` | `off` | Skip `reapmd` and use generic Python PDF table extraction (`pdfplumber` or `pymupdf`). |
| `--keep-md PATH` | *(none)* | Save the intermediate Markdown file when converting via `--from-pdf`. |

### Review Mode vs. Automated Mode

| Mode | CLI Flag | Behavior |
|---|---|---|
| **Human-review (default)** | *(none)* | Appends a human-review invitation to `analyze`, `verify`, and `chunk` outputs. In `--compact` mode, still prints a 1-line `REVIEW ITEMS` count when POS traps, `-ing` forms, style notes, or unknown words exist. JSON output sets `"review_mode":"human_review"`. |
| **Automated / CI** | `--auto` | Runs concisely without human-review invitation lines (identical to unattended pipeline behavior; `--compact --auto` emits hard violations only). JSON output sets `"review_mode":"auto"`. |

> **Markdown & Code Exclusions**: `paredoc` automatically excludes URLs (bare `http(s)`/`www`/`mailto`, autolinks, Markdown links, nested image badges, and reference definitions) and code blocks (fenced ```` ``` ````/`~~~`, inline `` `code` ``, and HTML `<pre>`/`<code>`) from prose checks. For GitHub READMEs with raw HTML badge blocks (`<p><a><img>`, `&nbsp;`), standard Markdown badge links (`[![Label](img)](url)`) avoid stray HTML entity/tag warnings.

## End-to-End User Experience Examples

### 1. Step 0 — One-Time Local Dictionary Setup

```bash
paredoc init --from-pdf /path/to/your_local_spec.pdf
# Built BYO-spec dictionary via reapmd: ~/.local/share/paredoc/paredoc_dict.json (688.9 KB)
# (One-time PDF table extraction takes a few minutes; all subsequent checks run in milliseconds.)

paredoc init --status
```

### 2. User-Aided Review Workflow (Default Mode)

```text
User: Rewrite this README for clarity using /paredoc:
      https://raw.githubusercontent.com/pypi/.github/refs/heads/main/profile/README.md

Assistant:
  [Step 0: paredoc init --status -> local dictionary ready]
  [Step 1: paredoc analyze --mode descriptive --file README.md]
  Found long sentences, contractions ("you're", "there's"), passive voice
  ("are operated by"), unapproved verbs/adjectives ("serving", "advancing",
  "developed", "powers", "whether"), and raw HTML `&nbsp;` entities.

  [Step 2 & 3: drafts simplified Markdown rewrite, runs
   paredoc verify --mode descriptive --file README_draft.md -> fixes remaining
   flagged lines -> re-runs verify -> exit 0, human review required]

  Here is the draft for your review before finalizing:
  - Replaced contractions, passive voice, and long sentences (<= 25 words each).
  - Converted raw HTML badge blocks and `&nbsp;` entities to clean Markdown links.
  - Changed "Acceptable Use" -> "Permitted Use" and "security" -> "safety".

  Items needing your confirmation:
  1. Keep official policy/domain names ("Acceptable Use", "security", "PyPI",
     "Warehouse", "Python Software Foundation") unchanged via `--tn`?
  2. Confirm remaining word-role checks and badge alt text ("Start Guide",
     "Donate", "Membership") match your intended labels.
  3. Confirm no safety statements or numeric claims need manual adjustment.

User: Keep "Acceptable Use" and "security" as official terms, approve the rest,
      and finalize the file.

Assistant:
  [Updates those two terms and re-runs Step 3 with --tn:
   paredoc verify --mode descriptive --tn "Acceptable Use,security" --file README_final.md]
  Exit 0 (0 automated hard violations). Finalized README_final.md.
```

### 3. Automated / Unattended Workflow (`--auto`)

```bash
# Step 0 — Confirm local dictionary
paredoc init --status

# Step 1 & 3 — Single-pass CI/script run without human-review invitation lines
paredoc analyze --mode descriptive --auto --file README.md
paredoc verify  --mode descriptive --auto --tn "Acceptable Use,security" --file README_final.md
# RESULT: PASS   (exit 0)
```

## Repository Layout

```text
skill-paredoc/
├── .claude-plugin/             # Claude Code plugin & marketplace manifests
├── .github/                    # Dependabot & CI/Release workflows
├── SKILL.md                    # Root Agent Skills / SkillsMP manifest
├── README.md                   # Documentation
├── pyproject.toml              # Hatchling packaging & PEP 639 metadata
├── references/
│   ├── deployment.md           # Installation, BYO-spec setup & distribution scopes guide
│   ├── rules-summary.md        # Compact Part 1 Writing Rules + GR-1..8 reference
│   └── licenses/               # Third-party license notices & ASD trademark/non-endorsement notice
└── src/
    ├── install.py              # OS-agnostic skill installer (macOS/Linux/Windows)
    ├── package_release.py      # Scope A zip (+ --with-pypi) release builder
    ├── paredoc/
    │   ├── __init__.py         # Package version
    │   ├── __main__.py         # python -m paredoc entrypoint
    │   ├── cli.py              # Thin Python 3.9-compatible CLI launcher
    │   ├── runtime.py          # Runtime & uv-tool discovery helpers
    │   ├── paredoc.py          # Analyzer, verifier, lookup, chunker, and BYO-spec init
    │   └── build_dict.py       # Local BYO-spec dictionary builder (reapmd + generic PDF/MD)
    └── tests/
        ├── fixtures/
        │   └── standard_examples.json
        ├── test_smoke.py       # Unit & CLI smoke tests (runs without BYO-spec dict)
        └── test_regression.py  # Full ASD-STE100 regression suite (runs when local dict is built)
```

## Documentation & License

- [Deployment Guide](./references/deployment.md)
- [Writing Rules Summary](./references/rules-summary.md)
- [Agent Skill Manifest](./SKILL.md)
- [Security Policy](./SECURITY.md) & [Contributing](./CONTRIBUTING.md)
- License: `PolyForm-Noncommercial-1.0.0` (see [LICENSE](./LICENSE), [LICENSE-COMMERCIAL.md](./LICENSE-COMMERCIAL.md), and [NOTICE](./NOTICE))
