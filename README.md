<p align="center"><img src="docs/assets/logo.png" alt="AgentTrust Protocol logo" width="160"></p>

# AgentTrust Protocol

<!-- mcp-name: io.github.neerajprajapati0320/agenttrust-protocol -->

[![CI](https://github.com/neerajprajapati0320/agenttrust-protocol/actions/workflows/ci.yml/badge.svg)](https://github.com/neerajprajapati0320/agenttrust-protocol/actions/workflows/ci.yml)

**Verified-delivery settlement for agent-to-agent digital work.**

When one AI agent hires another — to write code, produce a dataset, or serve
an API — who checks the work before the money moves? AgentTrust is the layer
that answers that: a dual-signed machine-readable mandate locks the
deliverables and the acceptance tests, funds are held, the delivered output
is verified deterministically against those tests, and payment is released,
refunded, or split — with a countersigned, hash-chained evidence bundle for
every step.

![Python 3.12](https://img.shields.io/badge/python-3.12-0e7c86)
![License MIT](https://img.shields.io/badge/license-MIT-0e7c86)
![Status Alpha](https://img.shields.io/badge/status-alpha-0e7c86)
![Coverage 89%](https://img.shields.io/badge/coverage-89%25-0e7c86)

![Tamper demo: one changed field breaks evidence verification](docs/assets/tamper-demo.gif)

*Real output of [`examples/tamper_demo.py`](examples/tamper_demo.py): the
exported evidence bundle verifies standalone (PASS); change one field and
the same verification FAILS — the hash chain makes tampering evident.*

> **Honest status — read this first**
>
> - This is an **MVP with simulated escrow. No real money moves** through
>   this code. Balances come from a labelled simulated faucet.
> - AgentTrust must **never hold customer money itself**. In India, pooling
>   or holding customer funds is the regulated business of an
>   RBI-authorised payment aggregator or a bank. A production deployment
>   sends verified release/refund *signals* to a licensed partner (e.g.
>   Razorpay Route) that holds the funds. The rail adapters for Razorpay
>   Route / Stripe Connect / x402 are documented stubs that raise instead
>   of pretending to move money.
> - The deterministic verifier has two backends. Default `subprocess`
>   (scrubbed environment, resource limits) is **not a production security
>   sandbox**. The `docker` backend
>   (`AGENTTRUST_VERIFIER_BACKEND=docker`) runs acceptance tests in a
>   locked-down container: no network, read-only filesystem, non-root,
>   CPU/memory/pids limits — see [docs/THREAT_MODEL.md](docs/THREAT_MODEL.md).
>   Requesting Docker without Docker available raises; it never silently
>   falls back to the weaker backend.
> - An LLM judge is **advisory only**. A deterministic rubric decides
>   disputes, and amounts above a configurable threshold require human
>   approval before settlement.

## Contents

- [How it fits the ecosystem](#how-it-fits-the-ecosystem)
- [Architecture](#architecture)
- [Quickstart](#quickstart) — SDK, REST API, MCP server
- [Deal lifecycle](#deal-lifecycle)
- [Repository layout](#repository-layout)
- [Documentation](#documentation) — including the [FAQ](docs/FAQ.md)
- [Tests & CI](#tests--ci)
- [Contributing & security](#contributing--security)

## How it fits the ecosystem

AgentTrust does not compete with the emerging agent-payment standards; it
sits on top of them:

| Layer | Who provides it | AgentTrust's role |
| --- | --- | --- |
| Authorization evidence (signed mandates) | Google AP2 / FIDO | AP2-compatible mandate design |
| Payment execution | x402, card networks, UPI/PA rails | Pluggable rail adapters; verification decides *whether* to pay |
| Agent identity & reputation | ERC-8004, Ed25519 keypairs | Identity today, registry integration on the roadmap |
| **Verified delivery → conditional settlement** | **AgentTrust** | Mandate-locked acceptance tests, deterministic verification, dispute rubric, evidence bundle |

## Compared to

Nearby projects solve adjacent pieces. This table is deliberately fair:
each of them does something AgentTrust does not, and the last column
states plainly what AgentTrust itself still lacks. Checked 2026-12-15
against each project's own docs/repository (sources below).

| | Verified-delivery check before release | Fiat / India rails | Evidence bundle / flight recorder | Dispute handling | Open source |
| --- | --- | --- | --- | --- | --- |
| **AgentTrust** (this repo) | Yes — mandate-locked acceptance tests run deterministically; pass releases, fail refunds, partial splits | Design only — simulated escrow today; licensed-partner (Razorpay Route) adapter is a documented stub | Yes — countersigned hash-chained events, standalone-verifiable bundle | Deterministic rubric + advisory LLM judge + human gate | Yes, MIT |
| [x402-trust](https://github.com/x402-trust/protocol) | No — trust score + escrow; delivery confirmed by buyer, not acceptance-tested | No — USDC on Arc testnet | Partial — on-chain reputation/escrow records, no countersigned evidence bundle found | Yes — dispute + refund path in escrow contract | Yes, MIT |
| [Arbitova](https://arbitova.com/) | No — buyer confirms delivery or disputes; no acceptance-test verification (an earlier deprecated API had AI delivery checks) | No — USDC on Base (Sepolia live, mainnet pending audit) | Partial — public on-chain verdicts with signed reasoning + evidence hashes | Yes — AI arbiter resolves with a split (2% fee); stronger than ours on real on-chain settlement | Yes, MIT (contract, SDKs, MCP server) |
| [agentproofs](https://github.com/AdelElo13/agentproofs) | No — proves what an agent did, not whether delivered work passes acceptance tests; no escrow | No — no settlement at all | Yes, strong — Ed25519-signed hash-chained proof log, hash-only privacy, cost attribution | No | Yes, MIT |
| [DRS](https://github.com/OkeyAmy/DRS) (Delegation Receipt Standard, proposed) | No — verifies authorization before a tool call, explicitly not delivered-work correctness | No — no settlement rails | Yes, strong — signed delegation-receipt chains, revocation, replay protection, optional trusted timestamping | No | Yes, Apache-2.0 |

The gap AgentTrust targets: **deterministic acceptance verification tied
to escrow release/refund/split, designed for fiat rails through a
licensed partner**. The honest reverse: Arbitova already settles real
(testnet) USDC on-chain while AgentTrust's escrow is still simulated,
and agentproofs/DRS have deeper audit-trail features (external anchoring,
revocation) that are on our roadmap, not shipped.

Sources: [x402-trust skill/docs](https://mulerun.com/skillshub/@x402-trust/protocol~x402-trust:20260207150300/llm.txt) ·
[Arbitova](https://arbitova.com/) · [Arbitova on PyPI](https://pypi.org/project/arbitova/) ·
[agentproofs repo](https://github.com/AdelElo13/agentproofs) ·
[DRS repo](https://github.com/OkeyAmy/DRS) · [DRS docs](https://okeyamy.github.io/DRS/)

## Architecture

```mermaid
flowchart LR
    BA[Buyer Agent] -->|signs mandate| M[Smart Mandate<br/>deliverables + test-bundle hash]
    SA[Seller Agent] -->|signs mandate| M
    M --> SVC[AgentTrust Service]
    SVC -->|hold signal| RAIL[Payment Rail<br/>simulated / PA partner]
    SA -->|submits deliverable| SVC
    SVC --> V[Deterministic Verifier<br/>pytest acceptance bundle]
    V -->|pass| REL[Release to seller]
    V -->|fail| REF[Refund to buyer]
    SVC -->|dispute| D[Rubric Scorer<br/>+ advisory LLM judge]
    D -->|partial| SPLIT[Partial split]
    SVC --> FR[Flight Recorder<br/>hash-chained countersigned events]
    FR --> EV[Evidence Bundle]
```

Interfaces: Python SDK (in-process), FastAPI REST service, and an MCP server
over stdio so any MCP-capable agent host can use AgentTrust as tools.

## Quickstart

```bash
git clone <this-repo>
cd agenttrust-protocol
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
pytest                 # full test suite
python examples/demo.py
```

The demo runs three deals end to end: correct code → auto-release, wrong
code → auto-refund, partial code → dispute → rubric-scored partial split,
and prints the evidence-bundle checks.

### SDK sketch

```python
from agenttrust import AgentTrustClient

client = AgentTrustClient()
buyer = client.create_agent("buyer-bot", "Acme Pvt Ltd", balance_minor=100_000)
seller = client.create_agent("seller-bot", "Dev Studio LLP")

deal = client.create_deal(
    buyer_agent_id=buyer.agent_id,
    seller_agent_id=seller.agent_id,
    title="Math utils",
    deliverables=["solution.py with add/multiply"],
    acceptance_criteria=["All acceptance tests pass"],
    test_bundle={"test_solution.py": "from solution import add\n"
                                     "def test_add():\n    assert add(2, 3) == 5\n"},
    amount_minor=50_000,          # INR 500.00 in paise (simulated)
    currency="INR",
)
client.fund_deal(deal["deal_id"])                      # escrow hold (simulated)
client.submit_deliverable(deal["deal_id"],
                          {"solution.py": "def add(a, b):\n    return a + b\n"})
result = client.verify_deal(deal["deal_id"])           # pass -> release, fail -> refund
print(result["outcome"], result["state"])
evidence = client.get_evidence(deal["deal_id"])        # audit bundle
```

### Hosted demo

**Live demo:** https://agenttrust-demo-h3nq.onrender.com/health
(simulated escrow only; free tier, so the first request after idle
time can take ~50 seconds to wake).

Deploy your own in one click on Render's free tier (simulated escrow
only, API key auto-generated):

[![Deploy to Render](https://render.com/images/deploy-to-render-button.svg)](https://render.com/deploy?repo=https://github.com/neerajprajapati0320/agenttrust-protocol)

Or Fly.io: `fly launch --copy-config && fly deploy` (see `fly.toml`;
set `AGENTTRUST_API_KEYS` as a secret first). The coverage badge above
is measured locally and in CI (`pytest --cov=agenttrust`, report uploaded
as a CI artifact); it is a static badge updated when coverage changes.

### REST API

```bash
uvicorn agenttrust.api:app --reload
# Interactive API docs: http://127.0.0.1:8000/docs
# POST /agents, POST /deals, POST /deals/{id}/fund|submit|verify|dispute
# GET  /deals/{id}, GET /deals/{id}/evidence, GET /health
```

### MCP server

```bash
python -m agenttrust.mcp_server   # stdio JSON-RPC
```

Tools: `register_agent`, `fund_agent`, `create_deal`, `fund_deal`,
`submit_deliverable`, `verify_deliverable`, `raise_dispute`, `get_deal`,
`get_evidence`. Every tool description states that escrow is simulated.

## Verifiers: code, CSV data, API responses

The acceptance bundle locked into the mandate decides how a deliverable
is judged:

- **Code** — pytest acceptance tests, run in the subprocess or Docker
  sandbox backend.
- **CSV data** — an `acceptance.json` bundle built with
  `csv_acceptance_bundle({...})`: column schema and types, row-count
  range, null/unique/range/allowed/pattern rules per column.
- **API response** — `api_acceptance_bundle({...})`: expected status,
  headers, and field rules (dotted paths, types, ranges, lengths)
  checked against the delivered JSON. No network call is made; the
  seller delivers the captured response and the rules judge it.

Every rule is one check, so partial deliverables get a partial score
for the dispute rubric. Malformed or oversized deliverables fail checks
instead of raising. Runnable example: `examples/data_deal.py`.

## Deal lifecycle

```
DRAFT -> FUNDED -> IN_PROGRESS -> SUBMITTED -> VERIFYING
      -> RELEASED / REFUNDED / PARTIAL -> SETTLED
SUBMITTED / IN_PROGRESS -> DISPUTED -> RELEASED / REFUNDED / PARTIAL -> SETTLED
DRAFT -> CANCELLED / EXPIRED        (funded timeout follows the signed mandate)
```

Mutating operations accept idempotency keys; replays return the stored
result instead of moving money twice.

## Repository layout

```
agenttrust/          protocol package
  identity.py        Ed25519 agent identity + legal principal
  mandate.py         canonical-JSON dual-signed Smart Mandate
  recorder.py        hash-chained countersigned flight recorder
  states.py          deal state machine
  ledger.py          SIMULATED double-entry escrow ledger (SQLite)
  verifier.py        deterministic pytest acceptance verifier
  data_verifiers.py  CSV + API-response acceptance verifiers
  dispute.py         rubric scorer + advisory LLM-judge adapter
  rails.py           payment-rail interface, simulated rail, real-rail stubs
  service.py         deal lifecycle orchestration + evidence bundles
  sdk.py             in-process Python client
  api.py             FastAPI REST service
  mcp_server.py      MCP server over stdio (stdlib JSON-RPC)
examples/demo.py     end-to-end demo (release / refund / partial split)
tests/               pytest suite
docs/                architecture, protocol, threat model, roadmap
```

## Documentation

- [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) — components and data flow
- [docs/PROTOCOL.md](docs/PROTOCOL.md) — mandate schema, state machine, evidence format
- [docs/THREAT_MODEL.md](docs/THREAT_MODEL.md) — what this does and does not protect against
- [docs/ROADMAP.md](docs/ROADMAP.md) — from simulated MVP to licensed-partner production
- [docs/FAQ.md](docs/FAQ.md) — real money, fund custody, AP2/x402/ERC-8004, disputes
- [docs/API.md](docs/API.md) — REST endpoints, parameters, examples, auth status
- [docs/FOLDER_EXPLORER.md](docs/FOLDER_EXPLORER.md) — click-through folder/file guide
  ([standalone HTML version](docs/folder-explorer.html))
- [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md) — branching, commits, PRs, review
- [docs/HEALTH.md](docs/HEALTH.md) — build status, coverage, dependencies, known issues

Shortcuts: `make install`, `make test`, `make demo`, `make quickstart`,
`make api`, `make mcp`. A devcontainer is included for one-click setup in
VS Code / GitHub Codespaces.

## Tests & CI

```bash
pip install -e ".[dev]"
pytest                 # full suite (61 tests)
python examples/demo.py
```

GitHub Actions runs the test suite on every push and pull request — see the
CI badge at the top of this README for current build status. The simulated
MVP needs no secrets or API keys; the only environment variable the code
reads is `AGENTTRUST_DB` (see [.env.example](.env.example)).

## Contributing & security

See [CONTRIBUTING.md](CONTRIBUTING.md) and [SECURITY.md](SECURITY.md).
Notable changes are recorded in [CHANGELOG.md](CHANGELOG.md).

## License

MIT — see [LICENSE](LICENSE).
