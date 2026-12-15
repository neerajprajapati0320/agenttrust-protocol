"""Evidence bundle standalone verification + tamper evidence."""

import copy

from agenttrust import AgentTrustClient, verify_evidence_bundle


def settled_bundle():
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
                "from solution import add\n\n"
                "def test_add():\n    assert add(2, 3) == 5\n"
            )
        },
        amount_minor=50_000,
        currency="INR",
    )
    client.fund_deal(deal["deal_id"])
    client.submit_deliverable(
        deal["deal_id"], {"solution.py": "def add(a, b):\n    return a + b\n"}
    )
    client.verify_deal(deal["deal_id"])
    return client.get_evidence(deal["deal_id"])


def test_original_bundle_verifies():
    check = verify_evidence_bundle(settled_bundle())
    assert check["valid"]
    assert all(check.values())


def test_one_changed_event_field_fails():
    bundle = settled_bundle()
    tampered = copy.deepcopy(bundle)
    for event in tampered["events"]:
        if "amount_minor" in event["payload"]:
            event["payload"]["amount_minor"] = 5_000
            break
    check = verify_evidence_bundle(tampered)
    assert not check["valid"]
    assert not check["chain_valid"]


def test_changed_mandate_amount_fails():
    bundle = settled_bundle()
    tampered = copy.deepcopy(bundle)
    tampered["mandate"]["amount_minor"] = 5_000
    check = verify_evidence_bundle(tampered)
    assert not check["valid"]
    assert not check["mandate_hash_matches"]


def test_malformed_bundle_fails_cleanly():
    assert not verify_evidence_bundle({})["valid"]
    assert not verify_evidence_bundle({"events": []})["valid"]
