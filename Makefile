.PHONY: install test demo quickstart api mcp

install: ## Install the package with dev dependencies
	pip install -e ".[dev]"

test: ## Run the full test suite
	pytest

demo: ## Run the three-deal end-to-end demo (release / refund / partial split)
	python examples/demo.py

quickstart: ## Run the minimal one-deal SDK example
	python examples/sdk_quickstart.py

api: ## Start the REST API (interactive docs at http://127.0.0.1:8000/docs)
	uvicorn agenttrust.api:app --reload

mcp: ## Start the MCP server over stdio
	python -m agenttrust.mcp_server
