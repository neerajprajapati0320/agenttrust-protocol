# API Reference (auto-generated)

Generated from docstrings by `scripts/generate_code_docs.py`.
For the REST API see [API.md](API.md).

## `agenttrust/__init__.py`

AgentTrust Protocol — verified-delivery settlement for agent-to-agent
digital work.

MVP status: simulated escrow only. No real money moves through this
package; real funds must be held by a licensed payment aggregator or bank.


## `agenttrust/api.py`

FastAPI REST service over AgentTrustService.

Run locally::

    uvicorn agenttrust.api:app --reload

Demo-mode key handling: ``POST /agents`` generates an Ed25519 identity
server-side and returns the private key exactly once so the demo flow can
dual-sign mandates. That is acceptable only for this simulated MVP. A hosted
production service must never custody agent private keys — agents sign
client-side and register only their public key.

### class `CreateAgentRequest`
### class `CreateDealRequest`
### class `IdempotentRequest`
### class `SubmitRequest`
### class `DisputeRequest`
### class `ResolveDisputeRequest`
- `create_app(service)`

## `agenttrust/canonical.py`

Canonical JSON encoding and hashing.

Every signed or hashed structure in AgentTrust is first encoded as canonical
JSON: keys sorted, no insignificant whitespace, UTF-8. Two parties that build
the same logical object therefore produce byte-identical input for hashing
and signing, regardless of dict insertion order.

- `canonical_json(obj)` — Encode ``obj`` as deterministic canonical JSON bytes.
- `sha256_hex(data)`
- `hash_object(obj)` — SHA-256 of the canonical JSON encoding of ``obj``.
- `hash_file_bundle(files)` — Hash a bundle of named text files (acceptance tests or a deliverable).

## `agenttrust/dispute.py`

Dispute handling: deterministic rubric first, AI judge advisory only.

Design rule (see the v2 review): an LLM is never the final authority over
money. Disputes are scored by a deterministic rubric over structured facts
(acceptance-test pass fraction, timeliness). An LLM judge may be plugged in
through :class:`LLMJudgeAdapter` to produce an *advisory* opinion, and any
deal above a configurable amount threshold requires explicit human approval
before a disputed settlement executes.

Prompt-injection guard: deliverables, logs, and dispute reasons are
untrusted input. If an LLM judge is ever wired up, evidence is passed as
delimited data with an explicit instruction to ignore instructions inside
it, the judge returns a fixed-schema score, and the deterministic rubric —
not the model — decides the split.

### class `RubricCriterion`
- `to_dict()`
- `rubric_score(criteria)` — Weighted average of criterion scores, in [0, 1].
- `outcome_for_score(score)` — Map a rubric score to (outcome, seller_share_basis_points).
### class `Dispute`
- `to_dict()`
### class `LLMJudgeAdapter` — Interface for an optional advisory LLM judge.
- `judge(evidence)`
### class `StubLLMJudge` — Default adapter: no model configured, no API key, no network call.
- `judge(evidence)`
- `build_judge_prompt(evidence)` — Build a prompt that treats evidence strictly as data.

## `agenttrust/errors.py`

Typed errors raised by the AgentTrust protocol core.

### class `AgentTrustError` — Base class for all AgentTrust errors.
### class `ValidationError` — Input failed protocol validation.
### class `NotFoundError` — Referenced agent, deal, or dispute does not exist.
### class `InvalidTransitionError` — Deal state machine rejected a transition.
### class `InsufficientFundsError` — A debit would drive a non-faucet account negative.
### class `SignatureError` — A signature is missing or does not verify.
### class `IdempotencyConflictError` — An idempotency key was reused for a different operation.
### class `RailNotConfiguredError` — A payment-rail adapter stub was called without a real integration.

## `agenttrust/identity.py`

Ed25519 agent identity.

An agent is not a legal person. Every identity therefore records a
``principal`` — the human or company legally responsible for the agent's
deals. In production the principal completes KYC with the payment provider,
sets spending caps, and can revoke the agent's key. The MVP records the
principal name and leaves KYC to the licensed payment partner.

- `agent_id_for_public_key(public_key_b64)` — Stable agent id derived from the public key (never from a name).
### class `AgentIdentity` — An agent's signing identity. ``private_key`` is None for verify-only
- `agent_id()`
- `generate(cls, name, principal)`
- `from_public_key(cls, name, principal, public_key_b64)`
- `sign(data)`
- `verify(data, signature_b64)`
- `public_dict()`
- `save(path)` — Save identity (including private key) to a JSON file.
- `load(cls, path)`
- `verify_signature(public_key_b64, data, signature_b64)` — Verify an Ed25519 signature; returns False instead of raising.

## `agenttrust/ledger.py`

SIMULATED escrow ledger — double-entry, SQLite, no real money.

This ledger exists so the protocol can be developed and demonstrated end to
end without touching real funds. Every movement is a pair of entries that
sum to zero (debit one account, credit another), tied to a deal id and the
flight-recorder event hash that authorized it.

Invariants enforced on every write:
  * No account except the labelled simulated faucet may go negative.
  * Entries of a transaction always sum to zero (conservation of funds).
  * A movement either commits completely or not at all (SQL transaction).

In production AgentTrust must never hold customer money itself. In India,
pooling/holding customer funds is the regulated business of an
RBI-authorised payment aggregator or a bank; AgentTrust would send a
verified release/refund *signal* to that licensed partner, whose records —
not this ledger — are the source of truth for money.

- `agent_account(agent_id)`
- `escrow_account(deal_id)`
### class `SimulatedLedger` — Double-entry ledger over SQLite. Amounts are integer minor units.
- `fund_agent(agent_id, amount_minor, currency)` — Top up an agent from the simulated faucet. Demo money only.
- `hold(deal_id, buyer_agent_id, amount_minor, currency, event_hash)` — Move buyer funds into the deal's escrow account.
- `release(deal_id, seller_agent_id, amount_minor, currency, event_hash)`
- `refund(deal_id, buyer_agent_id, amount_minor, currency, event_hash)`
- `partial_split(deal_id, buyer_agent_id, seller_agent_id, seller_amount_minor, buyer_amount_minor, currency, event_hash)` — Split the escrowed amount between seller and buyer atomically.
- `balance(account_id, currency)`
- `agent_balance(agent_id, currency)`
- `escrow_balance(deal_id, currency)`
- `entries_for_deal(deal_id)`
- `conservation_check()` — True if every currency's entries sum to zero (nothing created or
- `close()`

## `agenttrust/mandate.py`

The Smart Mandate: a machine-readable, dual-signed deal contract.

Before any money is held, buyer and seller agents sign the same canonical
JSON document containing the deliverables, the acceptance criteria, the hash
of the acceptance-test bundle, price, deadline, dispute window, and what
happens on timeout. Because the test-bundle hash is inside the signed
mandate, neither side can move the goalposts after work starts.

### class `Mandate`
- `validate()`
- `body()` — The signed content: everything except the signatures themselves.
- `canonical_bytes()`
- `mandate_hash()`
- `sign(identity)`
- `verify_party(agent_id, public_key_b64)`
- `verify_both(buyer_public_key_b64, seller_public_key_b64)` — True only if both parties signed exactly this mandate body.
- `is_expired(at)`
- `deadline_passed(at)`
- `to_dict()`
- `from_dict(cls, data)`

## `agenttrust/mcp_server.py`

MCP server over stdio (JSON-RPC 2.0, newline-delimited).

Implemented with the standard library only, so the protocol surface can be
read and audited in one file and cannot break because an SDK changed.
Supports the MCP lifecycle methods an agent host needs:

  * ``initialize`` / ``notifications/initialized`` / ``ping``
  * ``tools/list``
  * ``tools/call`` for the AgentTrust tools below

Run it as an MCP server command::

    python -m agenttrust.mcp_server

Set ``AGENTTRUST_DB`` to a file path to persist the simulated ledger across
restarts (deals/recorders are in-memory in this MVP). All money is
simulated; the tools say so in their descriptions so a calling agent cannot
mistake this for a real payment rail.

### class `MCPServer`
- `call_tool(name, arguments)`
- `handle(message)` — Handle one JSON-RPC message; returns None for notifications.
- `serve(stdin, stdout)`
- `main()`

## `agenttrust/rails.py`

Payment-rail adapters: how verified outcomes move (simulated) money.

AgentTrust's job is to decide *whether* money should move and to produce the
evidence for that decision. Holding and moving real customer funds is the
job of a licensed payment partner — in India, an RBI-authorised payment
aggregator or bank. AgentTrust must never pool customer money in its own
account.

The MVP ships one working rail, :class:`SimulatedRail`, backed by the
double-entry simulated ledger. The Razorpay Route / Stripe Connect / x402
classes below are documented stubs: they define the integration surface and
raise instead of pretending to move money. No real API calls, no keys.

### class `RailResult`
- `to_dict()`
### class `PaymentRail` — Interface every settlement rail implements.
- `hold(deal_id, buyer_agent_id, amount_minor, currency, event_hash, idempotency_key)`
- `release(deal_id, seller_agent_id, amount_minor, currency, event_hash, idempotency_key)`
- `refund(deal_id, buyer_agent_id, amount_minor, currency, event_hash, idempotency_key)`
- `partial_split(deal_id, buyer_agent_id, seller_agent_id, seller_amount_minor, buyer_amount_minor, currency, event_hash, idempotency_key)`
### class `SimulatedRail` — Working rail over the simulated ledger. Demo money only.
- `hold(deal_id, buyer_agent_id, amount_minor, currency, event_hash, idempotency_key)`
- `release(deal_id, seller_agent_id, amount_minor, currency, event_hash, idempotency_key)`
- `refund(deal_id, buyer_agent_id, amount_minor, currency, event_hash, idempotency_key)`
- `partial_split(deal_id, buyer_agent_id, seller_agent_id, seller_amount_minor, buyer_amount_minor, currency, event_hash, idempotency_key)`
### class `RazorpayRouteRail` — India-first fiat rail (planned).
### class `StripeConnectRail` — International fiat rail (planned).
### class `X402Rail` — Crypto micropayment rail (planned).

## `agenttrust/recorder.py`

Flight recorder: append-only, hash-chained, countersigned event log.

Every deal event (created, funded, submitted, verified, disputed, settled)
is appended with the hash of the previous event and countersigned by the
parties. Rewriting history breaks the chain and invalidates the signatures,
which makes the log *tamper-evident*.

Honest limit: a hash chain stored by one operator is not *tamper-proof* —
the operator could rebuild the whole chain. Production deployments should
anchor chain heads externally (a transparency log or timestamping service)
and exchange signed receipts peer-to-peer so neither side depends on the
operator's copy. See docs/THREAT_MODEL.md.

### class `Event`
- `hash_input()`
- `compute_hash()`
- `to_dict()`
- `from_dict(cls, data)`
### class `FlightRecorder` — One recorder per deal. Events are append-only by construction: the
- `events()`
- `head_hash()`
- `append(event_type, actor, payload, countersigners)`
- `verify_chain(public_keys, events)` — Recompute every hash, link, and (if keys given) signature.
- `export()`

## `agenttrust/sdk.py`

In-process Python SDK: the simplest way to embed AgentTrust.

Example::

    client = AgentTrustClient()
    buyer = client.create_agent("buyer-bot", "Acme Pvt Ltd", balance_minor=100_000)
    seller = client.create_agent("seller-bot", "Dev Studio", balance_minor=0)
    deal = client.create_deal(...)
    client.fund_deal(deal["deal_id"])
    client.submit_deliverable(deal["deal_id"], {"solution.py": "..."})
    result = client.verify_deal(deal["deal_id"])  # releases or refunds

All money is simulated in this MVP.

### class `AgentTrustClient`
- `create_agent(name, principal, balance_minor, currency)`
- `register_agent(identity)`
- `balance(agent_id, currency)`
- `fund_agent(agent_id, amount_minor, currency)`
- `create_deal()`
- `fund_deal(deal_id, idempotency_key)`
- `start_work(deal_id)`
- `submit_deliverable(deal_id, files, idempotency_key)`
- `verify_deal(deal_id, idempotency_key)`
- `raise_dispute(deal_id, raised_by_agent_id, reason, idempotency_key)`
- `resolve_dispute(deal_id, human_approved)`
- `get_deal(deal_id)`
- `get_evidence(deal_id)`

## `agenttrust/service.py`

AgentTrustService: orchestrates mandate, recorder, ledger, verifier,
disputes, and the payment rail into the deal lifecycle.

The service keeps deals and flight recorders in memory and money movements
in the (simulated) ledger. That is deliberate MVP scope: the protocol
objects — signed mandates, hash-chained receipts, evidence bundles — are
the product; durable multi-process storage is a roadmap item.

Key custody note: for the in-process SDK/demo/MCP, agent identities
(including private keys) live in this process so deals can be dual-signed
conveniently. In production each agent signs client-side with its own key
and the service only ever sees public keys and signatures. Never build a
hosted version that custodies users' private keys.

### class `Deal`
- `to_dict()`
### class `AgentTrustService`
- `register_agent(identity)`
- `create_agent(name, principal, initial_balance_minor, currency)`
- `get_agent(agent_id)`
- `agent_balance(agent_id, currency)`
- `fund_agent(agent_id, amount_minor, currency)` — Simulated top-up from the faucet. Demo money only.
- `create_deal(buyer_agent_id, seller_agent_id, title, deliverables, acceptance_criteria, test_bundle, amount_minor, currency, deadline, dispute_window_hours, timeout_default, idempotency_key)`
- `get_deal(deal_id)`
- `list_deals()`
- `fund_deal(deal_id, idempotency_key)`
- `start_work(deal_id)`
- `submit_deliverable(deal_id, files, idempotency_key)`
- `verify_deal(deal_id, idempotency_key)` — Run acceptance tests; pass releases to seller, fail refunds buyer.
- `raise_dispute(deal_id, raised_by_agent_id, reason, idempotency_key)`
- `resolve_dispute(deal_id, human_approved)` — Score the dispute with the deterministic rubric and settle.
- `expire_deal(deal_id)` — Apply the mandate's timeout default after the deadline passes.
- `cancel_deal(deal_id)`
- `get_evidence(deal_id)` — Exportable evidence bundle: everything a third party needs to

## `agenttrust/states.py`

Deal state machine.

Happy path::

    DRAFT -> FUNDED -> IN_PROGRESS -> SUBMITTED -> VERIFYING
          -> RELEASED -> SETTLED

Failure / dispute paths::

    VERIFYING -> REFUNDED -> SETTLED        (acceptance tests failed)
    SUBMITTED/IN_PROGRESS -> DISPUTED
    DISPUTED  -> RELEASED | REFUNDED | PARTIAL -> SETTLED
    DRAFT     -> CANCELLED | EXPIRED        (never funded)
    FUNDED/IN_PROGRESS -> REFUNDED          (deadline timeout default)

RELEASED / REFUNDED / PARTIAL record *how* the money moved; SETTLED is the
terminal state once the rail confirms the movement. In the simulated MVP
settlement is immediate, so deals pass through the outcome state into
SETTLED in the same operation, with every step recorded in the flight
recorder.

### class `DealState`
- `can_transition(current, target)`
- `assert_transition(current, target)`

## `agenttrust/verifier.py`

Deterministic verifier: run the mandate's acceptance tests against the
submitted deliverable.

The deliverable and test bundle are written to a fresh temporary directory
and pytest runs in a subprocess with a scrubbed environment, a hard timeout,
and POSIX resource limits (CPU time, file size, open files) where available.

SECURITY HONESTY: subprocess isolation is NOT a production sandbox. The
submitted code runs as the same OS user and could read files, open network
connections, or worse. Before verifying untrusted code with real money at
stake, run this inside a container/VM with no network, a read-only
filesystem, and dropped privileges. See docs/THREAT_MODEL.md.

### class `TestOutcome`
- `to_dict()`
### class `VerificationResult`
- `pass_fraction()`
- `to_dict()`
- `verify_deliverable(deliverable_files, test_files, timeout_seconds)` — Run ``test_files`` (a pytest bundle) against ``deliverable_files``.
