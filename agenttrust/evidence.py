"""Standalone verification of an exported evidence bundle.

A third party holding only the bundle JSON (from
``AgentTrustService.get_evidence``) can re-check, without trusting the
operator: the mandate hash, both mandate signatures, the hash-chained
countersigned event log, and that the chain head matches. Changing any
byte of the mandate or any event breaks one of these checks — that is
the tamper-evidence property demonstrated by examples/tamper_demo.py.

Honest limit: this proves the bundle is internally consistent and
signed by the named agents. It does not prove the operator never built
a second, different chain; anchor chain heads externally for that
(see docs/THREAT_MODEL.md).
"""

from __future__ import annotations

from .mandate import Mandate
from .recorder import Event, FlightRecorder


def verify_evidence_bundle(bundle: dict) -> dict:
    """Re-verify an exported evidence bundle from the bundle alone.

    Returns a dict of named checks plus ``valid`` (all checks passed).
    Malformed bundles return ``valid=False`` with the failing checks
    marked, instead of raising, so a tampered bundle is a clean FAIL.
    """
    checks = {
        "mandate_hash_matches": False,
        "mandate_signatures_valid": False,
        "chain_valid": False,
        "chain_head_matches": False,
    }
    try:
        mandate = Mandate.from_dict(bundle["mandate"])
        checks["mandate_hash_matches"] = (
            mandate.mandate_hash() == bundle.get("mandate_hash")
        )
        public_keys = {
            agent["agent_id"]: agent["public_key_b64"]
            for agent in bundle.get("agents", [])
        }
        buyer_key = public_keys.get(mandate.buyer_agent_id)
        seller_key = public_keys.get(mandate.seller_agent_id)
        if buyer_key and seller_key:
            checks["mandate_signatures_valid"] = mandate.verify_both(
                buyer_key, seller_key
            )
        events = [Event.from_dict(e) for e in bundle.get("events", [])]
        recorder = FlightRecorder(bundle["deal_id"])
        checks["chain_valid"] = bool(events) and recorder.verify_chain(
            public_keys=public_keys, events=events
        )
        checks["chain_head_matches"] = bool(events) and (
            events[-1].event_hash == bundle.get("chain_head_hash")
        )
    except (KeyError, TypeError, ValueError, AttributeError):
        pass
    return {**checks, "valid": all(checks.values())}
