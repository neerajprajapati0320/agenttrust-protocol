"""Ed25519 agent identity.

An agent is not a legal person. Every identity therefore records a
``principal`` — the human or company legally responsible for the agent's
deals. In production the principal completes KYC with the payment provider,
sets spending caps, and can revoke the agent's key. The MVP records the
principal name and leaves KYC to the licensed payment partner.
"""

from __future__ import annotations

import base64
import hashlib
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
    Ed25519PublicKey,
)

from .errors import SignatureError, ValidationError


def _b64encode(raw: bytes) -> str:
    return base64.b64encode(raw).decode("ascii")


def _b64decode(text: str) -> bytes:
    return base64.b64decode(text.encode("ascii"))


def agent_id_for_public_key(public_key_b64: str) -> str:
    """Stable agent id derived from the public key (never from a name)."""
    digest = hashlib.sha256(_b64decode(public_key_b64)).hexdigest()
    return f"agent_{digest[:24]}"


@dataclass
class AgentIdentity:
    """An agent's signing identity. ``private_key`` is None for verify-only
    identities reconstructed from a counterparty's public key."""

    name: str
    principal: str
    public_key_b64: str
    private_key: Optional[Ed25519PrivateKey] = field(default=None, repr=False)

    @property
    def agent_id(self) -> str:
        return agent_id_for_public_key(self.public_key_b64)

    @classmethod
    def generate(cls, name: str, principal: str) -> "AgentIdentity":
        if not name.strip() or not principal.strip():
            raise ValidationError("agent name and principal are required")
        private_key = Ed25519PrivateKey.generate()
        public_raw = private_key.public_key().public_bytes(
            serialization.Encoding.Raw, serialization.PublicFormat.Raw
        )
        return cls(
            name=name,
            principal=principal,
            public_key_b64=_b64encode(public_raw),
            private_key=private_key,
        )

    @classmethod
    def from_public_key(
        cls, name: str, principal: str, public_key_b64: str
    ) -> "AgentIdentity":
        # Validate the key material eagerly so bad keys fail at registration.
        raw = _b64decode(public_key_b64)
        if len(raw) != 32:
            raise ValidationError("Ed25519 public key must be 32 raw bytes")
        Ed25519PublicKey.from_public_bytes(raw)
        return cls(name=name, principal=principal, public_key_b64=public_key_b64)

    def sign(self, data: bytes) -> str:
        if self.private_key is None:
            raise SignatureError(
                f"identity {self.agent_id} has no private key and cannot sign"
            )
        return _b64encode(self.private_key.sign(data))

    def verify(self, data: bytes, signature_b64: str) -> bool:
        return verify_signature(self.public_key_b64, data, signature_b64)

    def public_dict(self) -> dict:
        return {
            "agent_id": self.agent_id,
            "name": self.name,
            "principal": self.principal,
            "public_key_b64": self.public_key_b64,
            "key_type": "ed25519",
        }

    def save(self, path: str | Path) -> None:
        """Save identity (including private key) to a JSON file.

        The file contains a raw private key: treat it like a password, keep
        it out of git, and prefer an OS keychain / KMS in production.
        """
        if self.private_key is None:
            raise SignatureError("cannot save an identity without a private key")
        private_raw = self.private_key.private_bytes(
            serialization.Encoding.Raw,
            serialization.PrivateFormat.Raw,
            serialization.NoEncryption(),
        )
        payload = {
            **self.public_dict(),
            "private_key_b64": _b64encode(private_raw),
        }
        Path(path).write_text(json.dumps(payload, indent=2), encoding="utf-8")

    @classmethod
    def load(cls, path: str | Path) -> "AgentIdentity":
        payload = json.loads(Path(path).read_text(encoding="utf-8"))
        private_key = Ed25519PrivateKey.from_private_bytes(
            _b64decode(payload["private_key_b64"])
        )
        identity = cls(
            name=payload["name"],
            principal=payload["principal"],
            public_key_b64=payload["public_key_b64"],
            private_key=private_key,
        )
        # The stored public key must match the private key, or the file was
        # tampered with / corrupted.
        derived = _b64encode(
            private_key.public_key().public_bytes(
                serialization.Encoding.Raw, serialization.PublicFormat.Raw
            )
        )
        if derived != identity.public_key_b64:
            raise ValidationError("identity file: public/private key mismatch")
        return identity


def verify_signature(public_key_b64: str, data: bytes, signature_b64: str) -> bool:
    """Verify an Ed25519 signature; returns False instead of raising."""
    try:
        public_key = Ed25519PublicKey.from_public_bytes(_b64decode(public_key_b64))
        public_key.verify(_b64decode(signature_b64), data)
        return True
    except (InvalidSignature, ValueError, TypeError):
        return False
