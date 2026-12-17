"""Benchmark: 30 sample deals (24 code + 6 data) through the full lifecycle.

Run:  python scripts/benchmark.py
Simulated escrow only. Prints verifier accuracy (did pass/fail match the
ground truth of each deliverable?) and dispute-rubric outcomes for
partial/late work. Numbers in docs/BENCHMARK.md come from this script.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from agenttrust import (  # noqa: E402
    AgentTrustClient,
    api_acceptance_bundle,
    csv_acceptance_bundle,
)

TESTS = {
    "test_solution.py": (
        "from solution import add, multiply, subtract, divide\n\n"
        "def test_add():\n    assert add(2, 3) == 5\n\n"
        "def test_multiply():\n    assert multiply(6, 7) == 42\n\n"
        "def test_subtract():\n    assert subtract(9, 4) == 5\n\n"
        "def test_divide():\n    assert divide(20, 4) == 5\n"
    )
}
GOOD = {"solution.py": (
    "def add(a, b):\n    return a + b\n\n"
    "def multiply(a, b):\n    return a * b\n\n"
    "def subtract(a, b):\n    return a - b\n\n"
    "def divide(a, b):\n    return a / b\n"
)}
BAD = {"solution.py": (
    "def add(a, b):\n    return a - b\n\n"
    "def multiply(a, b):\n    return a + b\n\n"
    "def subtract(a, b):\n    return a + b\n\n"
    "def divide(a, b):\n    return a * b\n"
)}
HALF = {"solution.py": (
    "def add(a, b):\n    return a + b\n\n"
    "def multiply(a, b):\n    return a * b\n\n"
    "def subtract(a, b):\n    return a + b\n\n"
    "def divide(a, b):\n    return a * b\n"
)}
THREE_QUARTER = {"solution.py": (
    "def add(a, b):\n    return a + b\n\n"
    "def multiply(a, b):\n    return a * b\n\n"
    "def subtract(a, b):\n    return a - b\n\n"
    "def divide(a, b):\n    return a * b\n"
)}
CRASH = {"solution.py": "raise RuntimeError('boom on import')\n"}

# (label, deliverable, ground-truth should-pass, route)
CASES = (
    [("correct", GOOD, True, "verify")] * 6
    + [("wrong", BAD, False, "verify")] * 6
    + [("crash-on-import", CRASH, False, "verify")] * 2
    + [("half-correct", HALF, False, "dispute")] * 4
    + [("three-quarter", THREE_QUARTER, False, "dispute")] * 4
    + [("correct-but-disputed", GOOD, True, "dispute")] * 2
)

CSV_BUNDLE = csv_acceptance_bundle({
    "file": "sales.csv", "min_rows": 2,
    "columns": {"city": {"type": "string", "nullable": False},
                "amount": {"type": "float", "min": 0, "nullable": False}}})
API_BUNDLE = api_acceptance_bundle({
    "file": "response.json", "status": 200,
    "fields": {"data.id": {"type": "int"},
               "data.items": {"type": "array", "min_length": 1}}})
# (label, bundle, deliverable, ground-truth should-pass, route)
DATA_CASES = [
    ("csv-correct", CSV_BUNDLE,
     {"sales.csv": "city,amount\nMumbai,10\nDelhi,20\n"}, True, "verify"),
    ("csv-wrong", CSV_BUNDLE,
     {"sales.csv": "city,amount\nMumbai,-5\nDelhi,abc\n"}, False, "verify"),
    ("csv-partial", CSV_BUNDLE,
     {"sales.csv": "city,amount\nMumbai,-5\nDelhi,20\n"}, False, "dispute"),
    ("api-correct", API_BUNDLE,
     {"response.json": '{"status": 200, "body": {"data": '
      '{"id": 1, "items": [1]}}}'}, True, "verify"),
    ("api-wrong", API_BUNDLE,
     {"response.json": '{"status": 500, "body": {"data": '
      '{"items": []}}}'}, False, "verify"),
    ("api-partial", API_BUNDLE,
     {"response.json": '{"status": 200, "body": {"data": '
      '{"id": 1, "items": []}}}'}, False, "dispute"),
]


def main() -> None:
    client = AgentTrustClient()
    buyer = client.create_agent("buyer-bot", "Acme Pvt Ltd",
                                balance_minor=10_000_000)
    seller = client.create_agent("seller-bot", "Dev Studio LLP")
    rows = []
    all_cases = [(label, TESTS, d, sp, r) for label, d, sp, r in CASES]
    all_cases += DATA_CASES
    for i, (label, bundle, deliverable, should_pass, route) in enumerate(all_cases):
        deal = client.create_deal(
            buyer_agent_id=buyer.agent_id, seller_agent_id=seller.agent_id,
            title=f"benchmark-{i}-{label}", deliverables=["solution.py"],
            acceptance_criteria=["all acceptance tests pass"],
            test_bundle=bundle, amount_minor=50_000, currency="INR",
        )
        deal_id = deal["deal_id"]
        client.fund_deal(deal_id)
        client.submit_deliverable(deal_id, deliverable)
        if route == "dispute":
            client.raise_dispute(deal_id, buyer.agent_id, "quality dispute")
            result = client.resolve_dispute(deal_id)
        else:
            result = client.verify_deal(deal_id)
        verification = result.get("verification") or {}
        rows.append({
            "label": label, "route": route, "should_pass": should_pass,
            "verifier_passed": verification.get("passed"),
            "pass_fraction": verification.get("pass_fraction"),
            "outcome": result["outcome"],
            "seller_minor": result["seller_amount_minor"],
            "buyer_minor": result["buyer_amount_minor"],
        })
    judged = [r for r in rows if r["verifier_passed"] is not None]
    correct = sum(
        1 for r in judged if r["verifier_passed"] == r["should_pass"]
    )
    print(f"deals run: {len(rows)}")
    print(f"verifier judged: {len(judged)}, correct verdicts: {correct}, "
          f"accuracy: {correct / len(judged):.1%}")
    for label in sorted({r['label'] for r in rows}):
        subset = [r for r in rows if r["label"] == label]
        outcomes = {}
        for r in subset:
            outcomes[r["outcome"]] = outcomes.get(r["outcome"], 0) + 1
        seller_gets = subset[0]["seller_minor"]
        print(f"{label:22s} n={len(subset)} outcomes={outcomes} "
              f"seller_gets_minor={seller_gets}")
    print(f"final simulated balances: buyer="
          f"{client.balance(buyer.agent_id)} seller="
          f"{client.balance(seller.agent_id)} (minor units)")


if __name__ == "__main__":
    main()
