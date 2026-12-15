# Good First Issues

Easy, well-scoped tasks for new contributors. When the repository is
public these become GitHub issues labelled `good first issue`; until then
this file is the list. See [DEVELOPMENT.md](DEVELOPMENT.md) for the
workflow and [CONTRIBUTING.md](../CONTRIBUTING.md) for ground rules.

1. **CSV data verifier** — accept a CSV deliverable and check schema
   (columns, types) and row count against the mandate. Mirrors the
   existing pytest verifier interface in `agenttrust/verifier.py`.
2. **API-response verifier** — check a submitted JSON response against a
   schema locked into the mandate.
3. **AP2 mandate mapping doc** — document how AgentTrust mandate fields map
   to Google AP2 authorization mandates.
4. **Razorpay Route sandbox adapter** — implement the documented stub in
   `agenttrust/rails.py` against Razorpay's sandbox (no real money).
5. **More SDK examples** — dispute flow and evidence-bundle audit examples
   under `examples/`, in the style of `sdk_quickstart.py`.
6. **Explainer language pack** — add a language to
   `scripts/explain_repo.py` output templates.
7. **Test coverage for `api.py`** — it is the least-covered module (80%);
   add error-path tests (404/409/422).
