# Contributing

Thanks for your interest in AgentTrust Protocol.

## Ground rules

- **No real money.** Contributions must not add code paths that move real
  funds outside a licensed payment partner integration, and must never
  commit API keys, private keys, or `.env` files with values.
- **Honest claims.** If a feature is simulated, stubbed, or limited, say so
  in code, docs, and tool descriptions. Overclaiming is a bug.
- **Deterministic first.** Dispute and verification logic must remain
  deterministic and auditable; LLM components stay advisory.

## Development setup

```bash
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
pytest
python examples/demo.py
```

Python 3.12 is the reference version (3.10+ should work).

## Pull requests

1. Add or update tests for behavior changes — the suite must stay green.
2. Keep amounts as integer minor units; never introduce float money.
3. Update `docs/PROTOCOL.md` if you change the mandate schema, state
   machine, or evidence format, and `docs/THREAT_MODEL.md` if you change
   the security posture.
4. Small, focused PRs with a clear description of the problem and fix.

## Reporting security issues

See [SECURITY.md](SECURITY.md) — please do not open public issues for
vulnerabilities.
