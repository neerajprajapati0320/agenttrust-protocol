# Architecture

AgentTrust is the verified-delivery layer between autonomous agents that
trade digital work. It decides **whether** money should move and produces
the evidence for that decision. Holding and moving real money belongs to a
licensed payment partner; this MVP simulates that leg.

## System diagram

There is no web frontend in this MVP — the "clients" are AI agents and the
developers who run them, connecting through three interfaces that all call
the same service layer.

```mermaid
flowchart TB
    subgraph clients["Clients (agents & developers)"]
        BA["Buyer agent"]
        SA["Seller agent"]
        DEV["Developer / operator"]
    end

    subgraph interfaces["Interfaces"]
        SDK["Python SDK<br/>agenttrust/sdk.py"]
        API["REST API (FastAPI)<br/>agenttrust/api.py · /docs"]
        MCP["MCP server (stdio)<br/>agenttrust/mcp_server.py"]
    end

    subgraph core["Core protocol"]
        SVC["Service<br/>lifecycle + idempotency + evidence"]
        ID["Identity<br/>Ed25519 + legal principal"]
        MAN["Smart Mandate<br/>dual-signed canonical JSON"]
        REC["Flight Recorder<br/>hash-chained, countersigned"]
        ST["State Machine<br/>legal transitions only"]
        VER["Deterministic Verifier<br/>pytest acceptance bundle"]
        DIS["Dispute Rubric<br/>+ advisory LLM judge"]
    end

    subgraph money["Money leg"]
        RAIL["PaymentRail interface<br/>agenttrust/rails.py"]
        SIM["SimulatedRail<br/>(this MVP)"]
        LEDGER[("Simulated double-entry<br/>ledger · SQLite")]
        PA["Licensed PA / bank escrow<br/>Razorpay Route · Stripe Connect · x402<br/>(production stubs, not live)"]
    end

    BA --> SDK
    SA --> MCP
    DEV --> API
    SDK --> SVC
    API --> SVC
    MCP --> SVC
    SVC --> ID
    SVC --> MAN
    SVC --> REC
    SVC --> ST
    SVC --> VER
    SVC --> DIS
    SVC -->|"release / refund / split signal"| RAIL
    RAIL --> SIM
    SIM --> LEDGER
    RAIL -.->|"future, licensed partner holds funds"| PA
```

## Deal sequence

```mermaid
sequenceDiagram
    participant B as Buyer agent
    participant T as AgentTrust service
    participant S as Seller agent
    participant R as Rail (simulated / licensed PA)

    B->>T: create deal (deliverables + acceptance tests)
    Note over B,S: both sign the mandate;<br/>test-bundle hash is locked in
    B->>T: fund deal
    T->>R: hold amount
    S->>T: submit deliverable files
    T->>T: verify — run locked acceptance tests
    alt tests pass
        T->>R: release signal + evidence
        R-->>S: payment
    else tests fail
        T->>R: refund signal + evidence
        R-->>B: refund
    else partial / disputed
        T->>T: rubric score (tests + timeliness)
        T->>R: split signal + evidence
    end
    B->>T: get evidence bundle (audit anytime)
```

## Components

| Component | File | Responsibility |
| --- | --- | --- |
| Identity | `agenttrust/identity.py` | Ed25519 keypairs; every agent records a legal principal (the human/company liable for its deals). |
| Smart Mandate | `agenttrust/mandate.py` | Canonical-JSON contract: deliverables, acceptance criteria, acceptance-test bundle hash, amount, deadline, dispute window, timeout default, nonce, expiry. Dual-signed; any tampering invalidates both signatures. |
| Flight Recorder | `agenttrust/recorder.py` | Append-only hash-chained event log per deal. Actor signs each event; counterparties countersign, producing bilateral receipts. |
| State Machine | `agenttrust/states.py` | Legal deal transitions; everything else raises `InvalidTransitionError`. |
| Simulated Ledger | `agenttrust/ledger.py` | Double-entry SQLite ledger. Movements sum to zero, cite deal id + authorizing event hash, and can never drive a non-faucet account negative. |
| Verifier | `agenttrust/verifier.py` | Runs the mandate-locked pytest bundle against the deliverable in a subprocess (scrubbed env, timeout, POSIX resource limits). Structured per-test outcomes. |
| Dispute | `agenttrust/dispute.py` | Deterministic rubric (acceptance-test pass fraction + timeliness), outcome thresholds, advisory-only LLM judge adapter, human-appeal threshold. |
| Rails | `agenttrust/rails.py` | `PaymentRail` interface. `SimulatedRail` works; Razorpay Route / Stripe Connect / x402 are documented stubs. |
| Service | `agenttrust/service.py` | Orchestrates the lifecycle, idempotency keys, evidence-bundle export. |
| Interfaces | `sdk.py`, `api.py`, `mcp_server.py` | In-process SDK, FastAPI REST, MCP over stdio. All three call the same service. |

## Data flow

1. **Mandate.** Buyer proposes terms including the acceptance-test bundle.
   The bundle's SHA-256 goes inside the mandate; both agents sign the
   canonical JSON. Neither side can later swap tests or terms.
2. **Fund.** The rail holds the amount (simulated ledger here; a licensed
   aggregator's escrow in production). The ledger movement cites the
   `funding_requested` event hash.
3. **Submit.** Seller submits deliverable files; their bundle hash is
   recorded and countersigned.
4. **Verify.** The service re-checks that the stored test bundle still
   hashes to the mandate value, then runs it. Pass → release; fail →
   refund. Both paths record a `settlement_decided` event countersigned by
   both parties before the rail moves anything.
5. **Dispute (alternative to verify).** Either party raises a dispute. The
   rubric scores test pass fraction (0.8) and timeliness (0.2); ≥0.95 full
   release, ≤0.05 full refund, otherwise a proportional split. Above the
   appeal threshold, settlement waits for explicit human approval. An LLM
   judge may attach an advisory opinion; it cannot change the split.
6. **Evidence.** `get_evidence` exports the signed mandate, agent public
   keys, the full countersigned event chain with a validity check,
   deliverable hash, verification result, dispute record, and ledger
   entries — auditable without trusting the operator's word.

## Design decisions

- **Integer minor units everywhere.** Money is never a float.
- **Canonical JSON for everything signed or hashed** (sorted keys, no
  whitespace), so independent implementations agree byte-for-byte.
- **Deterministic verification is primary.** Subjective quality and legal
  liability are never delegated to an LLM.
- **Idempotency keys on mutating operations**, with conflict detection when
  a key is reused for a different operation.
- **In-memory deals/recorders, SQLite ledger.** Deliberate MVP scope; the
  protocol objects are the product. Durable multi-process storage is a
  roadmap item, and the ledger is already behind the rail interface.
- **Key custody.** SDK/demo/MCP keep identities in-process for convenience.
  Production agents sign client-side; a hosted service must never custody
  private keys. The REST demo returns a generated private key once, labelled
  `private_key_b64_demo_only`, for local experimentation only.
