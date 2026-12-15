# Development Workflow

How changes move from idea to merged code. The short version for
contributors is in [CONTRIBUTING.md](../CONTRIBUTING.md); this page is the
full process.

## Setup

```bash
git clone <repo-url> && cd agenttrust-protocol
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"     # or: make install
pytest                      # or: make test — 61 tests, all must pass
python examples/demo.py     # or: make demo
```

Or open the repo in VS Code / GitHub Codespaces — the included
devcontainer installs dependencies and runs the tests for you.

## Branching

- `main` is always green: every push and pull request runs CI, and broken
  code does not land on `main`.
- Work on a short-lived branch named by intent:
  `feature/<short-name>`, `fix/<short-name>`, `docs/<short-name>`.
- Rebase or merge `main` into your branch before opening a pull request if
  it has drifted.

## Commits

- One logical change per commit; the subject line says what and why in one
  breath (e.g. `Add CSV verifier for data deliverables`).
- Reference the issue when one exists: `Fix dispute split rounding (#12)`.
- Never commit secrets, keys, `.env`, ledgers (`*.db`), or identity files —
  `.gitignore` already blocks them; don't force-add around it.
- Keep the honest-status rules: no real-money claims, no production-sandbox
  claims, simulated escrow stays labelled simulated.

## Issues

- Use the templates: **Bug report** (what happened / expected / repro /
  environment) and **Feature request** (problem / proposal / alternatives).
- Security problems are **not** public issues — follow
  [SECURITY.md](../SECURITY.md) and report privately.
- Good first contributions: new verifier types (CSV schema, API response
  checks), rail-adapter sandbox work, docs and examples.

## Pull requests

1. Open the PR against `main` using the template: what changes, why, and
   the checklist (tests pass, new behaviour tested, docs/CHANGELOG updated,
   no secrets or real-money claims).
2. CI must be green — the test suite runs automatically.
3. A maintainer reviews for correctness, threat-model impact (anything
   touching signing, verification, ledger, or dispute logic gets extra
   scrutiny), and honesty of claims in docs.
4. Address review comments with new commits; squash-merge keeps `main`
   history readable.

## Review process

- At least one maintainer approval before merge.
- Changes to the mandate format, state machine, or evidence bundle are
  protocol changes: they need a [PROTOCOL.md](PROTOCOL.md) update and a
  CHANGELOG entry in the same PR, because independent implementations must
  agree byte-for-byte.
- Releases follow Semantic Versioning; notable changes land in
  [CHANGELOG.md](../CHANGELOG.md) under *Unreleased* as they merge.
