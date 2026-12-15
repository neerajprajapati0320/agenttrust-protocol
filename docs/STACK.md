# Technology Stack (auto-detected)

| Layer | Technology |
| --- | --- |
| Language | Python >= 3.10 |
| REST API | FastAPI + Uvicorn |
| Agent interface | MCP over stdio JSON-RPC |
| Crypto | Ed25519 via `cryptography` |
| Database | SQLite (simulated ledger); in-memory deals |
| Verification | pytest acceptance bundles (subprocess) |
| Tests / CI | pytest, GitHub Actions (CI + Security Scan) |
| Packaging | pyproject.toml, Dockerfile, devcontainer |

Runtime dependencies: setuptools, cryptography, fastapi, uvicorn, pytest, httpx.

File types in repo: .pyc ×1588, .py ×1564, (none) ×213, .typed ×55, .md ×45, .txt ×43, .pyi ×41, .pxd ×27
