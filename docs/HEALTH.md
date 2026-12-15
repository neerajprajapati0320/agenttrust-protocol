# Project Health Dashboard

Snapshot of build, tests, dependencies, and known limitations. Updated
2026-12-15. Live build status is always the CI badge in the README.

[![CI](https://github.com/neerajprajapati0320/agenttrust-protocol/actions/workflows/ci.yml/badge.svg)](https://github.com/neerajprajapati0320/agenttrust-protocol/actions/workflows/ci.yml)

## Build status

- GitHub Actions CI runs the full test suite on every push and pull
  request to `main`.
- Recent runs: #1, #2, #3 — all **Success** (~25s each).

## Tests & coverage

- **61 tests, all passing** (`pytest`).
- Line coverage of the `agenttrust` package: **91%**
  (`pytest --cov=agenttrust`, measured 2026-12-15).

| Module | Coverage |
| --- | --- |
| `canonical.py`, `errors.py`, `states.py`, `__init__.py` | 100% |
| `dispute.py` | 95% |
| `identity.py`, `ledger.py`, `rails.py` | 94% |
| `recorder.py` | 93% |
| `mandate.py`, `sdk.py`, `service.py` | 91% |
| `mcp_server.py`, `verifier.py` | 88% |
| `api.py` | 80% |

## Dependencies

Runtime (from `pyproject.toml`, Python ≥ 3.10):

| Package | Floor | Used for |
| --- | --- | --- |
| `cryptography` | ≥ 42 | Ed25519 identity and signatures |
| `fastapi` | ≥ 0.110 | REST API |
| `uvicorn` | ≥ 0.29 | ASGI server |
| `pytest` | ≥ 8 | Deterministic acceptance verifier |

Dev extra: `httpx` ≥ 0.27 (API tests). A dependency audit
(`pip-audit`, 2026-12-15) found no known vulnerabilities in project
dependencies.

## Known issues & limitations

These are deliberate, documented MVP boundaries — see
[THREAT_MODEL.md](THREAT_MODEL.md) and [ROADMAP.md](ROADMAP.md):

- **Simulated escrow only.** No real money moves; Razorpay Route / Stripe
  Connect / x402 adapters are stubs that raise. Real settlement needs a
  licensed payment-aggregator/bank partner.
- **No API authentication.** The REST service is a local demo; it returns a
  demo private key once on agent creation. Never expose it publicly.
- **Verifier is not a production sandbox.** Submitted code runs in a
  subprocess with scrubbed env, timeout, and resource limits — production
  needs containers/VMs.
- **In-memory deals/recorders** (SQLite only for the simulated ledger).
  Durable multi-process storage is a roadmap item.
- **Python-code deliverables only** so far; data/API verifier types are
  planned.
- **Tamper-evident, not tamper-proof** flight recorder: hash chain +
  bilateral countersignatures detect alteration; they don't prevent an
  operator from withholding the log — export evidence bundles.
- One harmless deprecation warning in tests (Starlette TestClient /
  `httpx`); no functional impact.
