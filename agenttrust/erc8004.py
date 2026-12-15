"""ERC-8004 identity/reputation adapter interface + in-memory mock.

ERC-8004 defines on-chain registries for agent identity, reputation and
validation. Real registry calls need a wallet, an RPC endpoint and gas
— operator deployment decisions this repo deliberately does not make.
What ships here: the interface AgentTrust would call, and a mock that
lets the rest of the system (and tests) exercise reputation recording
without a chain. Nothing here touches a network.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field


@dataclass
class ReputationRecord:
    agent_id: str
    deal_id: str
    outcome: str  # released | refunded | partial_split
    score: float  # 0..1, from the deterministic verifier/dispute rubric


class ERC8004Registry(ABC):
    """Interface for the ERC-8004 registries (identity + reputation)."""

    @abstractmethod
    def register_identity(self, agent_id: str, public_key_b64: str,
                          principal: str) -> str:
        """Register an agent identity; returns the registry reference."""

    @abstractmethod
    def record_reputation(self, record: ReputationRecord) -> str:
        """Record a settled deal's outcome; returns the reference."""

    @abstractmethod
    def reputation_of(self, agent_id: str) -> dict:
        """Aggregate reputation summary for an agent."""


@dataclass
class MockERC8004Registry(ERC8004Registry):
    """In-memory stand-in for tests and local development. Not a chain."""

    identities: dict[str, dict] = field(default_factory=dict)
    records: list[ReputationRecord] = field(default_factory=list)

    def register_identity(self, agent_id, public_key_b64, principal):
        ref = f"mock-erc8004://identity/{agent_id}"
        self.identities[agent_id] = {
            "public_key_b64": public_key_b64, "principal": principal,
            "ref": ref,
        }
        return ref

    def record_reputation(self, record):
        self.records.append(record)
        return f"mock-erc8004://reputation/{record.deal_id}"

    def reputation_of(self, agent_id):
        mine = [r for r in self.records if r.agent_id == agent_id]
        return {
            "agent_id": agent_id,
            "deals": len(mine),
            "mean_score": (
                sum(r.score for r in mine) / len(mine) if mine else None
            ),
            "outcomes": {o: sum(1 for r in mine if r.outcome == o)
                         for o in ("released", "refunded", "partial_split")},
            "source": "mock (no chain was touched)",
        }
