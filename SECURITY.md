# Security Policy

## Supported Versions

Security fixes are released for the current minor release line only:

| Version | Supported |
| ------- | --------- |
| 0.1.x | Yes |
| < 0.1.0 | No |

## Reporting a Vulnerability

Do **not** open a public GitHub issue for security vulnerabilities.

Send vulnerability reports by email to **`contact@jackdojade.top`** with the subject line:

`[paredoc security] <short summary>`

### Response Timeline

- Initial acknowledgment: within 3 business days
- Triage and severity assessment: within 7 business days
- Fix and coordinated disclosure: target 30 days for High/Critical issues

## Release Verification, Rollback, and Disaster Recovery

- **GitHub Releases (Scope A zip)**: Verify `paredoc-v<version>.zip` against `paredoc-v<version>.zip.sha256` before extracting.
- **PyPI (`paredoc`)**: Published via GitHub Actions Trusted Publishing (OIDC). If a release has a regression or vulnerability, **yank** the affected version on PyPI and publish a forward patch from a new `v*.*.*` tag (never move existing tags).
- **Landing page (if applicable)**: Roll back immediately via `wrangler rollback` or Cloudflare Deployments.
