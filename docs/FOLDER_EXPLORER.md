# Interactive Folder Explorer

Click any folder or file below to expand its purpose. (A standalone
clickable HTML version lives at
[folder-explorer.html](folder-explorer.html) — download and open it in a
browser.)

<details>
<summary><b>agenttrust/</b> — the protocol package</summary>

<details>
<summary><code>identity.py</code></summary>
Ed25519 agent identity. Every agent records a legal principal (the
human/company liable for its deals); save/load includes tamper checks.
</details>

<details>
<summary><code>mandate.py</code></summary>
The Smart Mandate: canonical-JSON contract with deliverables, acceptance
criteria, acceptance-test bundle hash, amount (integer minor units),
deadline, dispute window, timeout default, nonce and expiry. Dual-signed —
tampering invalidates both signatures.
</details>

<details>
<summary><code>recorder.py</code></summary>
Flight recorder: append-only hash-chained event log per deal. The actor
signs each event and counterparties countersign, producing bilateral
receipts and an exportable evidence bundle.
</details>

<details>
<summary><code>states.py</code></summary>
Deal state machine: DRAFT → FUNDED → IN_PROGRESS → SUBMITTED → VERIFYING →
RELEASED / REFUNDED / PARTIAL → SETTLED, plus DISPUTED, EXPIRED, CANCELLED.
Illegal transitions raise instead of corrupting state.
</details>

<details>
<summary><code>ledger.py</code></summary>
Simulated double-entry escrow ledger (SQLite). Movements sum to zero, cite
the deal id and authorizing event hash, and can never drive a non-faucet
account negative. Labelled simulated everywhere.
</details>

<details>
<summary><code>verifier.py</code></summary>
Deterministic verifier: runs the mandate-locked pytest acceptance bundle
against the deliverable in a subprocess (scrubbed environment, timeout,
resource limits). Zero tests never counts as a pass. Not a production
sandbox — see THREAT_MODEL.md.
</details>

<details>
<summary><code>dispute.py</code></summary>
Dispute rubric: 0.8 weight to test-pass fraction, 0.2 to timeliness →
full release, full refund, or partial split. LLM judge is advisory-only;
large settlements need human approval.
</details>

<details>
<summary><code>rails.py</code></summary>
Payment-rail interface. SimulatedRail works today; Razorpay Route, Stripe
Connect and x402 adapters are documented stubs that raise honestly until a
licensed partner integration lands.
</details>

<details>
<summary><code>service.py</code></summary>
Orchestration layer: deal lifecycle, idempotency keys with conflict
detection, evidence-bundle export. All three interfaces call this.
</details>

<details>
<summary><code>sdk.py</code> · <code>api.py</code> · <code>mcp_server.py</code></summary>
The three interfaces: in-process Python client, FastAPI REST service
(interactive docs at /docs), and MCP server over stdio JSON-RPC with nine
tools for agent frameworks.
</details>

<details>
<summary><code>canonical.py</code> · <code>errors.py</code> · <code>__init__.py</code></summary>
Canonical JSON encoding for everything signed or hashed, the typed error
hierarchy, and the public package exports.
</details>

</details>

<details>
<summary><b>examples/</b> — runnable demos</summary>

- `demo.py` — three deals end to end: correct code → release, wrong code →
  refund, partial code → dispute split, with evidence checks printed.
- `sdk_quickstart.py` — the minimal one-deal SDK example from the README.

</details>

<details>
<summary><b>tests/</b> — 61-test pytest suite</summary>

One file per area: identity/mandate, recorder/states, ledger, verifier,
service/dispute, API, MCP. Run with `pytest` or `make test`; CI runs them
on every push.

</details>

<details>
<summary><b>docs/</b> — documentation</summary>

- `ARCHITECTURE.md` — system + sequence diagrams, components, data flow.
- `PROTOCOL.md` — mandate schema, state machine, evidence format.
- `API.md` — REST endpoints, parameters, examples, authentication status.
- `THREAT_MODEL.md` — what this does and does not protect against.
- `ROADMAP.md` — simulated MVP → licensed-partner production.
- `FAQ.md` — real money, fund custody, AP2/x402/ERC-8004, disputes.
- `DEVELOPMENT.md` — branching, commits, PRs, issues, review process.
- `HEALTH.md` — build status, coverage, dependencies, known issues.
- `FOLDER_EXPLORER.md` / `folder-explorer.html` — this explorer.

</details>

<details>
<summary><b>.github/</b> — GitHub automation & templates</summary>

- `workflows/ci.yml` — CI: installs the package and runs the test suite on
  every push and pull request.
- `ISSUE_TEMPLATE/` — bug-report and feature-request forms.
- `PULL_REQUEST_TEMPLATE.md` — PR checklist (tests, docs, no secrets).

</details>

<details>
<summary><b>Root files</b></summary>

- `README.md` — overview, quickstart, architecture, layout, license.
- `CHANGELOG.md` — notable changes per release.
- `CONTRIBUTING.md` / `CODE_OF_CONDUCT.md` — how to contribute, community
  rules.
- `SECURITY.md` — private vulnerability reporting.
- `LICENSE` — MIT.
- `.env.example` — environment variables with sample values, no secrets
  (the MVP needs none; only `AGENTTRUST_DB` is read).
- `pyproject.toml` — package metadata, dependencies, entry points.
- `Makefile` — `make install/test/demo/quickstart/api/mcp` shortcuts.
- `Dockerfile` — container image for the API service.
- `.devcontainer/` — one-click VS Code / Codespaces setup.
- `.gitignore` — blocks secrets, ledgers, identity files from commits.

</details>
