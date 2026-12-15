"""x402 testnet adapter: payment-requirements + facilitator verify/settle.

x402 settles HTTP-native stablecoin payments: a server answers 402 with
payment requirements, the client signs an authorization, and a
facilitator verifies/settles it on-chain. AgentTrust's role would be
the verification gate: only after acceptance tests pass does the seller
get paid.

What ships here, honestly scoped:
- Building x402 payment requirements for a deal (testnet defaults).
- Calling a facilitator's /verify and /settle endpoints with an
  already-signed payment payload (HTTP client injectable for tests).
- Signing itself needs a wallet/private key. This module never accepts
  or stores raw keys; ``sign_payment`` raises with the exact blocker.
  Wallet custody with per-mandate spend caps is an operator decision.
"""

from __future__ import annotations

import os
from typing import Optional

import httpx

from .errors import RailNotConfiguredError

# Base Sepolia testnet defaults; override via environment for other
# testnets. No mainnet default exists on purpose.
DEFAULT_NETWORK = "base-sepolia"
DEFAULT_FACILITATOR = "https://x402.org/facilitator"


def payment_requirements(
    *, deal_id: str, amount_minor: int, pay_to: str,
    network: Optional[str] = None, asset: str = "USDC",
) -> dict:
    """x402 `accepts` entry for one deal (amount in asset minor units)."""
    return {
        "scheme": "exact",
        "network": network or os.environ.get(
            "X402_NETWORK", DEFAULT_NETWORK
        ),
        "maxAmountRequired": str(amount_minor),
        "resource": f"agenttrust://deal/{deal_id}",
        "description": "Verified-delivery settlement (testnet)",
        "payTo": pay_to,
        "asset": asset,
        "extra": {"deal_id": deal_id},
    }


class X402TestnetClient:
    """Facilitator verify/settle for already-signed x402 payloads."""

    def __init__(
        self,
        facilitator_url: Optional[str] = None,
        transport: Optional[httpx.BaseTransport] = None,
    ) -> None:
        self.facilitator_url = (
            facilitator_url
            or os.environ.get("X402_FACILITATOR_URL", DEFAULT_FACILITATOR)
        ).rstrip("/")
        self._transport = transport

    def _post(self, path: str, payload: dict) -> dict:
        with httpx.Client(transport=self._transport, timeout=30) as client:
            resp = client.post(f"{self.facilitator_url}{path}", json=payload)
            resp.raise_for_status()
            return resp.json()

    def verify(self, payment_payload: dict, requirements: dict) -> dict:
        return self._post("/verify", {
            "paymentPayload": payment_payload,
            "paymentRequirements": requirements,
        })

    def settle(self, payment_payload: dict, requirements: dict) -> dict:
        return self._post("/settle", {
            "paymentPayload": payment_payload,
            "paymentRequirements": requirements,
        })

    def sign_payment(self, requirements: dict) -> dict:
        raise RailNotConfiguredError(
            "x402 signing needs a wallet with per-mandate spend caps; "
            "this repo never accepts raw private keys. Wire your wallet "
            "signer here and pass the signed payload to verify()/settle()."
        )
