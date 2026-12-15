"""AgentTrust end-to-end demo (simulated escrow, no real money).

Three deals between a buyer agent and a seller agent:

  A. Seller delivers correct code   -> acceptance tests pass -> auto-release
  B. Seller delivers wrong code     -> acceptance tests fail -> auto-refund
  C. Seller delivers partial code   -> buyer disputes -> deterministic
     rubric scores the partial delivery -> partial split

Run:  python examples/demo.py
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from agenttrust import AgentTrustClient  # noqa: E402

TEST_BUNDLE = {
    "test_solution.py": (
        "from solution import add, subtract, multiply, power\n\n"
        "def test_add():\n    assert add(2, 3) == 5\n\n"
        "def test_subtract():\n    assert subtract(7, 4) == 3\n\n"
        "def test_multiply():\n    assert multiply(6, 7) == 42\n\n"
        "def test_power():\n    assert power(2, 10) == 1024\n"
    )
}

CORRECT = {
    "solution.py": (
        "def add(a, b):\n    return a + b\n\n"
        "def subtract(a, b):\n    return a - b\n\n"
        "def multiply(a, b):\n    return a * b\n\n"
        "def power(a, b):\n    return a ** b\n"
    )
}

WRONG = {
    "solution.py": (
        "def add(a, b):\n    return a - b\n\n"
        "def subtract(a, b):\n    return a + b\n\n"
        "def multiply(a, b):\n    return a + b\n\n"
        "def power(a, b):\n    return a * b\n"
    )
}

PARTIAL = {
    "solution.py": (
        "def add(a, b):\n    return a + b\n\n"
        "def subtract(a, b):\n    return a - b\n\n"
        "def multiply(a, b):\n    return a + b  # wrong\n\n"
        "def power(a, b):\n    return a * b  # wrong\n"
    )
}


def inr(minor: int) -> str:
    return f"INR {minor / 100:,.2f} (simulated)"


def make_deal(client, buyer, seller, title, amount_minor):
    deal = client.create_deal(
        buyer_agent_id=buyer.agent_id,
        seller_agent_id=seller.agent_id,
        title=title,
        deliverables=["solution.py with add/subtract/multiply/power"],
        acceptance_criteria=["All 4 acceptance tests pass"],
        test_bundle=TEST_BUNDLE,
        amount_minor=amount_minor,
        currency="INR",
    )
    print(f"  Mandate dual-signed, test-bundle hash locked: "
          f"{deal['mandate']['acceptance_bundle_hash'][:16]}...")
    client.fund_deal(deal["deal_id"], idempotency_key=f"fund-{deal['deal_id']}")
    print(f"  Escrow funded: {inr(amount_minor)} held (simulated)")
    return deal["deal_id"]


def main() -> int:
    client = AgentTrustClient()
    buyer = client.create_agent(
        "buyer-agent", "Acme Automation Pvt Ltd", balance_minor=1_000_000
    )
    seller = client.create_agent("seller-agent", "Dev Studio LLP", balance_minor=0)
    print("AgentTrust demo — verified-delivery settlement (SIMULATED escrow)")
    print(f"Buyer  {buyer.agent_id}  balance {inr(client.balance(buyer.agent_id))}")
    print(f"Seller {seller.agent_id}  balance {inr(client.balance(seller.agent_id))}")

    # --- A: correct delivery -> auto-release -------------------------------
    print("\n[A] Seller delivers correct code")
    deal_a = make_deal(client, buyer, seller, "Math utils v1", 50_000)
    client.submit_deliverable(deal_a, CORRECT)
    result_a = client.verify_deal(deal_a)
    print(f"  Tests: {[t['outcome'] for t in result_a['verification']['tests']]}")
    print(f"  Outcome: {result_a['outcome']}  state={result_a['state']}")
    assert result_a["outcome"] == "released" and result_a["state"] == "SETTLED"

    # --- B: wrong delivery -> auto-refund ----------------------------------
    print("\n[B] Seller delivers wrong code")
    deal_b = make_deal(client, buyer, seller, "Math utils v2", 50_000)
    client.submit_deliverable(deal_b, WRONG)
    result_b = client.verify_deal(deal_b)
    print(f"  Tests: {[t['outcome'] for t in result_b['verification']['tests']]}")
    print(f"  Outcome: {result_b['outcome']}  state={result_b['state']}")
    assert result_b["outcome"] == "refunded" and result_b["state"] == "SETTLED"

    # --- C: partial delivery -> dispute -> partial split -------------------
    print("\n[C] Seller delivers partial code (2 of 4 functions correct)")
    deal_c = make_deal(client, buyer, seller, "Math utils v3", 50_000)
    client.submit_deliverable(deal_c, PARTIAL)
    client.raise_dispute(
        deal_c, buyer.agent_id, "Only half the functions behave as specified"
    )
    result_c = client.resolve_dispute(deal_c)
    dispute = result_c["dispute"]
    print(f"  Rubric: {dispute['rubric']}")
    print(f"  Score: {dispute['score']:.2f} -> {dispute['outcome']} "
          f"(seller share {dispute['seller_share_bps'] / 100:.0f}%)")
    print(f"  Seller gets {inr(result_c['seller_amount_minor'])}, "
          f"buyer refunded {inr(result_c['buyer_amount_minor'])}")
    assert result_c["outcome"] == "partial_split" and result_c["state"] == "SETTLED"

    # --- Evidence + balances -------------------------------------------------
    evidence = client.get_evidence(deal_c)
    print("\nEvidence bundle (deal C):")
    print(f"  Mandate signatures valid: {evidence['mandate_signatures_valid']}")
    print(f"  Flight-recorder chain valid: {evidence['chain_valid']} "
          f"({len(evidence['events'])} countersigned events)")
    print(f"  Chain head: {evidence['chain_head_hash'][:16]}...")
    assert evidence["mandate_signatures_valid"] and evidence["chain_valid"]
    assert evidence["escrow_balance_minor"] == 0

    print(f"\nFinal balances: buyer {inr(client.balance(buyer.agent_id))}, "
          f"seller {inr(client.balance(seller.agent_id))}")
    print("DEMO OK — release, refund, and partial split all settled.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
