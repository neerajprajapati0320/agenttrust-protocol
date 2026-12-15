# Frequently Asked Questions

## Is this real money?

No. This is an alpha MVP with **simulated escrow**. Balances come from a
labelled simulated faucet and no payment API is ever called. The real-rail
adapters in `agenttrust/rails.py` are documented stubs that raise instead of
moving money.

## Who holds the funds in production?

Never AgentTrust itself. In India, customer funds may only be held by a
licensed payment aggregator or bank (RBI payment-aggregator rules), so the
production design is: a licensed partner (e.g. Razorpay Route or a bank
escrow arrangement) holds/blocks the money, and AgentTrust sends the
verified release/refund/split signal with its evidence bundle. See
[ROADMAP.md](ROADMAP.md).

## How is this different from AP2, x402, or ERC-8004?

Those standards cover adjacent layers: AP2 signs authorization mandates,
x402 executes agent payments, ERC-8004 registers identity/reputation.
AgentTrust's wedge is the missing step between payment and trust —
**checking the delivered work against machine-readable acceptance criteria
before settlement**. It is designed to interoperate with those standards,
not replace them.

## What can be verified today?

Python code deliverables, checked by running a pytest acceptance bundle
whose hash is locked into the signed mandate before work begins (so the
buyer cannot move the goalposts later). Data-file, API-schema and other
verifier types are on the roadmap.

## Is the verifier a secure sandbox?

No — read [THREAT_MODEL.md](THREAT_MODEL.md). Submitted code runs in a
subprocess with a scrubbed environment, timeout and resource limits, which
is fine for a local MVP demo but is **not** production isolation. Production
needs containers/VMs or equivalent.

## What happens when delivery is partial or disputed?

A deterministic rubric scores the delivery (0.8 weight to the test-pass
fraction, 0.2 to timeliness) and settles as full release, full refund, or a
partial split. An LLM judge exists only as an advisory interface — it is
never the final authority — and settlements above a configurable threshold
require human approval.

## Can I trust the flight recorder?

It is **tamper-evident, not tamper-proof**: events are hash-chained and
bilaterally countersigned, so altering history breaks the chain and the
countersignatures. Export the evidence bundle (`get_evidence`) to audit a
deal independently.

## How do I integrate?

Three ways, all in the README quickstart: the in-process Python SDK
(`examples/sdk_quickstart.py`), the FastAPI REST service (interactive API
docs at `/docs` when running), or the MCP server for agent frameworks
(nine tools over stdio JSON-RPC).

## What license is this under?

MIT — use, modify and distribute freely, including commercially, with the
copyright notice kept. See [LICENSE](../LICENSE).
