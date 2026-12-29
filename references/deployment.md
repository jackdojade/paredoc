# paredoc Deployment Guide

## 1. Install from PyPI

```bash
pip install paredoc
# or isolated CLI install with uv:
uv tool install paredoc
```

## 2. Install from Scope A Release Archive

Download `paredoc-v1.0.0.zip` and verify its `.sha256` checksum from https://github.com/jackdojade/paredoc/releases:

```bash
unzip paredoc-v1.0.0.zip
cd paredoc-v1.0.0
python3 src/install.py
```

## 3. Build Your Local BYO-Spec Dictionary (Required Once)

`paredoc` does **not** redistribute the copyrighted ASD-STE100 PDF specification or a pre-built dictionary index. Each user builds a local `paredoc_dict.json` from their own official copy of ASD-STE100 Issue 9:

1. Request a free official copy of ASD-STE100 Issue 9 from ASD/STEMG:
   https://www.asd-ste100.org/STE_downloads.html#article02-2l
2. Convert and build the local index using either path:
   - **Recommended (100% offline, highest table fidelity with `reapmd` / `/reapmd` skill):**
     ```bash
     reapmd export --input ASD-STE100_ISSUE9.pdf
     paredoc init --from-md ASD-STE100_ISSUE9.md
     # Or one command when `reapmd` is on PATH:
     paredoc init --from-pdf ASD-STE100_ISSUE9.pdf
     ```
   - **Generic fallback (no `reapmd` required):**
     ```bash
     # Using pdfplumber or PyMuPDF:
     pip install pdfplumber
     paredoc init --from-pdf ASD-STE100_ISSUE9.pdf --generic
     # Or from any Markdown converter (Docling, Marker, Pandoc, etc.):
     paredoc init --from-md /path/to/converted_ste100.md
     ```
3. Confirm the local index is ready:
   ```bash
   paredoc init --status
   ```

### Dictionary Path Resolution

`paredoc` resolves `paredoc_dict.json` in this order:
1. `--dict <path>` CLI argument
2. `PAREDOC_DICT` environment variable
3. Default user data directory:
   - macOS / Linux: `$XDG_DATA_HOME/paredoc/paredoc_dict.json` (fallback `~/.local/share/paredoc/paredoc_dict.json`)
   - Windows: `%LOCALAPPDATA%\paredoc\paredoc_dict.json`

## 4. Review Mode vs. Automated Mode

- **Default (Human-Review Mode)**: `paredoc analyze`, `verify`, and `chunk` invite human review of meaning, POS traps, Technical Nouns/Verbs, safety statements, and uncheckable STE rules. Even with `--compact`, pending review-item counts are surfaced.
- **Automated Mode (`--auto`)**: Pass `--auto` for unattended pipelines, CI checks, or concise script output without human-review invitation lines.

## 5. Distribution Scopes

- **Scope A**: Source-only Git checkout, GitHub Release `.zip`, or PyPI package (BYO-spec; no ASD dictionary data bundled).
- **Scope B1**: Internal air-gapped deployment with verified third-party notices and a locally built `paredoc_dict.json`.
- **Scope B2**: External redistribution of third-party packages with verbatim license bundles (still BYO-spec for ASD-STE100).

## 6. Non-Endorsement & Trademark Notice

`paredoc` is an independent authoring aid and is **not** endorsed, certified, or authorized by ASD or STEMG. `ASD-STE100` and `Simplified Technical English` are European Union registered trademarks owned by ASD.
