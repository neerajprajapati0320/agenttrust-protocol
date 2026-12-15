#!/usr/bin/env python3
"""Pre-public security gate for AgentTrust Protocol.

Scans the FULL git history (all branches and tags), not just current
files, for leaked secrets and sensitive data. Exit code 1 = findings =
do NOT make the repository public until they are removed from history
(or an explicit, recorded security override is given by the owner).

Usage:  python scripts/security_scan.py
Runs automatically in CI (.github/workflows/security-scan.yml).
"""

from __future__ import annotations

import re
import subprocess
import sys

# Files that legitimately contain the patterns themselves / placeholders.
EXCLUDE_PATHS = {"scripts/security_scan.py", "docs/SECURITY_SCAN.md"}

SECRET_PATTERNS = [
    ("private key block", re.compile(r"BEGIN (RSA|EC|OPENSSH|PGP|PRIVATE)")),
    ("AWS access key", re.compile(r"AKIA[0-9A-Z]{16}")),
    ("GitHub token", re.compile(r"(ghp_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,})")),
    ("OpenAI-style key", re.compile(r"sk-[A-Za-z0-9]{20,}")),
    ("Slack token", re.compile(r"xox[baprs]-[A-Za-z0-9-]{10,}")),
    ("Google API key", re.compile(r"AIza[0-9A-Za-z_-]{30,}")),
    ("assigned secret", re.compile(
        r"(api[_-]?key|password|secret|access[_-]?token)[\"' ]*[:=][\"' ]*"
        r"[A-Za-z0-9_/+=-]{12,}", re.I)),
]

SENSITIVE_FILE = re.compile(
    r"(^|/)\.env$|\.pem$|\.key$|id_rsa|id_ed25519$|credentials|\.db$|"
    r"\.sqlite3?$|identity\.json$", re.I)

PRIVATE_INFRA = re.compile(
    r"192\.168\.\d+\.\d+|10\.\d+\.\d+\.\d+|"
    r"172\.(1[6-9]|2\d|3[01])\.\d+\.\d+|ngrok|tailscale|\.internal\b", re.I)

PERSONAL_DATA = re.compile(
    r"[a-z0-9._%+-]+@(gmail|yahoo|hotmail|outlook)\.[a-z]{2,}|"
    r"\+91[ -]?[0-9]{10}", re.I)

ALLOW_LINE = re.compile(
    r"demo_only|placeholder|example|never|no secrets|RAZORPAY_KEY_SECRET=$|"
    r"STRIPE_SECRET_KEY=$|127\.0\.0\.1", re.I)


def git(*args: str) -> str:
    return subprocess.run(["git", *args], capture_output=True, text=True,
                          check=True).stdout


def main() -> int:
    findings: list[str] = []

    # 1. Sensitive filenames anywhere in history (all refs).
    names = set(git("log", "--all", "--name-only", "--pretty=format:").split())
    for name in sorted(names):
        if name not in EXCLUDE_PATHS and SENSITIVE_FILE.search(name):
            findings.append(f"sensitive file in history: {name}")

    # 2. Secret / infra / personal-data patterns in every diff, all refs.
    diff = git("log", "--all", "-p", "-U0")
    current_file = "?"
    for line in diff.splitlines():
        if line.startswith("+++ b/"):
            current_file = line[6:]
            continue
        if not line.startswith("+") or line.startswith("+++"):
            continue
        if current_file in EXCLUDE_PATHS or ALLOW_LINE.search(line):
            continue
        for label, pattern in SECRET_PATTERNS:
            if pattern.search(line):
                findings.append(f"{label} in {current_file}: {line[1:120]}")
        if PRIVATE_INFRA.search(line):
            findings.append(f"private infra detail in {current_file}: {line[1:120]}")
        if PERSONAL_DATA.search(line):
            findings.append(f"personal data in {current_file}: {line[1:120]}")

    # 3. Commit author emails (visible forever once public).
    authors = sorted(set(git("log", "--all", "--format=%ae").split()))
    print(f"commit author emails in history: {', '.join(authors)}")
    print("  (review: public launch should use a GitHub noreply address)")

    refs = git("for-each-ref", "--format=%(refname)").split()
    commits = len(git("log", "--all", "--oneline").splitlines())
    print(f"scanned {commits} commits across {len(refs)} refs "
          f"(branches + tags), {len(names)} distinct files in history")

    if findings:
        print("\nSECURITY SCAN FAILED — do not make this repository public:")
        for f in findings:
            print(f"  - {f}")
        print("\nRemove findings from history (e.g. git filter-repo), rotate "
              "any leaked credential, and re-run. Public conversion stays "
              "blocked unless the owner records an explicit override.")
        return 1
    print("SECURITY SCAN PASSED — no secrets or sensitive data in history.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
