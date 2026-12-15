"""Razorpay Route sandbox adapter (test mode only).

Funds always sit with Razorpay (the licensed aggregator), never with
AgentTrust. This adapter talks to the Razorpay API with keys read ONLY
from the environment:

- ``RAZORPAY_KEY_ID`` / ``RAZORPAY_KEY_SECRET`` — use **test-mode** keys
  (``rzp_test_...``) for the sandbox. Live keys are refused unless
  ``AGENTTRUST_ALLOW_LIVE_RAILS=1`` is also set, as a deliberate guard.
- ``RAZORPAY_WEBHOOK_SECRET`` — for webhook signature verification.

Without keys every call raises ``RailNotConfiguredError`` naming the
missing variable. No example keys exist anywhere in this repo.

Route flow mapped to AgentTrust: buyer payment is captured by Razorpay;
a transfer to the seller's linked account is created with ``on_hold``
(hold), released by patching ``on_hold: false`` after verification,
refunded via the payments refund API, and partial splits combine a
partial transfer release with a partial refund. Webhooks reconcile
state; the provider record is the source of truth for money.

Live sandbox verification requires the owner's own Razorpay test keys
and a Route-enabled test account — that step is the owner's.
"""

from __future__ import annotations

import hashlib
import hmac
import os
from typing import Optional

import httpx

from .errors import RailNotConfiguredError
from .rails import PaymentRail, RailResult

API_BASE = "https://api.razorpay.com/v1"


def verify_webhook_signature(body: bytes, signature: str, secret: str) -> bool:
    """Razorpay webhook check: HMAC-SHA256 of the raw body, hex digest."""
    expected = hmac.new(
        secret.encode(), body, hashlib.sha256
    ).hexdigest()
    return hmac.compare_digest(expected, signature or "")


class RazorpayRouteSandboxRail(PaymentRail):
    name = "razorpay_route_sandbox"
    simulated = False  # sandbox API; test money only with rzp_test_ keys

    def __init__(
        self,
        key_id: Optional[str] = None,
        key_secret: Optional[str] = None,
        transport: Optional[httpx.BaseTransport] = None,
    ) -> None:
        self.key_id = key_id or os.environ.get("RAZORPAY_KEY_ID", "")
        self.key_secret = key_secret or os.environ.get(
            "RAZORPAY_KEY_SECRET", ""
        )
        self._transport = transport
        # deal_id -> {payment_id, transfer_id, seller_account}
        self._deals: dict[str, dict] = {}

    def _require_keys(self) -> None:
        if not self.key_id:
            raise RailNotConfiguredError(
                "RAZORPAY_KEY_ID is not set (use a test-mode key from "
                "your own Razorpay dashboard)"
            )
        if not self.key_secret:
            raise RailNotConfiguredError("RAZORPAY_KEY_SECRET is not set")
        if self.key_id.startswith("rzp_live_") and os.environ.get(
            "AGENTTRUST_ALLOW_LIVE_RAILS"
        ) != "1":
            raise RailNotConfiguredError(
                "live Razorpay key refused: this adapter is sandbox-first; "
                "set AGENTTRUST_ALLOW_LIVE_RAILS=1 only after licensed-"
                "partner onboarding and legal review"
            )

    def _client(self) -> httpx.Client:
        self._require_keys()
        return httpx.Client(
            base_url=API_BASE,
            auth=(self.key_id, self.key_secret),
            transport=self._transport,
            timeout=30,
        )

    @staticmethod
    def _headers(idempotency_key: Optional[str]) -> dict:
        return {"X-Razorpay-Idempotency-Key": idempotency_key} \
            if idempotency_key else {}

    def hold(self, deal_id, buyer_agent_id, amount_minor, currency,
             event_hash=None, idempotency_key=None) -> RailResult:
        """Create a Route transfer on hold.

        Expects the buyer payment to be captured already; the caller
        registers it via ``register_captured_payment`` (checkout is the
        merchant app's job, not the verification layer's).
        """
        deal = self._deals.get(deal_id)
        if not deal or "payment_id" not in deal:
            raise RailNotConfiguredError(
                "no captured Razorpay payment registered for this deal; "
                "call register_captured_payment() after checkout capture"
            )
        with self._client() as client:
            resp = client.post(
                f"/payments/{deal['payment_id']}/transfers",
                json={"transfers": [{
                    "account": deal["seller_account"],
                    "amount": amount_minor,
                    "currency": currency,
                    "on_hold": True,
                    "notes": {"deal_id": deal_id,
                              "event_hash": event_hash or ""},
                }]},
                headers=self._headers(idempotency_key),
            )
            resp.raise_for_status()
            transfer = resp.json()["items"][0]
        deal["transfer_id"] = transfer["id"]
        return RailResult(reference=transfer["id"], status="held",
                          simulated=False)

    def register_captured_payment(
        self, deal_id: str, payment_id: str, seller_linked_account: str
    ) -> None:
        self._deals[deal_id] = {
            "payment_id": payment_id,
            "seller_account": seller_linked_account,
        }

    def release(self, deal_id, seller_agent_id, amount_minor, currency,
                event_hash=None, idempotency_key=None) -> RailResult:
        deal = self._deals[deal_id]
        with self._client() as client:
            resp = client.patch(
                f"/transfers/{deal['transfer_id']}",
                json={"on_hold": False},
                headers=self._headers(idempotency_key),
            )
            resp.raise_for_status()
        return RailResult(reference=deal["transfer_id"], status="released",
                          simulated=False)

    def refund(self, deal_id, buyer_agent_id, amount_minor, currency,
               event_hash=None, idempotency_key=None) -> RailResult:
        deal = self._deals[deal_id]
        with self._client() as client:
            resp = client.post(
                f"/payments/{deal['payment_id']}/refund",
                json={"amount": amount_minor,
                      "notes": {"deal_id": deal_id}},
                headers=self._headers(idempotency_key),
            )
            resp.raise_for_status()
            refund = resp.json()
        return RailResult(reference=refund["id"], status="refunded",
                          simulated=False)

    def partial_split(self, deal_id, buyer_agent_id, seller_agent_id,
                      seller_amount_minor, buyer_amount_minor, currency,
                      event_hash=None, idempotency_key=None) -> RailResult:
        # Release the seller's share by un-holding a reduced transfer is
        # not a Route primitive; the supported composition is: refund the
        # buyer's share from the captured payment, then release the hold.
        # Amounts must be reconciled against webhooks before settlement
        # is treated as final.
        self.refund(deal_id, buyer_agent_id, buyer_amount_minor, currency,
                    event_hash=event_hash,
                    idempotency_key=(idempotency_key or "") + ":refund"
                    if idempotency_key else None)
        result = self.release(
            deal_id, seller_agent_id, seller_amount_minor, currency,
            event_hash=event_hash,
            idempotency_key=(idempotency_key or "") + ":release"
            if idempotency_key else None,
        )
        return RailResult(reference=result.reference, status="split",
                          simulated=False)
