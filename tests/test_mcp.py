import io
import json
import subprocess
import sys

from agenttrust import AgentTrustService
from agenttrust.mcp_server import MCPServer
from conftest import CORRECT, PARTIAL, TEST_BUNDLE


def rpc(server, method, params=None, request_id=1):
    return server.handle(
        {"jsonrpc": "2.0", "id": request_id, "method": method, "params": params or {}}
    )


def call_tool(server, name, arguments, request_id=2):
    response = rpc(
        server, "tools/call", {"name": name, "arguments": arguments}, request_id
    )
    result = response["result"]
    assert result["isError"] is False, result
    return result["structuredContent"]


def test_initialize_and_tools_list():
    server = MCPServer(AgentTrustService(verifier_timeout_seconds=20))
    init = rpc(server, "initialize", {"protocolVersion": "2024-11-05"})
    assert init["result"]["serverInfo"]["name"] == "agenttrust"
    assert init["result"]["capabilities"]["tools"] is not None
    # Notification: no response expected.
    assert server.handle(
        {"jsonrpc": "2.0", "method": "notifications/initialized"}
    ) is None

    tools = rpc(server, "tools/list")["result"]["tools"]
    names = {tool["name"] for tool in tools}
    assert {
        "create_deal",
        "fund_deal",
        "submit_deliverable",
        "verify_deliverable",
        "raise_dispute",
        "get_evidence",
        "get_deal",
    } <= names
    for tool in tools:
        assert "SIMULATED" in tool["description"]
        assert tool["inputSchema"]["type"] == "object"


def test_mcp_full_deal_flow():
    server = MCPServer(AgentTrustService(verifier_timeout_seconds=20))
    buyer = call_tool(
        server,
        "register_agent",
        {"name": "buyer", "principal": "B", "initial_balance_minor": 1_000_000},
    )
    seller = call_tool(
        server, "register_agent", {"name": "seller", "principal": "S"}
    )
    deal = call_tool(
        server,
        "create_deal",
        {
            "buyer_agent_id": buyer["agent_id"],
            "seller_agent_id": seller["agent_id"],
            "title": "Math utils",
            "deliverables": ["solution.py"],
            "acceptance_criteria": ["tests pass"],
            "test_bundle": TEST_BUNDLE,
            "amount_minor": 50_000,
            "currency": "INR",
        },
    )
    deal_id = deal["deal_id"]
    assert call_tool(server, "fund_deal", {"deal_id": deal_id})["state"] == "FUNDED"
    call_tool(server, "submit_deliverable", {"deal_id": deal_id, "files": CORRECT})
    result = call_tool(server, "verify_deliverable", {"deal_id": deal_id})
    assert result["outcome"] == "released"
    assert call_tool(server, "get_deal", {"deal_id": deal_id})["state"] == "SETTLED"
    evidence = call_tool(server, "get_evidence", {"deal_id": deal_id})
    assert evidence["chain_valid"] is True


def test_mcp_dispute_tool():
    server = MCPServer(AgentTrustService(verifier_timeout_seconds=20))
    buyer = call_tool(
        server,
        "register_agent",
        {"name": "buyer", "principal": "B", "initial_balance_minor": 1_000_000},
    )
    seller = call_tool(server, "register_agent", {"name": "seller", "principal": "S"})
    deal = call_tool(
        server,
        "create_deal",
        {
            "buyer_agent_id": buyer["agent_id"],
            "seller_agent_id": seller["agent_id"],
            "title": "Math utils",
            "deliverables": ["solution.py"],
            "acceptance_criteria": ["tests pass"],
            "test_bundle": TEST_BUNDLE,
            "amount_minor": 50_000,
        },
    )
    deal_id = deal["deal_id"]
    call_tool(server, "fund_deal", {"deal_id": deal_id})
    call_tool(server, "submit_deliverable", {"deal_id": deal_id, "files": PARTIAL})
    result = call_tool(
        server,
        "raise_dispute",
        {
            "deal_id": deal_id,
            "raised_by_agent_id": buyer["agent_id"],
            "reason": "partial delivery",
            "resolve": True,
        },
    )
    assert result["outcome"] == "partial_split"


def test_mcp_tool_error_is_reported_not_raised():
    server = MCPServer(AgentTrustService())
    response = rpc(
        server, "tools/call", {"name": "get_deal", "arguments": {"deal_id": "nope"}}
    )
    assert response["result"]["isError"] is True
    unknown = rpc(server, "no/such/method")
    assert unknown["error"]["code"] == -32601


def test_mcp_stdio_exchange():
    """Scripted JSON-RPC exchange against the real stdio server process."""
    requests = [
        {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}},
        {"jsonrpc": "2.0", "method": "notifications/initialized"},
        {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
        {
            "jsonrpc": "2.0",
            "id": 3,
            "method": "tools/call",
            "params": {
                "name": "register_agent",
                "arguments": {
                    "name": "buyer",
                    "principal": "B",
                    "initial_balance_minor": 1000,
                },
            },
        },
    ]
    stdin = "\n".join(json.dumps(r) for r in requests) + "\n"
    proc = subprocess.run(
        [sys.executable, "-m", "agenttrust.mcp_server"],
        input=stdin,
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert proc.returncode == 0, proc.stderr
    responses = [json.loads(line) for line in proc.stdout.strip().splitlines()]
    assert [r["id"] for r in responses] == [1, 2, 3]
    tool_names = {t["name"] for t in responses[1]["result"]["tools"]}
    assert "create_deal" in tool_names
    registered = responses[2]["result"]["structuredContent"]
    assert registered["agent_id"].startswith("agent_")
    assert registered["balance_minor"] == 1000


def test_mcp_serve_with_string_streams():
    server = MCPServer(AgentTrustService())
    stdin = io.StringIO(
        json.dumps({"jsonrpc": "2.0", "id": 1, "method": "ping"}) + "\n"
    )
    stdout = io.StringIO()
    server.serve(stdin=stdin, stdout=stdout)
    assert json.loads(stdout.getvalue())["id"] == 1
