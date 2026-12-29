<p>
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/jackdojade/paredoc/main/assets/logo-horizontal-transparent-light-text.svg" />
    <source media="(prefers-color-scheme: light)" srcset="https://raw.githubusercontent.com/jackdojade/paredoc/main/assets/logo-horizontal-transparent-dark-text.svg" />
    <img alt="paredoc logo" src="https://raw.githubusercontent.com/jackdojade/paredoc/main/assets/logo-horizontal-transparent-dark-text.svg" width="248" />
  </picture>
</p>

# paredoc

> Turn dense English into crisp, ASD-STE100 Issue 9 prose — locally, in a fraction of the tokens.

`paredoc` is an offline, zero-dependency Python CLI and agent skill for **Antigravity**, **Codex**, and **Claude Code** that checks and verifies English technical text against **ASD-STE100 Issue 9 (January 2025)** locally, so LLMs rewrite only what fails.

## Why Token-Efficient?

The full ASD-STE100 Issue 9 specification is ~640 KB (~160k tokens). Instead of loading the dictionary or manual into an LLM prompt, `paredoc`:

1. Ships a pre-compiled Part 2 dictionary index (879 approved entries, 1,319 unapproved entries, 208 approved verbs, 39 recurring errors, 1,498 inflections + 26 multi-word) in `src/paredoc/paredoc_dict.json`.
2. Runs deterministic local analysis (`paredoc analyze`) to check sentence word limits (Rules 5.1, 6.3, 8.4–8.7), paragraph limits (Rule 6.6), punctuation/contractions/Latin abbreviations/gendered pronouns/complex auxiliaries, and emits **only** the unapproved words and POS traps present in the input text.
3. Verifies the LLM's rewritten STE output locally (`paredoc verify`) with exit code `0` on pass or `1` on remaining violations.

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

## CLI Usage

```bash
# Check installed version
paredoc --version

# Analyze text or a file (or use `python3 src/paredoc/cli.py` from a source checkout)
paredoc analyze --mode procedural --file input.md --tn "PCB,MCU,regulator"

# Minimal-token output (--compact), GUI/modal strings (--ui), or full headers (--verbose)
paredoc analyze --mode descriptive --ui --compact --file modal_strings.txt

# Verify translated STE text (exit 0 = pass, exit 1 = violations remain)
paredoc verify --mode procedural --file output_ste.md --tn "PCB,MCU,regulator"

# Look up specific words with official STE/Non-STE examples
paredoc lookup ensure rotate above check --examples

# Chunk a long document (shared header + line-ranged deltas; supports --json, --examples)
paredoc chunk --mode descriptive --file manual.md --max-words 350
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
│   ├── deployment.md           # Installation & distribution scopes guide
│   ├── rules-summary.md        # Compact Part 1 Writing Rules + GR-1..8 reference
│   └── licenses/               # Third-party license notices
└── src/
    ├── install.py              # OS-agnostic skill installer (macOS/Linux/Windows)
    ├── package_release.py      # Scope A zip (+ --with-pypi) release builder
    ├── paredoc/
    │   ├── __init__.py         # Package version
    │   ├── __main__.py         # python -m paredoc entrypoint
    │   ├── cli.py              # Thin Python 3.9-compatible CLI launcher
    │   ├── runtime.py          # Runtime & uv-tool discovery helpers
    │   ├── paredoc.py          # Analyzer, verifier, lookup, and chunker
    │   ├── build_dict.py       # Rebuilds paredoc_dict.json from local source markdown
    │   └── paredoc_dict.json   # Compiled ASD-STE100 Issue 9 dictionary index
    └── tests/
        ├── fixtures/
        │   └── standard_examples.json
        ├── test_smoke.py       # Unit & CLI smoke tests
        └── test_regression.py  # Full ASD-STE100 regression suite
```

## Documentation & License

- [Deployment Guide](./references/deployment.md)
- [Writing Rules Summary](./references/rules-summary.md)
- [Agent Skill Manifest](./SKILL.md)
- [Security Policy](./SECURITY.md) & [Contributing](./CONTRIBUTING.md)
- License: `PolyForm-Noncommercial-1.0.0` (see [LICENSE](./LICENSE), [LICENSE-COMMERCIAL.md](./LICENSE-COMMERCIAL.md), and [NOTICE](./NOTICE))
