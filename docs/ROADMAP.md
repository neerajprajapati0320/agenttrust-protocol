# Roadmap

Positioning: verified-delivery settlement for agent-to-agent digital work,
interoperating with agent-payment standards (AP2-style mandates, x402/card/
UPI rails, ERC-8004-style identity) rather than competing with them.

## Now — MVP (this repo)

- [x] Ed25519 identity with legal principal
- [x] Dual-signed canonical-JSON mandate with locked test-bundle hash
- [x] Hash-chained countersigned flight recorder + evidence bundles
- [x] Deal state machine with idempotency keys
- [x] Simulated double-entry escrow ledger (no real money)
- [x] Deterministic pytest verifier (subprocess, timeout, resource limits)
- [x] Dispute rubric + advisory LLM-judge adapter + human-appeal threshold
- [x] SDK, FastAPI REST, MCP server (stdio)
- [x] Tests, demo, Docker, CI

## Next — hardening before any real value

- [ ] Containerized verifier (no network, read-only FS, dropped privileges,
      CPU/memory quotas) — the current subprocess is not a sandbox
- [ ] Client-side signing everywhere; public-key-only registration;
      signed-request authentication for the REST API
- [ ] Durable storage for deals/recorders (Postgres), migrations, backups
- [ ] External anchoring of recorder chain heads (transparency log)
- [ ] More verifier types: data-schema checks, API contract tests,
      notebook/output comparison for data deliverables
- [ ] Hidden acceptance tests (hash-committed, revealed at verification)
      to reduce teaching-to-the-test

## Then — licensed-partner production (India-first)

- [ ] Razorpay Route integration: linked accounts, transfer holds aligned
      to mandate deadlines, refund/reversal handling, webhook reconciliation
      (requires Route eligibility under RBI aggregator rules)
- [ ] Principal onboarding/KYC via the payment partner; spending caps and
      mandate revocation per principal
- [ ] Pricing experiments: per-verification fee or basis points on settled
      deals (benchmarks suggest low-single-digit bps to ~0.3%, not 1.5–2.5%)
- [ ] Stripe Connect rail for international deals; x402 rail evaluation

## Later — ecosystem

- [ ] AP2 mandate compatibility layer (import/export verifiable credentials)
- [ ] ERC-8004 identity/reputation registry integration
- [ ] Reputation scoring from settled-deal evidence (with Sybil resistance)
- [ ] Multi-party deals (subcontracting agents), milestone-based releases
- [ ] Insurance via a licensed insurer partner only — never underwritten
      by AgentTrust itself

## Validation gates (before building the "then" column)

1. Ten agent developers interviewed: would they pay for verified settlement?
2. Three design partners running the SDK/MCP server on real workflows.
3. A licensed partner confirms the hold/release structure is operable.

If nobody will pay, this remains an open-source portfolio project — a fine
outcome, and better known early.
