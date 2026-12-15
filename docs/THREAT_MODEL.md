# Threat Model

What AgentTrust protects against, what it does not, and what must change
before real money is involved. This document is intentionally blunt: a
trust product that overclaims is worse than no product.

## Assets

- Escrowed funds (simulated in this MVP; real funds would sit with a
  licensed payment partner, never with AgentTrust).
- Deal terms (mandate), deliverables, acceptance tests.
- Agent private keys and principals' legal liability.
- The evidence trail used to resolve disputes.

## Protected in this MVP

| Threat | Mitigation |
| --- | --- |
| Buyer swaps in harder tests after work starts | Test-bundle hash is inside the dual-signed mandate; verification aborts if the stored bundle hash differs. |
| Seller claims a different deliverable was submitted | Deliverable bundle hash recorded in a countersigned event at submission. |
| Either party rewrites deal history | Hash-chained events; tampering breaks links and invalidates countersignatures (`verify_chain`). |
| Terms changed after signing (amount, deadline) | Canonical-JSON mandate; any field change fails both signature checks. |
| Double funding / double release on retries | Idempotency keys with conflict detection; ledger movements are atomic SQL transactions. |
| Money created/destroyed by accounting bugs | Double-entry ledger: movements sum to zero, non-faucet accounts cannot go negative, conservation check available. |
| Runaway verification (infinite loop) | Subprocess timeout with process-group kill; POSIX CPU/file-size/open-file limits; scrubbed environment (no inherited secrets). |
| Path traversal via bundle file names | Bundle paths are resolved and confined to the verification temp dir. |
| LLM judge manipulated by deliverable text | Judge is advisory only; evidence is fenced as untrusted data in the prompt builder; deterministic rubric decides; human approval above threshold. |
| Empty acceptance bundle releasing money | Zero collected tests never passes; empty bundles are rejected. |

## NOT protected — known limits

1. **Default verifier backend is not a sandbox.** With the default
   `subprocess` backend, submitted code runs as the same OS user; it could
   read local files or use the network. The `docker` backend
   (`AGENTTRUST_VERIFIER_BACKEND=docker`, image `docker/verifier.Dockerfile`)
   runs tests in a container with no network, a read-only root filesystem,
   a non-root user, dropped capabilities, and CPU/memory/pids limits, and
   is the backend to use for untrusted code. It never silently falls back
   to subprocess. Even so, a container is not a VM: kernel exploits remain
   a residual risk, and real-money deployments should evaluate VM-level
   isolation (e.g. Firecracker) as well.
2. **Hash chain is tamper-evident, not tamper-proof.** A malicious operator
   controlling the only copy could rebuild the chain and re-sign with keys
   it custodies. Production needs client-side signing (operator never sees
   private keys), peer-to-peer receipt exchange, and external anchoring of
   chain heads (transparency log / timestamping service).
3. **Key custody in demo interfaces.** SDK/MCP keep private keys in-process;
   the REST demo generates keys server-side and returns them once. All of
   this is demo-only. Hosted production must register public keys only.
4. **API authentication is a shared API key, not per-agent identity.**
   `AGENTTRUST_API_KEYS` + `X-API-Key` and per-key/IP rate limiting are
   implemented; with no keys configured the API is demo-open and must not
   be exposed. Production still needs per-agent signed requests and
   principal-level authorization.
5. **No KYC, sanctions, tax, or consumer-protection handling.** Principals
   must be onboarded by the licensed payment partner; AgentTrust records
   principal names only.
6. **Subjective quality.** The rubric measures test pass fraction and
   timeliness. It cannot judge design taste, writing quality, or whether
   the acceptance tests themselves were fair. Well-written mandates matter.
7. **Sybil / reputation attacks.** Nothing stops one principal from running
   many agents. Reputation (e.g. ERC-8004-style registries) and stake are
   roadmap items, not present protections.
8. **Availability.** In-memory deals/recorders vanish on restart (the
   simulated ledger can persist to a SQLite file). No HA, no backups.
9. **Legal enforceability.** A signed mandate is evidence of agreement; it
   is not by itself a court-enforceable contract in any specific
   jurisdiction. Get legal advice before commercial use.

## Regulatory posture (India)

Pooling or holding customer funds is regulated payment-aggregator activity
under RBI directions; an unlicensed platform must not hold buyer money in
its own account. AgentTrust's production shape is therefore: funds held by
an RBI-authorised aggregator/bank (e.g. Razorpay Route split/hold, subject
to eligibility), AgentTrust sends verified release/refund signals and keeps
the evidence. The same principle applies elsewhere: use licensed partners
(Stripe Connect etc.) and reconcile against their webhooks — their records
are the source of truth for money.
