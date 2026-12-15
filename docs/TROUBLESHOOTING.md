# Troubleshooting

Common errors and their fixes. First run the prerequisite checker:

```bash
python scripts/check_prereqs.py
```

| Symptom | Cause | Fix |
| --- | --- | --- |
| `ModuleNotFoundError: agenttrust` | Package not installed / wrong venv | Activate the venv, then `pip install -e ".[dev]"` from the repo root |
| `ModuleNotFoundError: fastapi` (or cryptography/uvicorn) | Dependencies missing | Same as above; check with `scripts/check_prereqs.py` |
| Python version error on install | Python < 3.10 | Install Python 3.10+ and recreate the venv |
| `409 Conflict` from the API | Invalid state transition (e.g. verify before submit), insufficient simulated funds, or idempotency-key reuse | Check deal state with `GET /deals/{id}`; follow DRAFT → FUNDED → SUBMITTED → verify; use a fresh idempotency key per operation |
| `422` from the API | Request validation (missing field, amount ≤ 0) | Amounts are integer minor units (paise); see [API.md](API.md) examples |
| Verify always refunds | Acceptance tests fail or zero tests collected — zero tests never counts as a pass | Check the test bundle imports the deliverable filename correctly; run the bundle locally with pytest |
| Deal stuck after dispute | Settlement above the appeal threshold waits for human approval | `POST /deals/{id}/dispute/resolve` with `{"human_approved": true}` |
| Balance resets between runs | Simulated ledger defaults to in-memory | Set `AGENTTRUST_DB=./agenttrust-simulated.db` (see [.env.example](../.env.example)) |
| MCP client can't connect | Server speaks stdio JSON-RPC, not HTTP | Launch `python -m agenttrust.mcp_server` as a stdio subprocess in your MCP client config |
| Port 8000 already in use | Another uvicorn running | `uvicorn agenttrust.api:app --port 8001` |
| Security scan fails in CI | A secret-like string entered history | Read the finding, remove it from history (`git filter-repo`), rotate the credential if real — see [SECURITY_SCAN.md](SECURITY_SCAN.md) |

Still stuck? Open an issue with the bug-report template — include Python
version, OS, the exact command, and the full error (never paste secrets).
