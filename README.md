# ASD-STE100 Issue 9 Skill (`asd-ste100`)

A token-efficient **Simplified Technical English (ASD-STE100 Issue 9, January 2025)** translation and compliance skill for **Antigravity**, **Codex**, and **Claude Code**.

## Why Token-Efficient?

The full ASD-STE100 Issue 9 specification (`source/ASD-STE100_ISSUE9.md`) is ~624 KB (~160k tokens). Instead of loading the dictionary or manual into an LLM prompt, this skill:

1. Pre-compiles the entire Part 2 dictionary (878 approved entries, 1,320 unapproved entries, 208 approved verbs, 39 recurring errors) into `data/ste100_dict.json`.
2. Runs deterministic local analysis (`scripts/ste_tool.py analyze`) to check sentence word limits (Rules 5.1, 6.3, 8.4–8.7), paragraph limits (Rule 6.6), punctuation/contractions/Latin abbreviations/gendered pronouns/complex auxiliaries, and emits **only** the unapproved words and POS traps present in the input text (~150–400 tokens).
3. Verifies the LLM's rewritten STE output locally (`scripts/ste_tool.py verify`) with exit code `0` on pass or `1` on remaining violations.

## Repository Layout

```text
skill-asd-ste100-9/
├── SKILL.md                    # Main skill instructions (Antigravity / Codex / Claude Code)
├── README.md                   # Documentation
├── data/
│   └── ste100_dict.json        # Compiled ASD-STE100 Issue 9 dictionary index
├── references/
│   └── rules-summary.md        # Compact Part 1 Writing Rules + GR-1..8 reference
├── scripts/
│   ├── build_dict.py           # Rebuilds data/ste100_dict.json from source markdown
│   ├── ste_tool.py             # CLI: analyze, verify, lookup, chunk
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
# Pre-analyze English text before translating (procedural = max 20w/sent, descriptive = max 25w/sent)
python3 scripts/ste_tool.py analyze --mode procedural --file input.md --tn "PCB,MCU,regulator"

# Verify translated STE text (exit 0 = pass, exit 1 = violations remain)
python3 scripts/ste_tool.py verify --mode procedural --file output_ste.md --tn "PCB,MCU,regulator"

# Look up specific words with official STE/Non-STE examples
python3 scripts/ste_tool.py lookup ensure rotate above check --examples

# Chunk a long document for consistent, low-token translation
python3 scripts/ste_tool.py chunk --mode descriptive --file manual.md --max-words 350

# Rebuild dictionary JSON from source/ASD-STE100_ISSUE9.md
python3 scripts/build_dict.py
```
