#!/usr/bin/env python3
"""Prerequisite checker: is this machine ready to run AgentTrust?

Usage:  python scripts/check_prereqs.py
Exit 0 = ready, 1 = something required is missing/too old.
"""

from __future__ import annotations

import importlib.util
import shutil
import sys

CHECKS = []


def check(name: str, ok: bool, detail: str, required: bool = True) -> None:
    CHECKS.append((name, ok, detail, required))
    mark = "OK " if ok else ("FAIL" if required else "warn")
    print(f"[{mark}] {name}: {detail}")


def main() -> int:
    v = sys.version_info
    check("Python >= 3.10", v >= (3, 10), f"found {v.major}.{v.minor}.{v.micro}")
    check("git", shutil.which("git") is not None,
          shutil.which("git") or "not found — install git", required=False)
    for mod, why in [("cryptography", "Ed25519 identity"),
                     ("fastapi", "REST API"), ("uvicorn", "API server"),
                     ("pytest", "acceptance verifier + tests")]:
        check(mod, importlib.util.find_spec(mod) is not None,
              why if importlib.util.find_spec(mod) else
              f'missing ({why}) — run: pip install -e ".[dev]"')
    check("sqlite3 (stdlib)", importlib.util.find_spec("sqlite3") is not None,
          "simulated ledger storage")
    failed = [c for c in CHECKS if not c[1] and c[3]]
    print("\nReady to run AgentTrust." if not failed
          else f"\n{len(failed)} required item(s) missing — fix above, "
               "then re-run. See docs/TROUBLESHOOTING.md")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
