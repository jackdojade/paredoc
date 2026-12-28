# paredoc

> Turn dense English into crisp, ASD-STE100 Issue 9 prose — locally, in a fraction of the tokens.

`paredoc` is an offline, zero-dependency CLI and agent skill for **Antigravity**, **Codex**, and **Claude Code** that checks and verifies English technical text against **ASD-STE100 Issue 9 (January 2025)** locally, so LLMs rewrite only what fails.

## Why Token-Efficient?

The full ASD-STE100 Issue 9 specification (`references/ASD-STE100_ISSUE9.md`) is ~640 KB (~160k tokens). Instead of loading the dictionary or manual into an LLM prompt, `paredoc`:

1. Pre-compiles the entire Part 2 dictionary (879 approved entries, 1,319 unapproved entries, 208 approved verbs, 39 recurring errors, 1,498 inflections + 26 multi-word) into `src/paredoc/paredoc_dict.json`.
2. Runs deterministic local analysis (`src/paredoc/paredoc.py analyze`) to check sentence word limits (Rules 5.1, 6.3, 8.4–8.7), paragraph limits (Rule 6.6), punctuation/contractions/Latin abbreviations/gendered pronouns/complex auxiliaries, and emits **only** the unapproved words and POS traps present in the input text.
3. Verifies the LLM's rewritten STE output locally (`src/paredoc/paredoc.py verify`) with exit code `0` on pass or `1` on remaining violations.

## Repository Layout

```text
skill-paredoc/
├── SKILL.md                    # Main skill instructions (Antigravity / Codex / Claude Code)
├── README.md                   # Documentation
├── references/
│   ├── ASD-STE100_ISSUE9.md    # Scanned ASD-STE100 Issue 9 markdown (with PDF & assets)
│   ├── ASD-STE100_ISSUE9.pdf   # Original ASD-STE100 Issue 9 PDF
│   ├── ASD-STE100_ISSUE9_assets/
│   └── rules-summary.md        # Compact Part 1 Writing Rules + GR-1..8 reference
└── src/
    ├── install.sh              # Symlinks skill into Antigravity, Codex, and Claude Code
    ├── paredoc/
    │   ├── build_dict.py       # Rebuilds paredoc_dict.json from references markdown
    │   ├── paredoc.py          # CLI: analyze, verify, lookup, chunk
    │   └── paredoc_dict.json   # Compiled ASD-STE100 Issue 9 dictionary index
    └── tests/
        ├── fixtures/
        │   └── standard_examples.json
        └── test_regression.py  # Regression test suite
```

## Installation

Install (symlink) into Antigravity (`~/.gemini/config/skills/` & `~/.agents/skills/`), Codex (`~/.codex/skills/`), and Claude Code (`~/.claude/skills/`):

```bash
./src/install.sh
```

## CLI Usage

```bash
# Invoke via the skill directory path (works from any cwd; install.sh symlinks resolve cleanly)
python3 src/paredoc/paredoc.py analyze --mode procedural --file input.md --tn "PCB,MCU,regulator"

# Minimal-token output (--compact), GUI/modal strings (--ui), or full headers (--verbose)
python3 src/paredoc/paredoc.py analyze --mode descriptive --ui --compact --file modal_strings.txt

# Verify translated STE text (exit 0 = pass, exit 1 = violations remain)
python3 src/paredoc/paredoc.py verify --mode procedural --file output_ste.md --tn "PCB,MCU,regulator"

# Look up specific words with official STE/Non-STE examples
python3 src/paredoc/paredoc.py lookup ensure rotate above check --examples

# Chunk a long document (shared header + line-ranged deltas, ~1.0x input / ~0.75x with --compact; supports --json, --examples)
python3 src/paredoc/paredoc.py chunk --mode descriptive --file manual.md --max-words 350

# Rebuild dictionary JSON from references/ASD-STE100_ISSUE9.md
python3 src/paredoc/build_dict.py
```
