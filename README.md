# paredoc

> Turn dense English into crisp, ASD-STE100 Issue 9 prose — locally, in a fraction of the tokens.

`paredoc` is an offline, zero-dependency CLI and agent skill for **Antigravity**, **Codex**, and **Claude Code** that checks and verifies English technical text against **ASD-STE100 Issue 9 (January 2025)** locally, so LLMs rewrite only what fails.

## Why Token-Efficient?

The full ASD-STE100 Issue 9 specification (`source/ASD-STE100_ISSUE9.md`) is ~624 KB (~160k tokens). Instead of loading the dictionary or manual into an LLM prompt, `paredoc`:

1. Pre-compiles the entire Part 2 dictionary (879 approved entries, 1,319 unapproved entries, 208 approved verbs, 39 recurring errors, 1,498 inflections + 26 multi-word) into `data/paredoc_dict.json`.
2. Runs deterministic local analysis (`scripts/paredoc.py analyze`) to check sentence word limits (Rules 5.1, 6.3, 8.4–8.7), paragraph limits (Rule 6.6), punctuation/contractions/Latin abbreviations/gendered pronouns/complex auxiliaries, and emits **only** the unapproved words and POS traps present in the input text.
3. Verifies the LLM's rewritten STE output locally (`scripts/paredoc.py verify`) with exit code `0` on pass or `1` on remaining violations.

## Repository Layout

```text
skill-paredoc/
├── SKILL.md                    # Main skill instructions (Antigravity / Codex / Claude Code)
├── README.md                   # Documentation
├── data/
│   └── paredoc_dict.json       # Compiled ASD-STE100 Issue 9 dictionary index
├── references/
│   └── rules-summary.md        # Compact Part 1 Writing Rules + GR-1..8 reference
├── scripts/
│   ├── build_dict.py           # Rebuilds data/paredoc_dict.json from source markdown
│   ├── paredoc.py              # CLI: analyze, verify, lookup, chunk
│   └── install.sh              # Symlinks skill into Antigravity, Codex, and Claude Code
└── source/                     # Original ASD-STE100 Issue 9 markdown, PDF, specs JSON, assets
```

## Installation

Install (symlink) into Antigravity (`~/.gemini/config/skills/` & `~/.agents/skills/`), Codex (`~/.codex/skills/`), and Claude Code (`~/.claude/skills/`):

```bash
./scripts/install.sh
```

## CLI Usage

```bash
# Invoke via the skill directory path (works from any cwd; install.sh symlinks resolve cleanly)
python3 scripts/paredoc.py analyze --mode procedural --file input.md --tn "PCB,MCU,regulator"

# Minimal-token output (--compact), GUI/modal strings (--ui), or full headers (--verbose)
python3 scripts/paredoc.py analyze --mode descriptive --ui --compact --file modal_strings.txt

# Verify translated STE text (exit 0 = pass, exit 1 = violations remain)
python3 scripts/paredoc.py verify --mode procedural --file output_ste.md --tn "PCB,MCU,regulator"

# Look up specific words with official STE/Non-STE examples
python3 scripts/paredoc.py lookup ensure rotate above check --examples

# Chunk a long document (shared header + line-ranged deltas, ~1.0x input / ~0.75x with --compact; supports --json, --examples)
python3 scripts/paredoc.py chunk --mode descriptive --file manual.md --max-words 350

# Rebuild dictionary JSON from source/ASD-STE100_ISSUE9.md
python3 scripts/build_dict.py
```
