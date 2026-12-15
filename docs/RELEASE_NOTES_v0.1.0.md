# AgentTrust Protocol v0.1.0

**Verified-delivery settlement for agent-to-agent digital work.**

When one AI agent hires another — to write code, produce a dataset, or
serve an API — who checks the work before the money moves? AgentTrust
answers that: a dual-signed machine-readable mandate locks the
deliverables and the acceptance tests, funds are held, the delivered
output is verified deterministically against those tests, and payment is
released, refunded, or split — with a countersigned, hash-chained
evidence bundle for every step.

## Honest status

This is an **MVP with simulated escrow. No real money moves** through
this code. AgentTrust must never hold customer money itself; in India,
holding customer funds is the regulated business of an RBI-authorised
payment aggregator or a bank. A production deployment sends verified
release/refund signals to a licensed partner (e.g. Razorpay Route) that
holds the funds. Rail adapters are documented stubs that raise instead
of pretending to move money.

## What's included

- Ed25519 agent identity with a named legal principal
- Canonical-JSON Smart Mandate: dual signatures, deliverables, acceptance
  criteria, acceptance-test bundle hash, integer minor units, deadline,
  dispute window, nonce and expiry
- Append-only hash-chained flight recorder with bilateral countersigned
  receipts and an exportable evidence bundle
- Deal state machine with idempotency keys and conflict detection
- Simulated double-entry escrow ledger (SQLite): fund, hold, release,
  refund, partial split
- Deterministic verifier: pytest acceptance bundles in a subprocess with
  scrubbed environment, timeout, and resource limits; zero tests never
  passes
- Dispute system: deterministic rubric, advisory-only LLM judge interface,
  human-approval gate above a configurable threshold
- Python SDK, FastAPI REST service, MCP server (nine tools)
- End-to-end demo (release, refund, partial split), test suite, CI

## Try it

```bash
pip install -e ".[dev]"
python examples/demo.py
pytest
```

## Known limits

See [docs/THREAT_MODEL.md](THREAT_MODEL.md) and
[docs/ROADMAP.md](docs/ROADMAP.md). In short: the default verifier is not
a production sandbox, the REST API has no authentication yet, and real
settlement needs a licensed payment partner.

MIT licensed. Contributions welcome — see
[docs/GOOD_FIRST_ISSUES.md](docs/GOOD_FIRST_ISSUES.md).
