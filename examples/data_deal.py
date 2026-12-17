"""Data deal example: a CSV dataset and an API response, verified
against rules locked into the signed mandate.

Run:  python examples/data_deal.py
Simulated escrow only — no real money moves.
"""

from agenttrust import (
    AgentTrustClient,
    api_acceptance_bundle,
    csv_acceptance_bundle,
)


def run(title, bundle, deliverable):
    client = AgentTrustClient()
    buyer = client.create_agent("buyer-bot", "Buyer Co",
                                balance_minor=100_000)
    seller = client.create_agent("seller-bot", "Seller Co")
    deal = client.create_deal(
        buyer_agent_id=buyer.agent_id,
        seller_agent_id=seller.agent_id,
        title=title,
        deliverables=[title],
        acceptance_criteria=["acceptance.json rules all pass"],
        test_bundle=bundle,
        amount_minor=50_000,
    )
    client.fund_deal(deal["deal_id"])
    client.submit_deliverable(deal["deal_id"], deliverable)
    result = client.verify_deal(deal["deal_id"])
    print(f"{title}: state={result['state']} "
          f"seller_balance={client.balance(seller.agent_id)} paise "
          f"(simulated)")
    return result


if __name__ == "__main__":
    run(
        "sales dataset",
        csv_acceptance_bundle({
            "file": "sales.csv",
            "min_rows": 2,
            "columns": {
                "city": {"type": "string", "nullable": False},
                "amount": {"type": "float", "min": 0, "nullable": False},
            },
        }),
        {"sales.csv": "city,amount\nMumbai,1200.5\nDelhi,900\n"},
    )
    run(
        "api response",
        api_acceptance_bundle({
            "file": "response.json",
            "status": 200,
            "fields": {
                "data.id": {"type": "int"},
                "data.items": {"type": "array", "min_length": 1},
            },
        }),
        {"response.json":
         '{"status": 200, "body": {"data": {"id": 7, "items": [1]}}}'},
    )
