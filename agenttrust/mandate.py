"""The Smart Mandate: a machine-readable, dual-signed deal contract.

Before any money is held, buyer and seller agents sign the same canonical
JSON document containing the deliverables, the acceptance criteria, the hash
of the acceptance-test bundle, price, deadline, dispute window, and what
happens on timeout. Because the test-bundle hash is inside the signed
mandate, neither side can move the goalposts after work starts.
"""

from __future__ import annotations

import secrets
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Optional

from .canonical import canonical_json, hash_object
from .errors import SignatureError, ValidationError
from .identity import AgentIdentity, verify_signature

MANDATE_VERSION = "1.0"
TIMEOUT_DEFAULTS = ("refund", "release", "dispute")


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).isoformat()


@dataclass
class Mandate:
    buyer_agent_id: str
    seller_agent_id: str
    buyer_principal: str
    seller_principal: str
    title: str
    deliverables: list[str]
    acceptance_criteria: list[str]
    acceptance_bundle_hash: str
    amount_minor: int  # integer minor units (paise / cents); never a float
    currency: str
    deadline: str  # ISO-8601 UTC
    dispute_window_hours: int = 72
    timeout_default: str = "refund"
    mandate_id: str = field(default_factory=lambda: f"mandate_{uuid.uuid4().hex}")
    version: str = MANDATE_VERSION
    nonce: str = field(default_factory=lambda: secrets.token_hex(16))
    created_at: str = field(default_factory=lambda: _iso(_utcnow()))
    expires_at: str = field(
        default_factory=lambda: _iso(_utcnow() + timedelta(days=7))
    )
    signatures: dict[str, str] = field(default_factory=dict)

    def __post_init__(self) -> None:
        self.validate()

    def validate(self) -> None:
        if self.buyer_agent_id == self.seller_agent_id:
            raise ValidationError("buyer and seller must be different agents")
        if not self.title.strip():
            raise ValidationError("mandate title is required")
        if not self.deliverables:
            raise ValidationError("mandate needs at least one deliverable")
        if not self.acceptance_criteria:
            raise ValidationError("mandate needs at least one acceptance criterion")
        if len(self.acceptance_bundle_hash) != 64:
            raise ValidationError("acceptance_bundle_hash must be a SHA-256 hex digest")
        if not isinstance(self.amount_minor, int) or self.amount_minor <= 0:
            raise ValidationError("amount_minor must be a positive integer")
        if len(self.currency) != 3 or not self.currency.isalpha():
            raise ValidationError("currency must be a 3-letter ISO code")
        self.currency = self.currency.upper()
        if self.dispute_window_hours < 0:
            raise ValidationError("dispute_window_hours cannot be negative")
        if self.timeout_default not in TIMEOUT_DEFAULTS:
            raise ValidationError(
                f"timeout_default must be one of {TIMEOUT_DEFAULTS}"
            )
        for label, value in (
            ("deadline", self.deadline),
            ("created_at", self.created_at),
            ("expires_at", self.expires_at),
        ):
            try:
                datetime.fromisoformat(value)
            except ValueError as exc:
                raise ValidationError(f"{label} is not valid ISO-8601: {value}") from exc

    def body(self) -> dict:
        """The signed content: everything except the signatures themselves."""
        return {
            "version": self.version,
            "mandate_id": self.mandate_id,
            "buyer_agent_id": self.buyer_agent_id,
            "seller_agent_id": self.seller_agent_id,
            "buyer_principal": self.buyer_principal,
            "seller_principal": self.seller_principal,
            "title": self.title,
            "deliverables": list(self.deliverables),
            "acceptance_criteria": list(self.acceptance_criteria),
            "acceptance_bundle_hash": self.acceptance_bundle_hash,
            "amount_minor": self.amount_minor,
            "currency": self.currency,
            "deadline": self.deadline,
            "dispute_window_hours": self.dispute_window_hours,
            "timeout_default": self.timeout_default,
            "nonce": self.nonce,
            "created_at": self.created_at,
            "expires_at": self.expires_at,
        }

    def canonical_bytes(self) -> bytes:
        return canonical_json(self.body())

    def mandate_hash(self) -> str:
        return hash_object(self.body())

    def sign(self, identity: AgentIdentity) -> str:
        if identity.agent_id not in (self.buyer_agent_id, self.seller_agent_id):
            raise SignatureError(
                f"agent {identity.agent_id} is not a party to this mandate"
            )
        signature = identity.sign(self.canonical_bytes())
        self.signatures[identity.agent_id] = signature
        return signature

    def verify_party(self, agent_id: str, public_key_b64: str) -> bool:
        signature = self.signatures.get(agent_id)
        if signature is None:
            return False
        return verify_signature(public_key_b64, self.canonical_bytes(), signature)

    def verify_both(self, buyer_public_key_b64: str, seller_public_key_b64: str) -> bool:
        """True only if both parties signed exactly this mandate body.

        Any tampering after signing — amount, deadline, test-bundle hash,
        deliverables — changes the canonical bytes and fails verification.
        """
        return self.verify_party(
            self.buyer_agent_id, buyer_public_key_b64
        ) and self.verify_party(self.seller_agent_id, seller_public_key_b64)

    def is_expired(self, at: Optional[datetime] = None) -> bool:
        moment = at or _utcnow()
        return moment > datetime.fromisoformat(self.expires_at)

    def deadline_passed(self, at: Optional[datetime] = None) -> bool:
        moment = at or _utcnow()
        return moment > datetime.fromisoformat(self.deadline)

    def to_dict(self) -> dict:
        return {**self.body(), "signatures": dict(self.signatures)}

    @classmethod
    def from_dict(cls, data: dict) -> "Mandate":
        payload = dict(data)
        signatures = payload.pop("signatures", {})
        mandate = cls(**payload)
        mandate.signatures = dict(signatures)
        return mandate
