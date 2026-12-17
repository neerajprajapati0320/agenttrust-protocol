# Changelog

All notable changes to AgentTrust Protocol are documented here.
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and the project uses [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [0.2.1] - 2026-12-17

### Added

- CSV data verifier and API-response verifier
  (`agenttrust/data_verifiers.py`): mandate-locked `acceptance.json`
  rules — CSV column schema/types, row-count range, null/unique/range/
  allowed/pattern checks; JSON status/header/field rules with dotted
  paths. Per-rule checks give partial scores for the dispute rubric;
  malformed/oversized deliverables fail safely. SDK helpers
  `csv_acceptance_bundle` / `api_acceptance_bundle`, example
  `examples/data_deal.py`, benchmark extended to 30 deals.

- Razorpay Route sandbox adapter (`agenttrust/rails_razorpay.py`): real
  API structure, keys only from environment, live keys refused without
  explicit opt-in, webhook HMAC verification, idempotency headers.
  Needs the owner's test keys + Route-enabled test account to run live.
- x402 testnet client (`agenttrust/rails_x402.py`): payment
  requirements builder + facilitator verify/settle; signing requires an
  external wallet (raw keys are never accepted).
- ERC-8004 registry interface with in-memory mock
  (`agenttrust/erc8004.py`); on-chain calls need wallet/RPC/gas.
- Blog post draft, security-review preparation doc and outreach
  template (docs/blog/, docs/SECURITY_REVIEW_PREP.md).

- Standards alignment: Agent Audit Trail (IETF draft) record export and
  AP2-shaped mandate export/import, with exact field mapping and
  non-claims in docs/STANDARDS.md.
- API security: `X-API-Key` authentication (`AGENTTRUST_API_KEYS`),
  per-key/IP rate limiting (HTTP 429), explicit demo-open mode when no
  keys are configured.
- Replay protection: mandate nonce store (replayed signed mandate
  rejected), mandate expiry enforced at funding, duplicate submit
  rejected. Attack tests cover forged mandate, replay, tampered
  evidence, unauthenticated API calls, and rate-limit excess.
- Coverage in CI (pytest-cov, artifact + summary) and hypothesis
  property-based tests for the deal state machine.
- Deploy-ready demo configs (`render.yaml`, `fly.toml`, one-click Render
  button) and a 24-deal benchmark (`scripts/benchmark.py`,
  docs/BENCHMARK.md).

- Docker verifier backend (`AGENTTRUST_VERIFIER_BACKEND=docker`): acceptance
  tests run in a locked-down container — no network, read-only root
  filesystem, non-root user, CPU/memory/pids limits, read-only mounts.
  Image: `docker/verifier.Dockerfile`. Requesting Docker without Docker
  available raises `VerifierBackendError`; fallback to the subprocess
  backend happens only with explicit `AGENTTRUST_VERIFIER_FALLBACK=subprocess`
  and a logged warning. A `docker-verifier` CI job builds the image and
  verifies correct/wrong deliverables plus blocked network in real
  containers.
- Standalone evidence-bundle verification (`verify_evidence_bundle`) and
  a tamper demo (`examples/tamper_demo.py`) with an animated GIF of its
  real output at the top of the README.
- Public-repository checklist items: this changelog, `.env.example`, and a
  Tests & CI section with a CI status badge in the README.

## [0.1.0] - 2026-12-15

Initial MVP release. **Simulated escrow only — no real money moves through
this code.** Real-money settlement requires a licensed payment-aggregator or
bank partner (see [docs/ROADMAP.md](docs/ROADMAP.md)).

### Added

- Ed25519 agent identity with a named legal principal, signing/verification,
  and save/load tamper checks.
- Canonical-JSON Smart Mandate: dual signatures, deliverables, acceptance
  criteria, acceptance-test bundle hash, amount in integer minor units,
  deadline, dispute window, timeout default, nonce and expiry.
- Append-only hash-chained flight recorder with bilateral countersigned
  receipts, chain verification, and an exportable evidence bundle.
- Deal state machine (`DRAFT → FUNDED → IN_PROGRESS → SUBMITTED → VERIFYING →
  RELEASED / REFUNDED / PARTIAL → SETTLED`, plus `DISPUTED`, `EXPIRED`,
  `CANCELLED`) with idempotency keys and conflict detection.
- Simulated double-entry escrow ledger (SQLite): fund, hold, release, refund
  and partial split; movements sum to zero; non-faucet accounts cannot go
  negative.
- Deterministic verifier: runs pytest acceptance bundles in a subprocess with
  a scrubbed environment, timeout, and resource limits. Zero tests never
  counts as a pass. Not a production sandbox — see
  [docs/THREAT_MODEL.md](docs/THREAT_MODEL.md).
- Dispute system: deterministic rubric (test-pass fraction + timeliness),
  full release / full refund / partial split, advisory-only LLM-judge
  interface, and a human-approval gate above a configurable threshold.
- Payment-rail abstraction: working `SimulatedRail`; documented stubs for
  Razorpay Route, Stripe Connect and x402 that raise honestly (no real API
  calls, no keys).
- In-process Python SDK, FastAPI REST service, and an MCP server over stdio
  JSON-RPC with nine tools.
- End-to-end demo (`examples/demo.py`) covering release, refund and partial
  split; 61-test pytest suite; GitHub Actions CI; Dockerfile.
- Documentation: architecture, protocol, threat model, roadmap, contributing
  guide, security policy, MIT license.
