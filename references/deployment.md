# paredoc Deployment Guide

## 1. Install from PyPI

```bash
pip install paredoc
```

## 2. Install from Scope A Release Archive

Download `paredoc-v0.1.0.zip` and verify its `.sha256` checksum from https://github.com/jackdojade/paredoc/releases:

```bash
unzip paredoc-v0.1.0.zip
cd paredoc-v0.1.0
python3 src/install.py
```

## 3. Distribution Scopes

- **Scope A**: Source-only Git checkout, GitHub Release `.zip`, or PyPI package.
- **Scope B1**: Internal air-gapped deployment with verified third-party notices.
- **Scope B2**: External redistribution of third-party packages with verbatim license bundles.
