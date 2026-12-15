"""Flight recorder: append-only, hash-chained, countersigned event log.

Every deal event (created, funded, submitted, verified, disputed, settled)
is appended with the hash of the previous event and countersigned by the
parties. Rewriting history breaks the chain and invalidates the signatures,
which makes the log *tamper-evident*.

Honest limit: a hash chain stored by one operator is not *tamper-proof* —
the operator could rebuild the whole chain. Production deployments should
anchor chain heads externally (a transparency log or timestamping service)
and exchange signed receipts peer-to-peer so neither side depends on the
operator's copy. See docs/THREAT_MODEL.md.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Iterable, Mapping, Optional

from .canonical import canonical_json, sha256_hex
from .identity import AgentIdentity, verify_signature

GENESIS_HASH = "0" * 64


@dataclass
class Event:
    seq: int
    deal_id: str
    event_type: str
    actor_agent_id: str
    payload: dict
    prev_hash: str
    timestamp: str
    event_hash: str = ""
    signatures: dict[str, str] = field(default_factory=dict)

    def hash_input(self) -> dict:
        return {
            "seq": self.seq,
            "deal_id": self.deal_id,
            "event_type": self.event_type,
            "actor_agent_id": self.actor_agent_id,
            "payload": self.payload,
            "prev_hash": self.prev_hash,
            "timestamp": self.timestamp,
        }

    def compute_hash(self) -> str:
        return sha256_hex(canonical_json(self.hash_input()))

    def to_dict(self) -> dict:
        return {
            **self.hash_input(),
            "event_hash": self.event_hash,
            "signatures": dict(self.signatures),
        }

    @classmethod
    def from_dict(cls, data: dict) -> "Event":
        return cls(
            seq=data["seq"],
            deal_id=data["deal_id"],
            event_type=data["event_type"],
            actor_agent_id=data["actor_agent_id"],
            payload=data["payload"],
            prev_hash=data["prev_hash"],
            timestamp=data["timestamp"],
            event_hash=data["event_hash"],
            signatures=dict(data.get("signatures", {})),
        )


class FlightRecorder:
    """One recorder per deal. Events are append-only by construction: the
    class exposes no update or delete operation."""

    def __init__(self, deal_id: str) -> None:
        self.deal_id = deal_id
        self._events: list[Event] = []

    @property
    def events(self) -> list[Event]:
        return list(self._events)

    @property
    def head_hash(self) -> str:
        return self._events[-1].event_hash if self._events else GENESIS_HASH

    def append(
        self,
        event_type: str,
        actor: AgentIdentity,
        payload: Optional[dict] = None,
        countersigners: Iterable[AgentIdentity] = (),
    ) -> Event:
        event = Event(
            seq=len(self._events),
            deal_id=self.deal_id,
            event_type=event_type,
            actor_agent_id=actor.agent_id,
            payload=payload or {},
            prev_hash=self.head_hash,
            timestamp=datetime.now(timezone.utc).isoformat(),
        )
        event.event_hash = event.compute_hash()
        # The actor always signs; counterparties countersign the same hash,
        # producing a bilateral receipt neither side can later disown.
        signers = {actor.agent_id: actor}
        for identity in countersigners:
            signers[identity.agent_id] = identity
        for agent_id, identity in signers.items():
            event.signatures[agent_id] = identity.sign(
                event.event_hash.encode("ascii")
            )
        self._events.append(event)
        return event

    def verify_chain(
        self,
        public_keys: Optional[Mapping[str, str]] = None,
        events: Optional[list[Event]] = None,
    ) -> bool:
        """Recompute every hash, link, and (if keys given) signature."""
        chain = events if events is not None else self._events
        prev_hash = GENESIS_HASH
        for expected_seq, event in enumerate(chain):
            if event.seq != expected_seq:
                return False
            if event.deal_id != self.deal_id:
                return False
            if event.prev_hash != prev_hash:
                return False
            if event.compute_hash() != event.event_hash:
                return False
            if public_keys is not None:
                if not event.signatures:
                    return False
                for agent_id, signature in event.signatures.items():
                    public_key = public_keys.get(agent_id)
                    if public_key is None:
                        return False
                    if not verify_signature(
                        public_key, event.event_hash.encode("ascii"), signature
                    ):
                        return False
            prev_hash = event.event_hash
        return True

    def export(self) -> list[dict]:
        return [event.to_dict() for event in self._events]
