# Pre-Public Security Scan

**Rule: this repository must not be converted from private to public
unless the security scan passes on the full git history.** Scanning only
current files is not enough — a secret committed once and deleted later is
still in history and becomes public with the repo. If the scan fails,
public conversion is blocked until findings are removed from history
(e.g. `git filter-repo`) and any leaked credential is rotated, or the
repository owner records an explicit security override.

## What is scanned

`scripts/security_scan.py` (runs in CI on every push/PR via
`.github/workflows/security-scan.yml`, full-history checkout):

- API keys, passwords, access tokens (AWS, GitHub, OpenAI-style, Slack,
  Google, generic assigned secrets, private-key blocks) in **every diff of
  every commit, across all branches and tags**.
- Sensitive filenames anywhere in history: `.env`, `*.pem`, `*.key`,
  SSH keys, credential files, ledgers (`*.db`, `*.sqlite`), `identity.json`.
- Personal data (personal email addresses, phone numbers) and private
  infrastructure details (private IPs, internal hostnames, tunnels).
- Commit author emails are listed for review — public history exposes them
  forever; use a GitHub noreply address before launch.
- CI also runs `pip-audit` for known dependency vulnerabilities.

## Latest scan — 2026-12-15

| Check | Result |
| --- | --- |
| Commits / refs scanned | 4 commits, all branches (no tags yet) |
| Secrets in history | **None found** |
| Sensitive files in history | **None** (`.env.example` contains placeholders only) |
| Personal data / private URLs / internal infra | **None in files** |
| `detect-secrets` on tracked files | 0 findings |
| Dependency vulnerabilities (`pip-audit`) | None in project dependencies |
| Dependency licenses | cryptography Apache-2.0/BSD-3, fastapi MIT, uvicorn BSD-3, pytest MIT, httpx BSD-3 — all compatible with this repo's MIT license |
| Commit author email | A personal Gmail address on all commits — **hide before public launch** (rewrite to GitHub noreply; see launch checklist) |
| Author name in LICENSE / pyproject | Intentional credit |

Gate verification: the scanner was negative-tested on a throwaway clone
with a fake token committed and then deleted — the scan correctly failed
(exit 1) because the secret remained in history.

## Before flipping to public

1. `python scripts/security_scan.py` → must print **PASSED**.
2. CI Security Scan workflow green on `main`.
3. Commit author email rewritten to the GitHub noreply address.
4. Repo description/topics set; starter issues opened.
5. Owner's explicit go-ahead recorded.
