"""Level 3 rails: Razorpay sandbox adapter, x402 testnet client,
ERC-8004 mock — all with fake transports, no network, no real keys."""

import hashlib
import hmac
import json

import httpx
import pytest

from agenttrust.erc8004 import MockERC8004Registry, ReputationRecord
from agenttrust.errors import RailNotConfiguredError
from agenttrust.rails_razorpay import (
    RazorpayRouteSandboxRail,
    verify_webhook_signature,
)
from agenttrust.rails_x402 import X402TestnetClient, payment_requirements


def razorpay_transport(calls):
    def handler(request: httpx.Request) -> httpx.Response:
        calls.append((request.method, request.url.path,
                      request.headers.get("x-razorpay-idempotency-key")))
        if request.url.path.endswith("/transfers"):
            return httpx.Response(200, json={"items": [{"id": "trf_test_1"}]})
        if "/refund" in request.url.path:
            return httpx.Response(200, json={"id": "rfnd_test_1"})
        return httpx.Response(200, json={"id": "trf_test_1",
                                         "on_hold": False})
    return httpx.MockTransport(handler)


def test_razorpay_without_keys_clear_error(monkeypatch):
    monkeypatch.delenv("RAZORPAY_KEY_ID", raising=False)
    monkeypatch.delenv("RAZORPAY_KEY_SECRET", raising=False)
    rail = RazorpayRouteSandboxRail()
    rail.register_captured_payment("deal_1", "pay_test_1", "acc_test_1")
    with pytest.raises(RailNotConfiguredError, match="RAZORPAY_KEY_ID"):
        rail.hold("deal_1", "buyer", 50_000, "INR")


def test_razorpay_live_key_refused(monkeypatch):
    monkeypatch.delenv("AGENTTRUST_ALLOW_LIVE_RAILS", raising=False)
    rail = RazorpayRouteSandboxRail(
        key_id="rzp_live_placeholder", key_secret="placeholder",
        transport=razorpay_transport([]),
    )
    rail.register_captured_payment("deal_1", "pay_test_1", "acc_test_1")
    with pytest.raises(RailNotConfiguredError, match="live Razorpay key"):
        rail.hold("deal_1", "buyer", 50_000, "INR")


def test_razorpay_hold_release_refund_flow():
    calls = []
    rail = RazorpayRouteSandboxRail(
        key_id="rzp_test_placeholder", key_secret="placeholder",
        transport=razorpay_transport(calls),
    )
    rail.register_captured_payment("deal_1", "pay_test_1", "acc_test_1")
    held = rail.hold("deal_1", "buyer", 50_000, "INR",
                     idempotency_key="idem-1")
    assert held.status == "held" and held.reference == "trf_test_1"
    released = rail.release("deal_1", "seller", 50_000, "INR",
                            idempotency_key="idem-2")
    assert released.status == "released"
    refunded = rail.refund("deal_1", "buyer", 50_000, "INR")
    assert refunded.status == "refunded"
    assert calls[0][2] == "idem-1"  # idempotency header forwarded


def test_razorpay_webhook_signature():
    body = json.dumps({"event": "payment.captured"}).encode()
    secret = "webhook-placeholder-secret"
    sig = hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    assert verify_webhook_signature(body, sig, secret)
    assert not verify_webhook_signature(body, "0" * 64, secret)
    assert not verify_webhook_signature(body + b"x", sig, secret)


def test_x402_requirements_and_facilitator_calls():
    req = payment_requirements(deal_id="deal_1", amount_minor=500_000,
                               pay_to="0x0000000000000000000000000000000000000000")
    assert req["network"] == "base-sepolia"
    assert req["maxAmountRequired"] == "500000"

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/verify"):
            return httpx.Response(200, json={"isValid": True})
        return httpx.Response(200, json={"success": True,
                                         "transaction": "0xtest"})
    client = X402TestnetClient(transport=httpx.MockTransport(handler))
    assert client.verify({"signed": "payload"}, req)["isValid"]
    assert client.settle({"signed": "payload"}, req)["success"]
    with pytest.raises(RailNotConfiguredError, match="wallet"):
        client.sign_payment(req)


def test_erc8004_mock_reputation():
    registry = MockERC8004Registry()
    ref = registry.register_identity("agent_1", "cHVia2V5", "Dev Studio LLP")
    assert ref.startswith("mock-erc8004://")
    registry.record_reputation(
        ReputationRecord("agent_1", "deal_1", "released", 1.0))
    registry.record_reputation(
        ReputationRecord("agent_1", "deal_2", "partial_split", 0.6))
    summary = registry.reputation_of("agent_1")
    assert summary["deals"] == 2
    assert summary["mean_score"] == pytest.approx(0.8)
    assert "mock" in summary["source"]
