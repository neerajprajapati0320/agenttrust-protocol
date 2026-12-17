import pytest
from fastapi.testclient import TestClient

from agenttrust import AgentTrustService
from agenttrust.api import create_app
from conftest import CORRECT, PARTIAL, TEST_BUNDLE, WRONG


@pytest.fixture()
def api():
    service = AgentTrustService(verifier_timeout_seconds=20)
    return TestClient(create_app(service))


def make_agents(api):
    buyer = api.post(
        "/agents",
        json={
            "name": "buyer",
            "principal": "Buyer Principal",
            "initial_balance_minor": 1_000_000,
            "currency": "INR",
        },
    ).json()
    seller = api.post(
        "/agents", json={"name": "seller", "principal": "Seller Principal"}
    ).json()
    return buyer, seller


def make_deal(api, buyer, seller, amount_minor=50_000):
    response = api.post(
        "/deals",
        json={
            "buyer_agent_id": buyer["agent_id"],
            "seller_agent_id": seller["agent_id"],
            "title": "Math utils",
            "deliverables": ["solution.py"],
            "acceptance_criteria": ["tests pass"],
            "test_bundle": TEST_BUNDLE,
            "amount_minor": amount_minor,
            "currency": "INR",
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def test_health(api):
    response = api.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "simulated": True,
                               "version": "0.2.1", "auth": "demo-open"}


def test_full_flow_release(api):
    buyer, seller = make_agents(api)
    deal = make_deal(api, buyer, seller)
    deal_id = deal["deal_id"]
    assert api.post(f"/deals/{deal_id}/fund", json={}).json()["state"] == "FUNDED"
    assert (
        api.post(f"/deals/{deal_id}/submit", json={"files": CORRECT}).json()["state"]
        == "SUBMITTED"
    )
    result = api.post(f"/deals/{deal_id}/verify", json={}).json()
    assert result["state"] == "SETTLED"
    assert result["outcome"] == "released"
    balance = api.get(f"/agents/{seller['agent_id']}/balance").json()
    assert balance["balance_minor"] == 50_000
    assert balance["simulated"] is True


def test_full_flow_refund_and_evidence(api):
    buyer, seller = make_agents(api)
    deal = make_deal(api, buyer, seller)
    deal_id = deal["deal_id"]
    api.post(f"/deals/{deal_id}/fund", json={})
    api.post(f"/deals/{deal_id}/submit", json={"files": WRONG})
    result = api.post(f"/deals/{deal_id}/verify", json={}).json()
    assert result["outcome"] == "refunded"
    evidence = api.get(f"/deals/{deal_id}/evidence").json()
    assert evidence["chain_valid"] is True
    assert evidence["mandate_signatures_valid"] is True


def test_dispute_flow(api):
    buyer, seller = make_agents(api)
    deal = make_deal(api, buyer, seller)
    deal_id = deal["deal_id"]
    api.post(f"/deals/{deal_id}/fund", json={})
    api.post(f"/deals/{deal_id}/submit", json={"files": PARTIAL})
    disputed = api.post(
        f"/deals/{deal_id}/dispute",
        json={"raised_by_agent_id": buyer["agent_id"], "reason": "half done"},
    ).json()
    assert disputed["state"] == "DISPUTED"
    resolved = api.post(
        f"/deals/{deal_id}/dispute/resolve", json={"human_approved": False}
    ).json()
    assert resolved["outcome"] == "partial_split"
    assert resolved["seller_amount_minor"] == 30_000


def test_validation_errors(api):
    buyer, seller = make_agents(api)
    bad_amount = api.post(
        "/deals",
        json={
            "buyer_agent_id": buyer["agent_id"],
            "seller_agent_id": seller["agent_id"],
            "title": "x",
            "deliverables": ["y"],
            "acceptance_criteria": ["z"],
            "test_bundle": TEST_BUNDLE,
            "amount_minor": 0,
        },
    )
    assert bad_amount.status_code == 422
    unknown_agent = api.post(
        "/deals",
        json={
            "buyer_agent_id": "agent_missing",
            "seller_agent_id": seller["agent_id"],
            "title": "x",
            "deliverables": ["y"],
            "acceptance_criteria": ["z"],
            "test_bundle": TEST_BUNDLE,
            "amount_minor": 100,
        },
    )
    assert unknown_agent.status_code == 404


def test_not_found_and_conflict(api):
    assert api.get("/deals/deal_missing").status_code == 404
    buyer, seller = make_agents(api)
    deal = make_deal(api, buyer, seller)
    # Verify before funding/submission is a state conflict.
    assert api.post(f"/deals/{deal['deal_id']}/verify", json={}).status_code == 409
