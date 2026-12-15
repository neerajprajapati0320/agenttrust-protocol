"""Minimal SDK quickstart: one deal, verified and settled in-process.

Run:  python examples/sdk_quickstart.py
Simulated escrow only — no real money moves.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from agenttrust import AgentTrustClient  # noqa: E402


def main() -> None:
    client = AgentTrustClient()
    buyer = client.create_agent("buyer-bot", "Acme Pvt Ltd", balance_minor=100_000)
    seller = client.create_agent("seller-bot", "Dev Studio LLP")

    deal = client.create_deal(
        buyer_agent_id=buyer.agent_id,
        seller_agent_id=seller.agent_id,
        title="Math utils",
        deliverables=["solution.py with add/multiply"],
        acceptance_criteria=["All acceptance tests pass"],
        test_bundle={
            "test_solution.py": (
                "from solution import add, multiply\n\n"
                "def test_add():\n    assert add(2, 3) == 5\n\n"
                "def test_multiply():\n    assert multiply(6, 7) == 42\n"
            )
        },
        amount_minor=50_000,  # INR 500.00 in paise (simulated)
        currency="INR",
    )
    deal_id = deal["deal_id"]
    print(f"deal created: {deal_id} state={deal['state']}")

    client.fund_deal(deal_id)  # escrow hold (simulated)
    print("funded: INR 500.00 held in simulated escrow")

    client.submit_deliverable(
        deal_id,
        {"solution.py": "def add(a, b):\n    return a + b\n\n"
                        "def multiply(a, b):\n    return a * b\n"},
    )
    result = client.verify_deal(deal_id)  # pass -> release, fail -> refund
    print(f"verify outcome={result['outcome']} state={result['state']}")

    evidence = client.get_evidence(deal_id)
    print(f"evidence: signatures_valid={evidence['mandate_signatures_valid']} "
          f"chain_valid={evidence['chain_valid']}")
    print(f"buyer balance: INR {client.balance(buyer.agent_id) / 100:.2f} (simulated)")
    print(f"seller balance: INR {client.balance(seller.agent_id) / 100:.2f} (simulated)")


if __name__ == "__main__":
    main()
