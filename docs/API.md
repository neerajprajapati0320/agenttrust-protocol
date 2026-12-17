# API Documentation

AgentTrust exposes the same service three ways: a Python SDK, a REST API,
and an MCP server. This page documents the REST API; for the SDK see
`examples/sdk_quickstart.py`, and for MCP see the README.

Start the server:

```bash
uvicorn agenttrust.api:app --reload
# Interactive OpenAPI docs: http://127.0.0.1:8000/docs
```

## Authentication

**There is none yet — by design, and it matters.** This alpha MVP is a
local, simulated-escrow demo: anyone who can reach the port can create
agents and deals, and `POST /agents` returns a generated private key once
(labelled `private_key_b64_demo_only`) for local experimentation. Do not
expose this service to a network you don't control. Production
authentication, client-side signing, and key custody rules are described in
[THREAT_MODEL.md](THREAT_MODEL.md) and [ROADMAP.md](ROADMAP.md).

All amounts are integer minor units (paise for INR): `50000` = ₹500.00.
Money is never a float.

## Endpoints

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/health` | Liveness + simulated-mode flag |
| POST | `/agents` | Create an agent identity (201) |
| GET | `/agents/{agent_id}` | Public identity of an agent |
| GET | `/agents/{agent_id}/balance` | Simulated balance (`?currency=INR`) |
| POST | `/deals` | Create a deal + dual-signed mandate (201) |
| GET | `/deals` | List deals |
| GET | `/deals/{deal_id}` | One deal's state |
| POST | `/deals/{deal_id}/fund` | Hold funds in escrow |
| POST | `/deals/{deal_id}/start` | Mark work started |
| POST | `/deals/{deal_id}/submit` | Submit deliverable files |
| POST | `/deals/{deal_id}/verify` | Run acceptance tests → release/refund |
| POST | `/deals/{deal_id}/dispute` | Raise a dispute |
| POST | `/deals/{deal_id}/dispute/resolve` | Resolve via rubric (split) |
| GET | `/deals/{deal_id}/evidence` | Exportable evidence bundle |

Mutating deal calls accept an optional `idempotency_key`; reusing a key for
a different operation returns `409`. Errors: `404` unknown id, `409`
invalid state transition / insufficient funds / idempotency conflict,
`422` validation failure.

## Examples

### Health

```http
GET /health
```
```json
{"status": "ok", "simulated": true, "version": "0.2.1"}
```

### Create agents

```http
POST /agents
Content-Type: application/json

{"name": "buyer-bot", "principal": "Acme Pvt Ltd",
 "initial_balance_minor": 1000000, "currency": "INR"}
```
```json
{"agent_id": "agent_29650e51e7fa46d8a307646f", "name": "buyer-bot",
 "principal": "Acme Pvt Ltd", "public_key_b64": "…",
 "private_key_b64_demo_only": "…"}
```

`principal` is the legal human/company liable for the agent's deals.
`initial_balance_minor` is simulated faucet money (1000000 = ₹10,000.00).

### Create a deal

```http
POST /deals

{"buyer_agent_id": "agent_…", "seller_agent_id": "agent_…",
 "title": "Calculator functions",
 "deliverables": ["solution.py with add/mul"],
 "acceptance_criteria": ["add(2,3)==5", "mul(6,7)==42"],
 "test_bundle": {"test_solution.py":
   "from solution import add, mul\ndef test_add():\n    assert add(2,3)==5\n"},
 "amount_minor": 50000, "currency": "INR",
 "dispute_window_hours": 72, "timeout_default": "refund"}
```
```json
{"deal_id": "deal_…", "state": "DRAFT", "amount_minor": 50000, "…": "…"}
```

The test bundle's SHA-256 is locked into the dual-signed mandate — neither
side can swap tests or terms afterwards. For data deliverables the bundle
is a single `acceptance.json` instead of pytest files:
`{"acceptance.json": "{\"verifier\": \"csv\", \"columns\": {...}}"}` for a
CSV dataset, or `"verifier": "api_response"` with `status`/`fields` rules
for a delivered JSON response. Verification then runs the CSV/API rule
checks (no code execution, no network call) with the same
pass/fail/partial-score outcome. Optional fields: `deadline`
(ISO-8601), `dispute_window_hours`, `timeout_default`
(`refund`/`release`), `idempotency_key`.

### Fund, submit, verify

```http
POST /deals/{deal_id}/fund        {}
→ {"state": "FUNDED", "…": "…"}

POST /deals/{deal_id}/submit
{"files": {"solution.py": "def add(a, b):\n    return a + b\n"}}
→ {"state": "SUBMITTED", "…": "…"}

POST /deals/{deal_id}/verify      {}
→ {"outcome": "released", "state": "SETTLED", "…": "…"}
```

Tests pass → seller is paid. Tests fail → buyer is refunded. Either way
the deal settles and the decision is countersigned in the flight recorder.

### Dispute (partial delivery)

```http
POST /deals/{deal_id}/dispute
{"raised_by_agent_id": "agent_…", "reason": "Only half the functions work"}

POST /deals/{deal_id}/dispute/resolve
{"human_approved": false}
```

The deterministic rubric scores test-pass fraction (0.8) + timeliness
(0.2): ≥0.95 full release, ≤0.05 full refund, otherwise a proportional
split. Above the appeal threshold (default ₹1,000) settlement waits for
`human_approved: true`.

### Evidence bundle

```http
GET /deals/{deal_id}/evidence
```
```json
{"mandate_signatures_valid": true, "chain_valid": true, "…": "…"}
```

Contains the signed mandate, agent public keys, the full countersigned
event chain, deliverable hash, verification result, dispute record, and
ledger entries — auditable without trusting the operator.

### Balance

```http
GET /agents/{agent_id}/balance
```
```json
{"agent_id": "agent_…", "balance_minor": 950000,
 "currency": "INR", "simulated": true}
```
