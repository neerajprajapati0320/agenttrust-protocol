"""MCP server over stdio (JSON-RPC 2.0, newline-delimited).

Implemented with the standard library only, so the protocol surface can be
read and audited in one file and cannot break because an SDK changed.
Supports the MCP lifecycle methods an agent host needs:

  * ``initialize`` / ``notifications/initialized`` / ``ping``
  * ``tools/list``
  * ``tools/call`` for the AgentTrust tools below

Run it as an MCP server command::

    python -m agenttrust.mcp_server

Set ``AGENTTRUST_DB`` to a file path to persist the simulated ledger across
restarts (deals/recorders are in-memory in this MVP). All money is
simulated; the tools say so in their descriptions so a calling agent cannot
mistake this for a real payment rail.
"""

from __future__ import annotations

import json
import os
import sys
from typing import Any, Optional

from .errors import AgentTrustError
from .service import AgentTrustService

PROTOCOL_VERSION = "2024-11-05"
SERVER_INFO = {"name": "agenttrust", "version": "0.1.0"}

_SIM = "SIMULATED escrow: no real money moves."


def _tool(name: str, description: str, properties: dict, required: list[str]) -> dict:
    return {
        "name": name,
        "description": f"{description} {_SIM}",
        "inputSchema": {
            "type": "object",
            "properties": properties,
            "required": required,
        },
    }


TOOLS = [
    _tool(
        "register_agent",
        "Create an Ed25519 agent identity with a named legal principal, "
        "optionally topped up with simulated balance.",
        {
            "name": {"type": "string"},
            "principal": {"type": "string"},
            "initial_balance_minor": {"type": "integer", "minimum": 0},
            "currency": {"type": "string", "default": "INR"},
        },
        ["name", "principal"],
    ),
    _tool(
        "fund_agent",
        "Top up an agent from the simulated faucet (demo money).",
        {
            "agent_id": {"type": "string"},
            "amount_minor": {"type": "integer", "minimum": 1},
            "currency": {"type": "string", "default": "INR"},
        },
        ["agent_id", "amount_minor"],
    ),
    _tool(
        "create_deal",
        "Create a dual-signed mandate locking deliverables, acceptance "
        "criteria, the acceptance-test bundle hash, price and deadline.",
        {
            "buyer_agent_id": {"type": "string"},
            "seller_agent_id": {"type": "string"},
            "title": {"type": "string"},
            "deliverables": {"type": "array", "items": {"type": "string"}},
            "acceptance_criteria": {"type": "array", "items": {"type": "string"}},
            "test_bundle": {
                "type": "object",
                "additionalProperties": {"type": "string"},
                "description": "pytest files as {relative_path: content}",
            },
            "amount_minor": {"type": "integer", "minimum": 1},
            "currency": {"type": "string", "default": "INR"},
            "deadline": {"type": "string"},
            "dispute_window_hours": {"type": "integer", "default": 72},
            "timeout_default": {"type": "string", "default": "refund"},
            "idempotency_key": {"type": "string"},
        },
        [
            "buyer_agent_id",
            "seller_agent_id",
            "title",
            "deliverables",
            "acceptance_criteria",
            "test_bundle",
            "amount_minor",
        ],
    ),
    _tool(
        "fund_deal",
        "Hold the deal amount in simulated escrow.",
        {
            "deal_id": {"type": "string"},
            "idempotency_key": {"type": "string"},
        },
        ["deal_id"],
    ),
    _tool(
        "submit_deliverable",
        "Seller submits deliverable files as {relative_path: content}.",
        {
            "deal_id": {"type": "string"},
            "files": {
                "type": "object",
                "additionalProperties": {"type": "string"},
            },
            "idempotency_key": {"type": "string"},
        },
        ["deal_id", "files"],
    ),
    _tool(
        "verify_deliverable",
        "Run the mandate's acceptance tests: pass releases payment to the "
        "seller, fail refunds the buyer.",
        {
            "deal_id": {"type": "string"},
            "idempotency_key": {"type": "string"},
        },
        ["deal_id"],
    ),
    _tool(
        "raise_dispute",
        "Raise a dispute; resolution scores a deterministic rubric "
        "(acceptance tests + timeliness) and settles full/partial/refund.",
        {
            "deal_id": {"type": "string"},
            "raised_by_agent_id": {"type": "string"},
            "reason": {"type": "string"},
            "resolve": {
                "type": "boolean",
                "default": False,
                "description": "Resolve immediately after raising",
            },
            "human_approved": {"type": "boolean", "default": False},
            "idempotency_key": {"type": "string"},
        },
        ["deal_id", "raised_by_agent_id", "reason"],
    ),
    _tool(
        "get_deal",
        "Fetch current deal state, mandate and outcome.",
        {"deal_id": {"type": "string"}},
        ["deal_id"],
    ),
    _tool(
        "get_evidence",
        "Export the evidence bundle: signed mandate, hash-chained "
        "countersigned events, verification result, ledger entries.",
        {"deal_id": {"type": "string"}},
        ["deal_id"],
    ),
]


class MCPServer:
    def __init__(self, service: Optional[AgentTrustService] = None) -> None:
        self.service = service or AgentTrustService(
            db_path=os.environ.get("AGENTTRUST_DB", ":memory:")
        )

    # -- tool dispatch ------------------------------------------------------

    def call_tool(self, name: str, arguments: dict) -> Any:
        svc = self.service
        args = dict(arguments or {})
        if name == "register_agent":
            identity = svc.create_agent(
                name=args["name"],
                principal=args["principal"],
                initial_balance_minor=args.get("initial_balance_minor", 0),
                currency=args.get("currency", "INR"),
            )
            return {
                **identity.public_dict(),
                "balance_minor": svc.agent_balance(
                    identity.agent_id, args.get("currency", "INR")
                ),
                "simulated": True,
            }
        if name == "fund_agent":
            balance = svc.fund_agent(
                args["agent_id"], args["amount_minor"], args.get("currency", "INR")
            )
            return {
                "agent_id": args["agent_id"],
                "balance_minor": balance,
                "simulated": True,
            }
        if name == "create_deal":
            return svc.create_deal(**args)
        if name == "fund_deal":
            return svc.fund_deal(
                args["deal_id"], idempotency_key=args.get("idempotency_key")
            )
        if name == "submit_deliverable":
            return svc.submit_deliverable(
                args["deal_id"],
                args["files"],
                idempotency_key=args.get("idempotency_key"),
            )
        if name == "verify_deliverable":
            return svc.verify_deal(
                args["deal_id"], idempotency_key=args.get("idempotency_key")
            )
        if name == "raise_dispute":
            result = svc.raise_dispute(
                args["deal_id"],
                args["raised_by_agent_id"],
                args["reason"],
                idempotency_key=args.get("idempotency_key"),
            )
            if args.get("resolve"):
                result = svc.resolve_dispute(
                    args["deal_id"], human_approved=args.get("human_approved", False)
                )
            return result
        if name == "get_deal":
            return svc.get_deal(args["deal_id"])
        if name == "get_evidence":
            return svc.get_evidence(args["deal_id"])
        raise AgentTrustError(f"unknown tool: {name}")

    # -- JSON-RPC handling ----------------------------------------------------

    def handle(self, message: dict) -> Optional[dict]:
        """Handle one JSON-RPC message; returns None for notifications."""
        method = message.get("method")
        request_id = message.get("id")
        params = message.get("params") or {}

        def result(payload: Any) -> dict:
            return {"jsonrpc": "2.0", "id": request_id, "result": payload}

        def error(code: int, text: str) -> dict:
            return {
                "jsonrpc": "2.0",
                "id": request_id,
                "error": {"code": code, "message": text},
            }

        if method == "initialize":
            return result(
                {
                    "protocolVersion": params.get(
                        "protocolVersion", PROTOCOL_VERSION
                    ),
                    "capabilities": {"tools": {"listChanged": False}},
                    "serverInfo": SERVER_INFO,
                }
            )
        if method in ("notifications/initialized", "notifications/cancelled"):
            return None
        if method == "ping":
            return result({})
        if method == "tools/list":
            return result({"tools": TOOLS})
        if method == "tools/call":
            name = params.get("name", "")
            arguments = params.get("arguments") or {}
            try:
                payload = self.call_tool(name, arguments)
            except AgentTrustError as exc:
                return result(
                    {
                        "content": [{"type": "text", "text": f"Error: {exc}"}],
                        "isError": True,
                    }
                )
            except KeyError as exc:
                return result(
                    {
                        "content": [
                            {"type": "text", "text": f"Error: missing argument {exc}"}
                        ],
                        "isError": True,
                    }
                )
            return result(
                {
                    "content": [
                        {"type": "text", "text": json.dumps(payload, indent=2)}
                    ],
                    "structuredContent": payload,
                    "isError": False,
                }
            )
        if request_id is None:
            return None
        return error(-32601, f"method not found: {method}")

    def serve(self, stdin=None, stdout=None) -> None:
        stdin = stdin or sys.stdin
        stdout = stdout or sys.stdout
        for line in stdin:
            line = line.strip()
            if not line:
                continue
            try:
                message = json.loads(line)
            except json.JSONDecodeError:
                continue
            response = self.handle(message)
            if response is not None:
                stdout.write(json.dumps(response) + "\n")
                stdout.flush()


def main() -> None:
    MCPServer().serve()


if __name__ == "__main__":
    main()
