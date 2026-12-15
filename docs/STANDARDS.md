# Standards alignment — exact claims, no overclaim

Checked 2026-12-15 against primary sources. This document states
precisely what AgentTrust aligns with, what it merely maps to, and what
it does **not** claim.

## IETF Agent Audit Trail (AAT)

- **What it is:** `draft-sharif-agent-audit-trail`, an individual
  Internet-Draft (revision -07 read for this mapping; later revisions
  exist). It is **not an RFC and not an adopted IETF standard** —
  Internet-Drafts are work in progress.
  Source: https://datatracker.ietf.org/doc/draft-sharif-agent-audit-trail/07/
- **What we do:** `agenttrust.standards.export_aat_records(bundle)` maps
  each flight-recorder event to a record carrying all of the draft's
  mandatory fields (`record_id`, `timestamp`, `agent_id`, `principal`,
  `agent_version`, `session_id`, `action_type`, `action_detail`,
  `outcome`, `trust_level`, `parent_record_id`, `prev_hash`,
  `record_phase`), with `parent_record_id`/`prev_hash` chaining.
- **Known deviations (not conformance):**
  - `trust_level` is reported as `L1` (self-signed identity) — honest,
    since no trust authority attests our agents.
  - AAT's signature envelope is ECDSA P-256; AgentTrust signs with
    Ed25519, so signatures ride inside `action_detail.signatures_ed25519`
    instead of the AAT `signature` field.
  - `record_id`/`session_id` are deterministic UUIDv5 values derived
    from the event hash / deal id (draft says UUIDv4); determinism makes
    re-export stable.
  - `record_phase` is always `post_execution`; we do not yet do AAT
    pre-execution recording.

## DRS (Delegation Receipt Standard)

- **What it is:** a proposed delegation-receipt protocol with a
  reference implementation, self-described as a research project — not
  a formal standards-body standard. Sources:
  https://github.com/OkeyAmy/DRS · https://okeyamy.github.io/DRS/
- **Relationship:** DRS proves *who authorized* an agent to act;
  AgentTrust proves *whether delivered work met acceptance criteria*
  before settlement. Complementary, not competing. No DRS export is
  implemented; the mandate's `authority_ref` equivalent in our AAT
  export points at the mandate id.

## Google AP2 (Agent Payments Protocol)

- **What it is:** Google's open protocol (announced Sep 2025, v0.2 Apr
  2026, governance donated to the FIDO Alliance) for proving a human
  authorized an agent purchase, via Checkout and Payment Mandates
  (open = constraints, closed = one exact transaction) as verifiable
  credentials.
- **What "AP2-compatible" means here — exactly this, no more:**
  `agenttrust.standards.export_ap2_mandates(mandate)` produces an
  AP2-*shaped* JSON view, and `import_ap2_mandates` reads it back.
  It is **not** a signed AP2 verifiable credential, uses no AP2
  credential format or proof suite, and has not been tested against an
  AP2 verifier.

### Field-by-field mapping

| Smart Mandate field | AP2 equivalent | Match? |
| --- | --- | --- |
| `amount_minor` + `currency` | Payment Mandate `payment_amount` | Yes — exact amount, minor units |
| `seller_principal` | Payment Mandate `payee`; Checkout `allowed_merchants` | Yes |
| `deliverables` | Checkout `line_items[].description` | Partial — AP2 items are priced cart lines; ours are unpriced work descriptions |
| `expires_at` | Mandate `exp` | Yes |
| `mandate_hash()` | Checkout `checkout_hash` / Payment `transaction_id` | Analogous — hash binding the two views |
| `buyer_principal` | (authorizing user) | Partial — AP2 binds a human via credential; ours names a legal principal string |
| `acceptance_criteria` | — | **No AP2 equivalent** (verified-delivery gap) |
| `acceptance_bundle_hash` | — | **No AP2 equivalent** |
| `deadline`, `dispute_window_hours`, `timeout_default` | — | **No AP2 equivalent** |
| `nonce` | replay protection exists in AP2 credentials | Analogous |
| Dual Ed25519 signatures | Verifiable-credential proofs | Different mechanism — not interoperable as-is |

## ERC-8004

Identity/reputation/validation registries on-chain. AgentTrust has an
interface adapter (`agenttrust.erc8004`) with an in-memory mock for
tests; real registry calls need a wallet, RPC endpoint and gas, which
are deployment decisions for the operator — see docs/ROADMAP.md.
