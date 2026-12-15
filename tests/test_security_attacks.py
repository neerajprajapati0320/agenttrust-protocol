"""Attack tests: forged mandate, replay, tamper, auth, rate limit.

Each test is an attack that must FAIL to move money or state.
"""

import copy
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from agenttrust import AgentTrustClient, verify_evidence_bundle
from agenttrust.api import create_app
from agenttrust.canonical import hash_file_bundle
from agenttrust.errors import InvalidTransitionError, ValidationError
from agenttrust.mandate import Mandate
from agenttrust.service import AgentTrustService
from conftest import CORRECT, TEST_BUNDLE


def make_service_with_agents():
    svc = AgentTrustService()
    buyer = svc.create_agent("buyer-bot", "Acme Pvt Ltd", 100_000, "INR")
    seller = svc.create_agent("seller-bot", "Dev Studio LLP", 0, "INR")
    return svc, buyer, seller


def signed_mandate(buyer, seller, **overrides):
    fields = dict(
        buyer_agent_id=buyer.agent_id, seller_agent_id=seller.agent_id,
        buyer_principal=buyer.principal, seller_principal=seller.principal,
        title="Math utils", deliverables=["solution.py"],
        acceptance_criteria=["tests pass"],
        acceptance_bundle_hash=hash_file_bundle(TEST_BUNDLE),
        amount_minor=50_000, currency="INR",
        deadline=(datetime.now(timezone.utc) + timedelta(days=3)).isoformat(),
    )
    fields.update(overrides)
    mandate = Mandate(**fields)
    mandate.sign(buyer)
    mandate.sign(seller)
    return mandate


def test_forged_mandate_signature_rejected():
    svc, buyer, seller = make_service_with_agents()
    mandate = signed_mandate(buyer, seller)
    mandate.amount_minor = 5_000  # tamper after signing
    with pytest.raises(ValidationError):
        svc.accept_signed_mandate(mandate, TEST_BUNDLE)


def test_replayed_mandate_nonce_rejected():
    svc, buyer, seller = make_service_with_agents()
    mandate = signed_mandate(buyer, seller)
    svc.accept_signed_mandate(mandate, TEST_BUNDLE)
    with pytest.raises(ValidationError):
        svc.accept_signed_mandate(mandate, TEST_BUNDLE)  # same nonce again


def test_expired_mandate_rejected():
    svc, buyer, seller = make_service_with_agents()
    past = (datetime.now(timezone.utc) - timedelta(hours=1)).isoformat()
    mandate = signed_mandate(buyer, seller, expires_at=past)
    with pytest.raises(ValidationError):
        svc.accept_signed_mandate(mandate, TEST_BUNDLE)


def test_swapped_test_bundle_rejected():
    svc, buyer, seller = make_service_with_agents()
    mandate = signed_mandate(buyer, seller)
    evil_bundle = {"test_solution.py": "def test_x():\n    assert True\n"}
    with pytest.raises(ValidationError):
        svc.accept_signed_mandate(mandate, evil_bundle)


def test_replayed_submit_rejected():
    client = AgentTrustClient()
    buyer = client.create_agent("buyer-bot", "Acme Pvt Ltd", balance_minor=100_000)
    seller = client.create_agent("seller-bot", "Dev Studio LLP")
    deal = client.create_deal(
        buyer_agent_id=buyer.agent_id, seller_agent_id=seller.agent_id,
        title="Math utils", deliverables=["solution.py"],
        acceptance_criteria=["tests pass"], test_bundle=TEST_BUNDLE,
        amount_minor=50_000, currency="INR",
    )
    client.fund_deal(deal["deal_id"])
    client.submit_deliverable(deal["deal_id"], CORRECT)
    with pytest.raises(InvalidTransitionError):
        client.submit_deliverable(deal["deal_id"], CORRECT)  # replay


def test_tampered_evidence_bundle_fails():
    client = AgentTrustClient()
    buyer = client.create_agent("buyer-bot", "Acme Pvt Ltd", balance_minor=100_000)
    seller = client.create_agent("seller-bot", "Dev Studio LLP")
    deal = client.create_deal(
        buyer_agent_id=buyer.agent_id, seller_agent_id=seller.agent_id,
        title="Math utils", deliverables=["solution.py"],
        acceptance_criteria=["tests pass"], test_bundle=TEST_BUNDLE,
        amount_minor=50_000, currency="INR",
    )
    client.fund_deal(deal["deal_id"])
    client.submit_deliverable(deal["deal_id"], CORRECT)
    client.verify_deal(deal["deal_id"])
    bundle = client.get_evidence(deal["deal_id"])
    assert verify_evidence_bundle(bundle)["valid"]
    forged = copy.deepcopy(bundle)
    forged["events"][-1]["payload"]["seller_amount_minor"] = 999_999
    assert not verify_evidence_bundle(forged)["valid"]


def test_api_without_key_rejected_when_keys_configured(monkeypatch):
    monkeypatch.setenv("AGENTTRUST_API_KEYS", "test-key-placeholder")
    client = TestClient(create_app())
    assert client.get("/health").status_code == 200
    assert client.get("/health").json()["auth"] == "api-key"
    assert client.get("/deals").status_code == 401
    assert client.get(
        "/deals", headers={"X-API-Key": "wrong"}
    ).status_code == 401
    assert client.get(
        "/deals", headers={"X-API-Key": "test-key-placeholder"}
    ).status_code == 200


def test_api_rate_limit_returns_429(monkeypatch):
    monkeypatch.delenv("AGENTTRUST_API_KEYS", raising=False)
    monkeypatch.setenv("AGENTTRUST_RATE_LIMIT_PER_MINUTE", "3")
    client = TestClient(create_app())
    codes = [client.get("/deals").status_code for _ in range(5)]
    assert codes[:3] == [200, 200, 200]
    assert 429 in codes[3:]
