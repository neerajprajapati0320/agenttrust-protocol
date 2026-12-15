# Protocol

## Smart Mandate schema (v1.0)

The mandate body is canonical JSON (sorted keys, `separators=(",", ":")`,
UTF-8). Both parties sign the canonical bytes with Ed25519. Signatures live
outside the body, keyed by agent id.

| Field | Type | Notes |
| --- | --- | --- |
| `version` | string | `"1.0"` |
| `mandate_id` | string | `mandate_<uuid4hex>` |
| `buyer_agent_id` / `seller_agent_id` | string | Derived from public keys: `agent_<sha256(pubkey)[:24]>` |
| `buyer_principal` / `seller_principal` | string | Legal person/company liable for each agent |
| `title` | string | Human-readable deal title |
| `deliverables` | string[] | Non-empty |
| `acceptance_criteria` | string[] | Non-empty, human-readable |
| `acceptance_bundle_hash` | string | SHA-256 of the canonical test-bundle map `{path: content}` |
| `amount_minor` | int | Positive integer minor units (paise/cents) |
| `currency` | string | ISO 4217 alpha-3 |
| `deadline` | string | ISO-8601 UTC |
| `dispute_window_hours` | int | Window to dispute after submission |
| `timeout_default` | string | `refund` \| `release` \| `dispute` |
| `nonce` | string | 16 random bytes, hex — replay protection |
| `created_at` / `expires_at` | string | ISO-8601 UTC |
| `signatures` | map | `{agent_id: base64 Ed25519 signature}` (outside signed body) |

Verification: recompute canonical bytes from the body and check both
signatures against the parties' public keys. Changing any field — amount,
deadline, bundle hash — fails verification.

## Bundle hashing

Deliverables and acceptance tests are `{relative_path: text_content}` maps.
The bundle hash is SHA-256 over the canonical JSON of the sorted map, so it
commits to file names and contents. Path traversal (`../`) is rejected when
bundles are materialized for verification.

## Deal state machine

```
DRAFT ──> FUNDED ──> IN_PROGRESS ──> SUBMITTED ──> VERIFYING ──> RELEASED ─┐
  │          │            │              │              ├────> REFUNDED ─┤
  │          │            │              │              └────> PARTIAL ──┤
  │          │            └──────────────┴──> DISPUTED ──> RELEASED/REFUNDED/PARTIAL
  │          └────> REFUNDED (funded cancel / timeout default)
  ├────> CANCELLED
  └────> EXPIRED
RELEASED / REFUNDED / PARTIAL ──> SETTLED (terminal)
```

- `RELEASED` / `REFUNDED` / `PARTIAL` record how money moved; `SETTLED` is
  terminal once the rail confirms. The simulated rail settles immediately.
- Funded deals past deadline with no submission follow the mandate's signed
  `timeout_default`.
- Every transition appends a countersigned flight-recorder event.

## Flight recorder events

Each event: `seq`, `deal_id`, `event_type`, `actor_agent_id`, `payload`,
`prev_hash`, `timestamp`, `event_hash` (SHA-256 of canonical JSON of the
preceding fields), and `signatures` over the event hash. Genesis
`prev_hash` is 64 zeroes.

Event types: `deal_created`, `funding_requested`, `funding_failed`,
`deal_funded`, `work_started`, `deliverable_submitted`,
`verification_started`, `verification_completed`, `dispute_raised`,
`dispute_scored`, `dispute_pending_human_appeal`, `settlement_decided`,
`deal_released`, `deal_refunded`, `deal_partial_split`, `deal_settled`,
`deal_expired`, `deal_cancelled`.

## Verification semantics

- The stored test bundle must hash to `acceptance_bundle_hash` before it
  runs; a mismatch aborts verification.
- Tests run with pytest in a fresh temp directory; deliverable modules are
  importable top-level (`import solution`).
- Zero collected tests never passes. Timeouts never pass.
- Result: per-test outcomes (`passed`/`failed`/`error`/`skipped`),
  pass fraction, deliverable and bundle hashes, duration, stdout tail.

## Dispute rubric

```
score = 0.8 * acceptance_test_pass_fraction + 0.2 * (1 if on time else 0)
score >= 0.95  -> full release
score <= 0.05  -> full refund
otherwise      -> partial split, seller share = round(score * 10000) bps
```

Seller amount is `amount_minor * bps // 10000`; the buyer receives the
remainder, so splits always sum to the escrowed amount. Deals above the
service's `human_appeal_threshold_minor` (default 100,000 minor units)
require `human_approved=True` before a disputed settlement executes.

## Evidence bundle

`get_evidence(deal_id)` returns: `simulated` flag and notice, state/outcome,
full mandate + `mandate_hash` + `mandate_signatures_valid`, agent public
identities, deliverable hash and file list, verification result, dispute
record, all recorder events, `chain_head_hash`, `chain_valid` (hashes,
links, and signatures recomputed), ledger entries for the deal, and the
remaining escrow balance.

## Idempotency

`create_deal`, `fund_deal`, `submit_deliverable`, `verify_deal`, and
`raise_dispute` accept an idempotency key. Replaying the same key for the
same operation returns the stored result without re-executing; reusing a
key for a different operation raises `IdempotencyConflictError`.
