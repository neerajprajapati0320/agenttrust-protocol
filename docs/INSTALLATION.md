# Installation Guide

Auto-generated from `pyproject.toml` by `scripts/generate_docs.py`.

## Requirements

- Python >=3.10
- No secrets or API keys are needed for the simulated MVP
  (see [.env.example](../.env.example)).

## Install

```bash
git clone <repo-url> && cd agenttrust-protocol
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -e ".[dev]"          # package + dev dependencies
```

Or one command each via the Makefile: `make install`, `make test`,
`make demo`, `make api`, `make mcp`. A devcontainer is included for
VS Code / GitHub Codespaces one-click setup.

## Dependencies

- `cryptography>=42`
- `fastapi>=0.110`
- `uvicorn>=0.29`
- `pytest>=8`

Dev extra: `httpx` (API tests).

## Verify the install

```bash
pytest                    # full test suite
python examples/demo.py   # release / refund / partial-split demo
python scripts/security_scan.py     # pre-public secret scan
python scripts/readiness_check.py   # public-readiness gate
python scripts/explain_repo.py . --lang hi   # repo, saral bhasha me
```

## Run the interfaces

```bash
uvicorn agenttrust.api:app --reload   # REST API, docs at /docs
python -m agenttrust.mcp_server       # MCP server (stdio)
```
