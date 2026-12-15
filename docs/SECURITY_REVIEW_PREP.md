# Security review preparation

For an independent reviewer. Start with
[THREAT_MODEL.md](THREAT_MODEL.md), then this scope list.

## In scope

- `agenttrust/mandate.py` — canonical JSON, dual signatures, expiry,
  nonce replay protection (`service.accept_signed_mandate`).
- `agenttrust/recorder.py` + `agenttrust/evidence.py` — hash chain,
  countersignatures, standalone bundle verification, tamper evidence.
- `agenttrust/verifier.py` — subprocess vs Docker backends, fallback
  rules, path-traversal confinement, timeout/kill behaviour.
- `agenttrust/api.py` — API-key auth, rate limiting, demo-open mode.
- `agenttrust/ledger.py` — double-entry invariants, negative-balance
  rules.
- `agenttrust/rails_razorpay.py` — webhook HMAC verification,
  idempotency headers, live-key refusal guard.
- `scripts/security_scan.py` — full-history secret scan gate.

## Known limits (already documented, please challenge them)

- Default subprocess verifier is not a sandbox; Docker backend is a
  container, not a VM.
- Hash chain is tamper-evident, not tamper-proof; no external anchoring
  yet.
- Demo interfaces custody private keys in-process; REST demo returns a
  generated private key once.
- API auth is a shared key, not per-agent signed requests.
- In-memory deal storage; no durable multi-process deployment story yet.
- Simulated escrow only; no real-money path is live.

## Attack tests already in the suite

`tests/test_security_attacks.py`: forged mandate, replayed mandate
nonce, expired mandate, swapped test bundle, replayed submit, tampered
evidence bundle, unauthenticated API call, rate-limit excess.
`tests/test_evidence_tamper.py`, `tests/test_verifier_docker.py`,
hypothesis property tests in `tests/test_standards_and_properties.py`.

## Outreach template (owner sends)

> Subject: Independent security review request — AgentTrust Protocol
> (open source)
>
> Hello, I maintain AgentTrust Protocol, an MIT-licensed
> verified-delivery settlement layer for agent-to-agent work
> (github.com/neerajprajapati0320/agenttrust-protocol). It is a
> simulated-escrow MVP; before any real-money phase I want an
> independent review of the mandate signing, evidence chain, verifier
> sandboxing and API surface. Scope and known limits are documented in
> docs/SECURITY_REVIEW_PREP.md and docs/THREAT_MODEL.md. Would you be
> open to reviewing, and what would you need from me?
>
> — Neeraj Prajapati

## Who to ask (owner picks; nobody contacted yet)

- Agent-framework / MCP developer communities (contributors first).
- Payment-infrastructure engineers familiar with Razorpay Route.
- Security reviewers who publish open-source audit reports.
- AP2 / ERC-8004 / x402 implementers for standards-mapping feedback.
