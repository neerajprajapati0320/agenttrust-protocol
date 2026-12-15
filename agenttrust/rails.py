"""Payment-rail adapters: how verified outcomes move (simulated) money.

AgentTrust's job is to decide *whether* money should move and to produce the
evidence for that decision. Holding and moving real customer funds is the
job of a licensed payment partner — in India, an RBI-authorised payment
aggregator or bank. AgentTrust must never pool customer money in its own
account.

The MVP ships one working rail, :class:`SimulatedRail`, backed by the
double-entry simulated ledger. The Razorpay Route / Stripe Connect / x402
classes below are documented stubs: they define the integration surface and
raise instead of pretending to move money. No real API calls, no keys.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Optional

from .errors import RailNotConfiguredError
from .ledger import SimulatedLedger


@dataclass
class RailResult:
    reference: str
    status: str  # "held" | "released" | "refunded" | "split"
    simulated: bool

    def to_dict(self) -> dict:
        return {
            "reference": self.reference,
            "status": self.status,
            "simulated": self.simulated,
        }


class PaymentRail(ABC):
    """Interface every settlement rail implements.

    All amounts are integer minor units. Implementations must be safe to
    call with the same ``idempotency_key`` twice: a retry after a network
    failure must not move money twice. Real rails additionally reconcile
    against provider webhooks — the provider's records, not AgentTrust's
    database, are the source of truth for money.
    """

    name: str = "abstract"
    simulated: bool = False

    @abstractmethod
    def hold(
        self,
        deal_id: str,
        buyer_agent_id: str,
        amount_minor: int,
        currency: str,
        event_hash: Optional[str] = None,
        idempotency_key: Optional[str] = None,
    ) -> RailResult: ...

    @abstractmethod
    def release(
        self,
        deal_id: str,
        seller_agent_id: str,
        amount_minor: int,
        currency: str,
        event_hash: Optional[str] = None,
        idempotency_key: Optional[str] = None,
    ) -> RailResult: ...

    @abstractmethod
    def refund(
        self,
        deal_id: str,
        buyer_agent_id: str,
        amount_minor: int,
        currency: str,
        event_hash: Optional[str] = None,
        idempotency_key: Optional[str] = None,
    ) -> RailResult: ...

    @abstractmethod
    def partial_split(
        self,
        deal_id: str,
        buyer_agent_id: str,
        seller_agent_id: str,
        seller_amount_minor: int,
        buyer_amount_minor: int,
        currency: str,
        event_hash: Optional[str] = None,
        idempotency_key: Optional[str] = None,
    ) -> RailResult: ...


class SimulatedRail(PaymentRail):
    """Working rail over the simulated ledger. Demo money only."""

    name = "simulated"
    simulated = True

    def __init__(self, ledger: SimulatedLedger) -> None:
        self.ledger = ledger

    def hold(self, deal_id, buyer_agent_id, amount_minor, currency,
             event_hash=None, idempotency_key=None) -> RailResult:
        tx = self.ledger.hold(deal_id, buyer_agent_id, amount_minor, currency, event_hash)
        return RailResult(reference=tx, status="held", simulated=True)

    def release(self, deal_id, seller_agent_id, amount_minor, currency,
                event_hash=None, idempotency_key=None) -> RailResult:
        tx = self.ledger.release(
            deal_id, seller_agent_id, amount_minor, currency, event_hash
        )
        return RailResult(reference=tx, status="released", simulated=True)

    def refund(self, deal_id, buyer_agent_id, amount_minor, currency,
               event_hash=None, idempotency_key=None) -> RailResult:
        tx = self.ledger.refund(
            deal_id, buyer_agent_id, amount_minor, currency, event_hash
        )
        return RailResult(reference=tx, status="refunded", simulated=True)

    def partial_split(self, deal_id, buyer_agent_id, seller_agent_id,
                      seller_amount_minor, buyer_amount_minor, currency,
                      event_hash=None, idempotency_key=None) -> RailResult:
        tx = self.ledger.partial_split(
            deal_id,
            buyer_agent_id,
            seller_agent_id,
            seller_amount_minor,
            buyer_amount_minor,
            currency,
            event_hash,
        )
        return RailResult(reference=tx, status="split", simulated=True)


class _StubRail(PaymentRail):
    """Base for documented, not-yet-integrated real rails."""

    integration_notes: str = ""

    def _fail(self) -> RailResult:
        raise RailNotConfiguredError(
            f"{self.name} rail is a documented stub in this MVP and moves no "
            f"money. {self.integration_notes}"
        )

    def hold(self, *args, **kwargs) -> RailResult:
        return self._fail()

    def release(self, *args, **kwargs) -> RailResult:
        return self._fail()

    def refund(self, *args, **kwargs) -> RailResult:
        return self._fail()

    def partial_split(self, *args, **kwargs) -> RailResult:
        return self._fail()


class RazorpayRouteRail(_StubRail):
    """India-first fiat rail (planned).

    Razorpay Route splits a captured payment across linked accounts and can
    hold a transfer (``on_hold``) until AgentTrust signals release. Funds sit
    in the aggregator's regulated escrow, never with AgentTrust. Route access
    is eligibility-bound under RBI payment-aggregator rules (turnover and
    payer/payee transparency tests), so onboarding is a business/compliance
    step, not just an API key. Integration must add: linked-account KYC for
    seller principals, transfer holds with expiry aligned to the mandate
    deadline, refund/reversal handling (a reversal needs balance in the
    seller's linked account), and webhook reconciliation.
    """

    name = "razorpay_route"
    integration_notes = (
        "Requires a Razorpay merchant account with Route eligibility, linked "
        "accounts for seller principals, and webhook reconciliation."
    )


class StripeConnectRail(_StubRail):
    """International fiat rail (planned).

    Stripe Connect separate charges and transfers / destination charges with
    delayed payout can approximate hold-and-release for marketplace deals,
    subject to Stripe's terms for the platform's country and business model.
    Integration must add: connected-account onboarding (KYC by Stripe),
    transfer reversals for refunds, payout scheduling aligned to dispute
    windows, and webhook reconciliation.
    """

    name = "stripe_connect"
    integration_notes = (
        "Requires a Stripe platform account with Connect enabled and "
        "connected accounts for seller principals."
    )


class X402Rail(_StubRail):
    """Crypto micropayment rail (planned).

    x402 settles HTTP-native payments, typically in stablecoins; its
    batch-settlement scheme escrows a deposit and redeems signed vouchers.
    AgentTrust would act as the verification layer that authorizes voucher
    redemption after acceptance tests pass. Integration must add: wallet
    custody policy (agents must never hold raw keys with unlimited spend),
    spend caps per mandate, and on-chain settlement reconciliation. Crypto
    rails also carry their own regulatory exposure in India and are not the
    first launch path.
    """

    name = "x402"
    integration_notes = (
        "Requires wallet infrastructure with per-mandate spend caps and "
        "on-chain reconciliation."
    )
