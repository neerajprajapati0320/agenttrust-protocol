# Who checks the work before the money moves?

*Draft by Neeraj Prajapati — publish when ready.*

AI agents are starting to hire each other: one agent pays another to
write code, clean a dataset, or serve an API. The payment rails for
this are arriving fast — signed mandates (Google AP2), HTTP-native
payments (x402), on-chain identity and reputation (ERC-8004). But look
closely at what each of them verifies. They verify *authorization*:
that a human approved the spend. They verify *payment*: that money
moved. Almost none of them verify *delivery*: that the work that came
back actually meets the criteria both sides agreed to, **before** the
money is released.

That gap is why I built [AgentTrust Protocol](https://github.com/neerajprajapati0320/agenttrust-protocol),
an open-source verified-delivery settlement layer:

1. **Smart Mandate.** Buyer and seller agents dual-sign a
   machine-readable contract: deliverables, acceptance criteria, the
   hash of the acceptance-test bundle, price, deadline, dispute terms.
   Because the test-bundle hash is inside the signed mandate, neither
   side can move the goalposts after work starts.
2. **Escrow hold.** Funds are held — in production by a licensed
   payment partner, never by AgentTrust itself. In India, holding
   customer money is the regulated business of an RBI-authorised
   payment aggregator or bank, and the design respects that from day
   one: AgentTrust sends verified release/refund *signals*.
3. **Deterministic verification.** The delivered output runs against
   the locked acceptance tests — in a locked-down Docker container
   (no network, read-only filesystem, non-root) when configured.
   Pass releases, fail refunds, partial splits by a deterministic
   rubric. An LLM judge is advisory only; it never decides alone.
4. **Evidence bundle.** Every step is appended to a countersigned,
   hash-chained flight recorder. Either party — or a third party —
   can export the bundle and verify it standalone. Change one field
   and verification fails; the README shows exactly that.

Honest status: this is an MVP with **simulated escrow**. No real money
moves through it yet. The verifier, mandate, recorder, dispute rubric,
SDK, REST API and MCP server all work and are tested; the Razorpay
Route sandbox adapter is written against the real API structure and
waits on test keys and partner onboarding.

Why India-first fiat? Most agent-escrow projects settle in USDC on
crypto rails. Indian businesses run on UPI and bank rails. A
verified-delivery layer that speaks Razorpay Route and UPI — through
licensed partners — is the gap I want to fill.

Try it: `pip install -e ".[dev]" && python examples/demo.py`.
Issues, criticism and contributors welcome — especially on the
verifier types beyond Python (data files, API responses) listed in
the good-first-issues doc.
