"""In-process Python SDK: the simplest way to embed AgentTrust.

Example::

    client = AgentTrustClient()
    buyer = client.create_agent("buyer-bot", "Acme Pvt Ltd", balance_minor=100_000)
    seller = client.create_agent("seller-bot", "Dev Studio", balance_minor=0)
    deal = client.create_deal(...)
    client.fund_deal(deal["deal_id"])
    client.submit_deliverable(deal["deal_id"], {"solution.py": "..."})
    result = client.verify_deal(deal["deal_id"])  # releases or refunds

All money is simulated in this MVP.
"""

from __future__ import annotations

from typing import Mapping, Optional

from .identity import AgentIdentity
from .service import AgentTrustService


class AgentTrustClient:
    def __init__(self, service: Optional[AgentTrustService] = None, **kwargs) -> None:
        self.service = service or AgentTrustService(**kwargs)

    def create_agent(
        self,
        name: str,
        principal: str,
        balance_minor: int = 0,
        currency: str = "INR",
    ) -> AgentIdentity:
        return self.service.create_agent(name, principal, balance_minor, currency)

    def register_agent(self, identity: AgentIdentity) -> dict:
        return self.service.register_agent(identity)

    def balance(self, agent_id: str, currency: str = "INR") -> int:
        return self.service.agent_balance(agent_id, currency)

    def fund_agent(self, agent_id: str, amount_minor: int, currency: str = "INR") -> int:
        return self.service.fund_agent(agent_id, amount_minor, currency)

    def create_deal(self, **kwargs) -> dict:
        return self.service.create_deal(**kwargs)

    def fund_deal(self, deal_id: str, idempotency_key: Optional[str] = None) -> dict:
        return self.service.fund_deal(deal_id, idempotency_key=idempotency_key)

    def start_work(self, deal_id: str) -> dict:
        return self.service.start_work(deal_id)

    def submit_deliverable(
        self,
        deal_id: str,
        files: Mapping[str, str],
        idempotency_key: Optional[str] = None,
    ) -> dict:
        return self.service.submit_deliverable(
            deal_id, files, idempotency_key=idempotency_key
        )

    def verify_deal(self, deal_id: str, idempotency_key: Optional[str] = None) -> dict:
        return self.service.verify_deal(deal_id, idempotency_key=idempotency_key)

    def raise_dispute(
        self,
        deal_id: str,
        raised_by_agent_id: str,
        reason: str,
        idempotency_key: Optional[str] = None,
    ) -> dict:
        return self.service.raise_dispute(
            deal_id, raised_by_agent_id, reason, idempotency_key=idempotency_key
        )

    def resolve_dispute(self, deal_id: str, human_approved: bool = False) -> dict:
        return self.service.resolve_dispute(deal_id, human_approved=human_approved)

    def get_deal(self, deal_id: str) -> dict:
        return self.service.get_deal(deal_id)

    def get_evidence(self, deal_id: str) -> dict:
        return self.service.get_evidence(deal_id)
