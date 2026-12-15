"""Tamper demo: change one field in the evidence bundle, watch it fail.

Run:  python examples/tamper_demo.py
Simulated escrow only — no real money moves.

A deal settles, its evidence bundle is exported and verified standalone
(PASS). Then a single field in the exported bundle is altered — the
recorded amount in one event payload, as a dishonest operator or a
corrupted copy might — and the same standalone verification FAILS,
because the hash chain and countersignatures no longer match.
"""

from __future__ import annotations

import copy
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from agenttrust import AgentTrustClient, verify_evidence_bundle  # noqa: E402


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
    client.fund_deal(deal_id)
    client.submit_deliverable(
        deal_id,
        {"solution.py": "def add(a, b):\n    return a + b\n\n"
                        "def multiply(a, b):\n    return a * b\n"},
    )
    result = client.verify_deal(deal_id)
    print(f"deal settled: outcome={result['outcome']} state={result['state']}")

    bundle = client.get_evidence(deal_id)
    print(f"evidence bundle exported: {len(bundle['events'])} signed events")
    check = verify_evidence_bundle(bundle)
    print(f"verify original bundle -> {'PASS' if check['valid'] else 'FAIL'} "
          f"{check}")

    tampered = copy.deepcopy(bundle)
    # One quiet change: rewrite history so the funded amount looks smaller.
    for event in tampered["events"]:
        if "amount_minor" in event["payload"]:
            event["payload"]["amount_minor"] = 5_000
            print(f"tamper: event #{event['seq']} ({event['event_type']}) "
                  f"amount_minor 50000 -> 5000")
            break
    check = verify_evidence_bundle(tampered)
    print(f"verify tampered bundle -> {'PASS' if check['valid'] else 'FAIL'} "
          f"{check}")
    print("one changed field breaks the hash chain: tampering is evident.")


if __name__ == "__main__":
    main()
