"""Standards alignment exports: Agent Audit Trail + AP2 mapping.

Honesty first (see docs/STANDARDS.md for the full field tables):

- The IETF Agent Audit Trail (draft-sharif-agent-audit-trail) is an
  individual Internet-Draft, NOT an RFC or adopted standard.
  ``export_aat_records`` maps an evidence bundle onto the draft's
  mandatory record fields so the flight recorder can be consumed by
  AAT-style tooling; it does not claim conformance certification.
- Google AP2 (Agent Payments Protocol, now under FIDO Alliance
  governance) defines Checkout/Payment Mandates as verifiable
  credentials. AgentTrust's Smart Mandate is a different artifact for a
  different job (verified delivery). ``export_ap2_mandates`` produces an
  AP2-shaped view of the payment-relevant fields; it is NOT a signed AP2
  verifiable credential and must not be presented as one.
"""

from __future__ import annotations

import uuid

from .mandate import Mandate

# Flight-recorder event -> AAT action_type (draft registry values:
# tool_call, tool_response, decision, delegation, escalation, error,
# lifecycle). Settlement/dispute decisions are "decision"; the rest of
# the deal lifecycle is "lifecycle".
_AAT_ACTION_TYPES = {
    "settlement_decided": "decision",
    "dispute_raised": "escalation",
    "dispute_resolved": "decision",
    "funding_failed": "error",
    "verification_completed": "decision",
}


def export_aat_records(bundle: dict) -> list[dict]:
    """Map an evidence bundle's events to Agent Audit Trail records.

    Every record carries the draft's mandatory fields. Mapping choices
    that lose information are documented in docs/STANDARDS.md (e.g.
    trust_level is L1 self-signed identity; signatures stay in
    action_detail because AAT's signature envelope is ECDSA P-256 while
    AgentTrust signs with Ed25519).
    """
    agents = {a["agent_id"]: a for a in bundle.get("agents", [])}
    records: list[dict] = []
    parent_id = None
    prev_hash = None
    for event in bundle.get("events", []):
        actor = agents.get(event["actor_agent_id"], {})
        record_id = str(uuid.uuid5(uuid.NAMESPACE_URL, event["event_hash"]))
        records.append({
            "record_id": record_id,
            "timestamp": event["timestamp"],
            "agent_id": f"urn:agenttrust:agent:{event['actor_agent_id']}",
            "principal": {
                "principal_type": "organization",
                "principal_id": (
                    "urn:agenttrust:principal:"
                    + str(actor.get("principal", "unknown")).replace(" ", "-")
                ),
                "authority_ref": bundle.get("mandate", {}).get("mandate_id"),
            },
            "agent_version": "0.1.0",
            "session_id": str(
                uuid.uuid5(uuid.NAMESPACE_URL, bundle["deal_id"])
            ),
            "action_type": _AAT_ACTION_TYPES.get(
                event["event_type"], "lifecycle"
            ),
            "action_detail": {
                "event_type": event["event_type"],
                "seq": event["seq"],
                "payload": event["payload"],
                "event_hash": event["event_hash"],
                "signatures_ed25519": event.get("signatures", {}),
            },
            "outcome": (
                "failure" if event["event_type"] == "funding_failed"
                else "success"
            ),
            "trust_level": "L1",
            "parent_record_id": parent_id,
            "prev_hash": prev_hash,
            "record_phase": "post_execution",
        })
        parent_id = record_id
        prev_hash = event["event_hash"]
    return records


def export_ap2_mandates(mandate: Mandate) -> dict:
    """AP2-shaped view of a Smart Mandate (NOT a signed AP2 credential).

    Field mapping is documented in docs/STANDARDS.md. AgentTrust-only
    fields (acceptance criteria, test-bundle hash, dispute terms) ride
    in ``agenttrust_extensions`` because AP2 has no equivalent — that
    absence is exactly the verified-delivery gap.
    """
    checkout_hash = mandate.mandate_hash()
    return {
        "checkout_mandate": {
            "vct": "mandate.checkout.1",
            "checkout": {
                "line_items": [
                    {"description": d, "quantity": 1}
                    for d in mandate.deliverables
                ],
                "allowed_merchants": [mandate.seller_principal],
            },
            "checkout_hash": checkout_hash,
            "exp": mandate.expires_at,
        },
        "payment_mandate": {
            "vct": "mandate.payment.1",
            "payee": mandate.seller_principal,
            "payment_amount": {
                "amount_minor": mandate.amount_minor,
                "currency": mandate.currency,
            },
            "transaction_id": checkout_hash,
            "exp": mandate.expires_at,
        },
        "agenttrust_extensions": {
            "mandate_id": mandate.mandate_id,
            "buyer_agent_id": mandate.buyer_agent_id,
            "seller_agent_id": mandate.seller_agent_id,
            "buyer_principal": mandate.buyer_principal,
            "title": mandate.title,
            "acceptance_criteria": list(mandate.acceptance_criteria),
            "acceptance_bundle_hash": mandate.acceptance_bundle_hash,
            "deadline": mandate.deadline,
            "dispute_window_hours": mandate.dispute_window_hours,
            "timeout_default": mandate.timeout_default,
            "nonce": mandate.nonce,
            "created_at": mandate.created_at,
        },
        "_notice": (
            "AP2-shaped export for interoperability mapping only. This is "
            "not a signed AP2 verifiable credential."
        ),
    }


def import_ap2_mandates(data: dict) -> dict:
    """Extract Smart-Mandate fields from an AP2-shaped export.

    Round-trips ``export_ap2_mandates``. A genuine AP2 credential from
    another system will lack ``agenttrust_extensions``; the missing
    verified-delivery fields are then reported, not invented.
    """
    payment = data.get("payment_mandate", {})
    amount = payment.get("payment_amount", {})
    ext = data.get("agenttrust_extensions", {})
    fields = {
        "amount_minor": amount.get("amount_minor"),
        "currency": amount.get("currency"),
        "seller_principal": payment.get("payee"),
        "expires_at": payment.get("exp"),
        **{k: ext.get(k) for k in (
            "mandate_id", "buyer_agent_id", "seller_agent_id",
            "buyer_principal", "title", "acceptance_criteria",
            "acceptance_bundle_hash", "deadline", "dispute_window_hours",
            "timeout_default", "nonce", "created_at",
        )},
    }
    fields["deliverables"] = [
        item.get("description")
        for item in data.get("checkout_mandate", {})
        .get("checkout", {}).get("line_items", [])
    ]
    fields["missing_for_verified_delivery"] = [
        name for name in (
            "acceptance_criteria", "acceptance_bundle_hash", "deadline",
            "dispute_window_hours", "timeout_default",
        ) if fields.get(name) is None
    ]
    return fields
