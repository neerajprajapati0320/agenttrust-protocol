"""AgentTrustService: orchestrates mandate, recorder, ledger, verifier,
disputes, and the payment rail into the deal lifecycle.

The service keeps deals and flight recorders in memory and money movements
in the (simulated) ledger. That is deliberate MVP scope: the protocol
objects — signed mandates, hash-chained receipts, evidence bundles — are
the product; durable multi-process storage is a roadmap item.

Key custody note: for the in-process SDK/demo/MCP, agent identities
(including private keys) live in this process so deals can be dual-signed
conveniently. In production each agent signs client-side with its own key
and the service only ever sees public keys and signatures. Never build a
hosted version that custodies users' private keys.
"""

from __future__ import annotations

import threading
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Callable, Mapping, Optional

from .canonical import hash_file_bundle
from .dispute import (
    Dispute,
    LLMJudgeAdapter,
    RubricCriterion,
    StubLLMJudge,
    outcome_for_score,
    rubric_score,
)
from .errors import (
    IdempotencyConflictError,
    InvalidTransitionError,
    NotFoundError,
    ValidationError,
)
from .identity import AgentIdentity
from .ledger import SimulatedLedger
from .mandate import Mandate
from .rails import PaymentRail, SimulatedRail
from .recorder import FlightRecorder
from .states import DealState, assert_transition
from .verifier import VerificationResult, verify_deliverable

# Disputed deals above this amount (minor units) need human approval before
# settlement. Default: 100_000 paise = INR 1,000. Configurable per service.
DEFAULT_HUMAN_APPEAL_THRESHOLD_MINOR = 100_000


@dataclass
class Deal:
    deal_id: str
    mandate: Mandate
    state: DealState = DealState.DRAFT
    outcome: Optional[str] = None  # released | refunded | partial_split
    seller_amount_minor: Optional[int] = None
    buyer_amount_minor: Optional[int] = None
    deliverable_files: dict[str, str] = field(default_factory=dict)
    deliverable_hash: Optional[str] = None
    submitted_at: Optional[str] = None
    verification: Optional[VerificationResult] = None
    dispute: Optional[Dispute] = None
    rail_references: list[dict] = field(default_factory=list)
    created_at: str = field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )

    def to_dict(self) -> dict:
        return {
            "deal_id": self.deal_id,
            "state": self.state.value,
            "outcome": self.outcome,
            "mandate": self.mandate.to_dict(),
            "amount_minor": self.mandate.amount_minor,
            "currency": self.mandate.currency,
            "seller_amount_minor": self.seller_amount_minor,
            "buyer_amount_minor": self.buyer_amount_minor,
            "deliverable_hash": self.deliverable_hash,
            "deliverable_files": sorted(self.deliverable_files),
            "submitted_at": self.submitted_at,
            "verification": self.verification.to_dict() if self.verification else None,
            "dispute": self.dispute.to_dict() if self.dispute else None,
            "rail_references": list(self.rail_references),
            "created_at": self.created_at,
        }


class AgentTrustService:
    def __init__(
        self,
        db_path: str = ":memory:",
        human_appeal_threshold_minor: int = DEFAULT_HUMAN_APPEAL_THRESHOLD_MINOR,
        verifier_timeout_seconds: float = 30.0,
        llm_judge: Optional[LLMJudgeAdapter] = None,
        rail: Optional[PaymentRail] = None,
    ) -> None:
        self.ledger = SimulatedLedger(db_path)
        self.rail: PaymentRail = rail or SimulatedRail(self.ledger)
        self.human_appeal_threshold_minor = human_appeal_threshold_minor
        self.verifier_timeout_seconds = verifier_timeout_seconds
        self.llm_judge: LLMJudgeAdapter = llm_judge or StubLLMJudge()
        self._agents: dict[str, AgentIdentity] = {}
        self._deals: dict[str, Deal] = {}
        self._recorders: dict[str, FlightRecorder] = {}
        self._test_bundles: dict[str, dict[str, str]] = {}
        self._idempotency: dict[str, tuple[str, dict]] = {}
        # Replay protection: every accepted mandate nonce is remembered;
        # the same signed mandate can never create a second deal.
        self._seen_mandate_nonces: set[str] = set()
        self._lock = threading.RLock()

    # -- agents -----------------------------------------------------------

    def register_agent(self, identity: AgentIdentity) -> dict:
        with self._lock:
            self._agents[identity.agent_id] = identity
            return identity.public_dict()

    def create_agent(
        self,
        name: str,
        principal: str,
        initial_balance_minor: int = 0,
        currency: str = "INR",
    ) -> AgentIdentity:
        identity = AgentIdentity.generate(name, principal)
        self.register_agent(identity)
        if initial_balance_minor:
            self.ledger.fund_agent(identity.agent_id, initial_balance_minor, currency)
        return identity

    def get_agent(self, agent_id: str) -> AgentIdentity:
        identity = self._agents.get(agent_id)
        if identity is None:
            raise NotFoundError(f"unknown agent: {agent_id}")
        return identity

    def agent_balance(self, agent_id: str, currency: str = "INR") -> int:
        self.get_agent(agent_id)
        return self.ledger.agent_balance(agent_id, currency)

    def fund_agent(
        self, agent_id: str, amount_minor: int, currency: str = "INR"
    ) -> int:
        """Simulated top-up from the faucet. Demo money only."""
        self.get_agent(agent_id)
        self.ledger.fund_agent(agent_id, amount_minor, currency)
        return self.ledger.agent_balance(agent_id, currency)

    # -- idempotency --------------------------------------------------------

    def _idempotent(
        self, key: Optional[str], operation: str, fn: Callable[[], dict]
    ) -> dict:
        """Run ``fn`` once per idempotency key; replays return the stored
        result without re-executing (no double hold, no double release)."""
        if key is None:
            return fn()
        with self._lock:
            existing = self._idempotency.get(key)
            if existing is not None:
                stored_operation, stored_result = existing
                if stored_operation != operation:
                    raise IdempotencyConflictError(
                        f"idempotency key {key!r} was already used for "
                        f"{stored_operation}, not {operation}"
                    )
                return dict(stored_result)
            result = fn()
            self._idempotency[key] = (operation, dict(result))
            return result

    # -- deal lifecycle -----------------------------------------------------

    def create_deal(
        self,
        buyer_agent_id: str,
        seller_agent_id: str,
        title: str,
        deliverables: list[str],
        acceptance_criteria: list[str],
        test_bundle: Mapping[str, str],
        amount_minor: int,
        currency: str = "INR",
        deadline: Optional[str] = None,
        dispute_window_hours: int = 72,
        timeout_default: str = "refund",
        idempotency_key: Optional[str] = None,
    ) -> dict:
        def _create() -> dict:
            buyer = self.get_agent(buyer_agent_id)
            seller = self.get_agent(seller_agent_id)
            if not test_bundle:
                raise ValidationError("acceptance test bundle is empty")
            bundle = dict(test_bundle)
            mandate = Mandate(
                buyer_agent_id=buyer.agent_id,
                seller_agent_id=seller.agent_id,
                buyer_principal=buyer.principal,
                seller_principal=seller.principal,
                title=title,
                deliverables=list(deliverables),
                acceptance_criteria=list(acceptance_criteria),
                acceptance_bundle_hash=hash_file_bundle(bundle),
                amount_minor=amount_minor,
                currency=currency,
                deadline=deadline
                or (datetime.now(timezone.utc) + timedelta(days=3)).isoformat(),
                dispute_window_hours=dispute_window_hours,
                timeout_default=timeout_default,
            )
            mandate.sign(buyer)
            mandate.sign(seller)
            self._consume_mandate_nonce(mandate)
            if not mandate.verify_both(buyer.public_key_b64, seller.public_key_b64):
                raise ValidationError("mandate signatures do not verify")

            deal = Deal(deal_id=f"deal_{uuid.uuid4().hex}", mandate=mandate)
            recorder = FlightRecorder(deal.deal_id)
            recorder.append(
                "deal_created",
                actor=buyer,
                payload={
                    "mandate_id": mandate.mandate_id,
                    "mandate_hash": mandate.mandate_hash(),
                    "acceptance_bundle_hash": mandate.acceptance_bundle_hash,
                    "amount_minor": mandate.amount_minor,
                    "currency": mandate.currency,
                    "simulated": True,
                },
                countersigners=[seller],
            )
            with self._lock:
                self._deals[deal.deal_id] = deal
                self._recorders[deal.deal_id] = recorder
                self._test_bundles[deal.deal_id] = bundle
            return deal.to_dict()

        return self._idempotent(idempotency_key, "create_deal", _create)

    def _consume_mandate_nonce(self, mandate: Mandate) -> None:
        with self._lock:
            if mandate.nonce in self._seen_mandate_nonces:
                raise ValidationError(
                    "mandate nonce already used: replayed mandate rejected"
                )
            self._seen_mandate_nonces.add(mandate.nonce)

    def accept_signed_mandate(
        self, mandate: Mandate, test_bundle: Mapping[str, str]
    ) -> dict:
        """Create a deal from an externally dual-signed mandate.

        Forged/tampered signatures, an expired mandate, a test bundle
        that does not match the signed bundle hash, or a replayed nonce
        are all rejected before any deal exists.
        """
        buyer = self.get_agent(mandate.buyer_agent_id)
        seller = self.get_agent(mandate.seller_agent_id)
        if not mandate.verify_both(buyer.public_key_b64, seller.public_key_b64):
            raise ValidationError("mandate signatures do not verify")
        if mandate.is_expired():
            raise ValidationError("mandate has expired")
        if hash_file_bundle(dict(test_bundle)) != mandate.acceptance_bundle_hash:
            raise ValidationError(
                "test bundle does not match the signed acceptance_bundle_hash"
            )
        self._consume_mandate_nonce(mandate)
        deal = Deal(deal_id=f"deal_{uuid.uuid4().hex}", mandate=mandate)
        recorder = FlightRecorder(deal.deal_id)
        recorder.append(
            "deal_created", actor=buyer,
            payload={"mandate_id": mandate.mandate_id,
                     "mandate_hash": mandate.mandate_hash(),
                     "amount_minor": mandate.amount_minor,
                     "currency": mandate.currency, "simulated": True},
            countersigners=[seller],
        )
        with self._lock:
            self._deals[deal.deal_id] = deal
            self._recorders[deal.deal_id] = recorder
            self._test_bundles[deal.deal_id] = dict(test_bundle)
        return deal.to_dict()

    def get_deal(self, deal_id: str) -> dict:
        return self._deal(deal_id).to_dict()

    def list_deals(self) -> list[dict]:
        return [deal.to_dict() for deal in self._deals.values()]

    def _deal(self, deal_id: str) -> Deal:
        deal = self._deals.get(deal_id)
        if deal is None:
            raise NotFoundError(f"unknown deal: {deal_id}")
        return deal

    def _transition(
        self,
        deal: Deal,
        target: DealState,
        actor: AgentIdentity,
        event_type: str,
        payload: Optional[dict] = None,
        countersigners: tuple[AgentIdentity, ...] = (),
    ) -> None:
        assert_transition(deal.state, target)
        deal.state = target
        self._recorders[deal.deal_id].append(
            event_type,
            actor=actor,
            payload={"state": target.value, **(payload or {})},
            countersigners=countersigners,
        )

    def fund_deal(
        self, deal_id: str, idempotency_key: Optional[str] = None
    ) -> dict:
        def _fund() -> dict:
            deal = self._deal(deal_id)
            if deal.mandate.is_expired():
                raise ValidationError("mandate has expired; cannot fund")
            buyer = self.get_agent(deal.mandate.buyer_agent_id)
            seller = self.get_agent(deal.mandate.seller_agent_id)
            assert_transition(deal.state, DealState.FUNDED)
            # Record the funding event first so the ledger movement can cite
            # its hash; if the rail rejects (insufficient funds), roll the
            # state back and mark the event as failed in a follow-up event.
            recorder = self._recorders[deal_id]
            event = recorder.append(
                "funding_requested",
                actor=buyer,
                payload={
                    "amount_minor": deal.mandate.amount_minor,
                    "currency": deal.mandate.currency,
                    "simulated": True,
                },
                countersigners=[seller],
            )
            try:
                result = self.rail.hold(
                    deal_id=deal_id,
                    buyer_agent_id=buyer.agent_id,
                    amount_minor=deal.mandate.amount_minor,
                    currency=deal.mandate.currency,
                    event_hash=event.event_hash,
                    idempotency_key=idempotency_key,
                )
            except Exception as exc:
                recorder.append(
                    "funding_failed",
                    actor=buyer,
                    payload={"error": type(exc).__name__, "message": str(exc)},
                )
                raise
            deal.rail_references.append(result.to_dict())
            self._transition(
                deal,
                DealState.FUNDED,
                actor=buyer,
                event_type="deal_funded",
                payload={"rail_reference": result.reference, "simulated": True},
                countersigners=(seller,),
            )
            return deal.to_dict()

        return self._idempotent(idempotency_key, f"fund_deal:{deal_id}", _fund)

    def start_work(self, deal_id: str) -> dict:
        deal = self._deal(deal_id)
        seller = self.get_agent(deal.mandate.seller_agent_id)
        self._transition(deal, DealState.IN_PROGRESS, actor=seller,
                         event_type="work_started")
        return deal.to_dict()

    def submit_deliverable(
        self,
        deal_id: str,
        files: Mapping[str, str],
        idempotency_key: Optional[str] = None,
    ) -> dict:
        def _submit() -> dict:
            deal = self._deal(deal_id)
            seller = self.get_agent(deal.mandate.seller_agent_id)
            buyer = self.get_agent(deal.mandate.buyer_agent_id)
            if not files:
                raise ValidationError("deliverable bundle is empty")
            if deal.deliverable_hash is not None:
                raise InvalidTransitionError(
                    "deliverable already submitted; replayed submit rejected"
                )
            if deal.state == DealState.FUNDED:
                self._transition(deal, DealState.IN_PROGRESS, actor=seller,
                                 event_type="work_started")
            deal.deliverable_files = dict(files)
            deal.deliverable_hash = hash_file_bundle(deal.deliverable_files)
            deal.submitted_at = datetime.now(timezone.utc).isoformat()
            self._transition(
                deal,
                DealState.SUBMITTED,
                actor=seller,
                event_type="deliverable_submitted",
                payload={
                    "deliverable_hash": deal.deliverable_hash,
                    "files": sorted(deal.deliverable_files),
                },
                countersigners=(buyer,),
            )
            return deal.to_dict()

        return self._idempotent(
            idempotency_key, f"submit_deliverable:{deal_id}", _submit
        )

    def _run_verification(self, deal: Deal) -> VerificationResult:
        bundle = self._test_bundles[deal.deal_id]
        # The bundle actually run must be the bundle locked in the mandate.
        if hash_file_bundle(bundle) != deal.mandate.acceptance_bundle_hash:
            raise ValidationError(
                "stored acceptance bundle does not match the signed mandate hash"
            )
        result = verify_deliverable(
            deal.deliverable_files,
            bundle,
            timeout_seconds=self.verifier_timeout_seconds,
        )
        deal.verification = result
        return result

    def _settle(
        self,
        deal: Deal,
        outcome_state: DealState,
        outcome: str,
        seller_amount: int,
        buyer_amount: int,
        actor: AgentIdentity,
        event_payload: dict,
    ) -> None:
        buyer = self.get_agent(deal.mandate.buyer_agent_id)
        seller = self.get_agent(deal.mandate.seller_agent_id)
        recorder = self._recorders[deal.deal_id]
        decision = recorder.append(
            "settlement_decided",
            actor=actor,
            payload={
                "outcome": outcome,
                "seller_amount_minor": seller_amount,
                "buyer_amount_minor": buyer_amount,
                "currency": deal.mandate.currency,
                "simulated": True,
                **event_payload,
            },
            countersigners=[buyer, seller],
        )
        amount = deal.mandate.amount_minor
        currency = deal.mandate.currency
        if seller_amount == amount and buyer_amount == 0:
            result = self.rail.release(
                deal.deal_id, seller.agent_id, amount, currency,
                event_hash=decision.event_hash,
            )
        elif buyer_amount == amount and seller_amount == 0:
            result = self.rail.refund(
                deal.deal_id, buyer.agent_id, amount, currency,
                event_hash=decision.event_hash,
            )
        else:
            result = self.rail.partial_split(
                deal.deal_id, buyer.agent_id, seller.agent_id,
                seller_amount, buyer_amount, currency,
                event_hash=decision.event_hash,
            )
        deal.rail_references.append(result.to_dict())
        deal.outcome = outcome
        deal.seller_amount_minor = seller_amount
        deal.buyer_amount_minor = buyer_amount
        self._transition(
            deal, outcome_state, actor=actor, event_type=f"deal_{outcome}",
            payload={"rail_reference": result.reference, "simulated": True},
            countersigners=(buyer, seller),
        )
        self._transition(
            deal, DealState.SETTLED, actor=actor, event_type="deal_settled",
            payload={"outcome": outcome, "simulated": True},
            countersigners=(buyer, seller),
        )

    def verify_deal(
        self, deal_id: str, idempotency_key: Optional[str] = None
    ) -> dict:
        """Run acceptance tests; pass releases to seller, fail refunds buyer."""
        def _verify() -> dict:
            deal = self._deal(deal_id)
            buyer = self.get_agent(deal.mandate.buyer_agent_id)
            self._transition(deal, DealState.VERIFYING, actor=buyer,
                             event_type="verification_started")
            result = self._run_verification(deal)
            self._recorders[deal_id].append(
                "verification_completed",
                actor=buyer,
                payload={
                    "passed": result.passed,
                    "pass_fraction": result.pass_fraction,
                    "deliverable_hash": result.deliverable_hash,
                    "bundle_hash": result.bundle_hash,
                    "timed_out": result.timed_out,
                },
            )
            amount = deal.mandate.amount_minor
            if result.passed:
                self._settle(
                    deal, DealState.RELEASED, "released",
                    seller_amount=amount, buyer_amount=0, actor=buyer,
                    event_payload={"reason": "acceptance_tests_passed"},
                )
            else:
                self._settle(
                    deal, DealState.REFUNDED, "refunded",
                    seller_amount=0, buyer_amount=amount, actor=buyer,
                    event_payload={"reason": "acceptance_tests_failed"},
                )
            return deal.to_dict()

        return self._idempotent(idempotency_key, f"verify_deal:{deal_id}", _verify)

    # -- disputes -----------------------------------------------------------

    def raise_dispute(
        self,
        deal_id: str,
        raised_by_agent_id: str,
        reason: str,
        idempotency_key: Optional[str] = None,
    ) -> dict:
        def _raise() -> dict:
            deal = self._deal(deal_id)
            raiser = self.get_agent(raised_by_agent_id)
            if raised_by_agent_id not in (
                deal.mandate.buyer_agent_id,
                deal.mandate.seller_agent_id,
            ):
                raise ValidationError("only a deal party can raise a dispute")
            if not reason.strip():
                raise ValidationError("dispute reason is required")
            dispute = Dispute(
                deal_id=deal_id,
                raised_by_agent_id=raised_by_agent_id,
                reason=reason,
                human_appeal_required=(
                    deal.mandate.amount_minor > self.human_appeal_threshold_minor
                ),
            )
            self._transition(
                deal, DealState.DISPUTED, actor=raiser,
                event_type="dispute_raised",
                payload={"dispute_id": dispute.dispute_id, "reason": reason},
            )
            deal.dispute = dispute
            return deal.to_dict()

        return self._idempotent(idempotency_key, f"raise_dispute:{deal_id}", _raise)

    def resolve_dispute(
        self, deal_id: str, human_approved: bool = False
    ) -> dict:
        """Score the dispute with the deterministic rubric and settle.

        Rubric: acceptance-test pass fraction (weight 0.8) + timeliness
        (weight 0.2). The LLM judge, if configured, contributes an advisory
        opinion recorded in the evidence bundle; it cannot change the split.
        Above the appeal threshold, settlement waits for ``human_approved``.
        """
        deal = self._deal(deal_id)
        if deal.state != DealState.DISPUTED or deal.dispute is None:
            raise InvalidTransitionError(f"deal {deal_id} is not in DISPUTED state")
        dispute = deal.dispute
        buyer = self.get_agent(deal.mandate.buyer_agent_id)

        if deal.deliverable_files:
            result = self._run_verification(deal)
            test_score = result.pass_fraction
        else:
            test_score = 0.0
        on_time = True
        if deal.submitted_at:
            on_time = datetime.fromisoformat(deal.submitted_at) <= datetime.fromisoformat(
                deal.mandate.deadline
            )
        criteria = [
            RubricCriterion("acceptance_tests", weight=0.8, score=test_score),
            RubricCriterion("timeliness", weight=0.2, score=1.0 if on_time else 0.0),
        ]
        score = rubric_score(criteria)
        outcome, seller_bps = outcome_for_score(score)
        dispute.rubric = criteria
        dispute.score = score
        dispute.outcome = outcome
        dispute.seller_share_bps = seller_bps
        dispute.llm_advisory = self.llm_judge.judge(self.get_evidence(deal_id))

        self._recorders[deal_id].append(
            "dispute_scored",
            actor=buyer,
            payload={
                "dispute_id": dispute.dispute_id,
                "score": score,
                "outcome": outcome,
                "seller_share_bps": seller_bps,
                "rubric": [c.to_dict() for c in criteria],
                "human_appeal_required": dispute.human_appeal_required,
            },
        )

        if dispute.human_appeal_required and not human_approved:
            dispute.status = "pending_human_appeal"
            self._recorders[deal_id].append(
                "dispute_pending_human_appeal",
                actor=buyer,
                payload={"dispute_id": dispute.dispute_id},
            )
            return deal.to_dict()

        amount = deal.mandate.amount_minor
        seller_amount = amount * seller_bps // 10_000
        buyer_amount = amount - seller_amount
        state = {
            "full_release": DealState.RELEASED,
            "full_refund": DealState.REFUNDED,
            "partial_split": DealState.PARTIAL,
        }[outcome]
        settled_outcome = {
            "full_release": "released",
            "full_refund": "refunded",
            "partial_split": "partial_split",
        }[outcome]
        self._settle(
            deal, state, settled_outcome,
            seller_amount=seller_amount, buyer_amount=buyer_amount, actor=buyer,
            event_payload={
                "reason": "dispute_resolution",
                "dispute_id": dispute.dispute_id,
                "score": score,
            },
        )
        dispute.status = "resolved"
        dispute.resolved_at = datetime.now(timezone.utc).isoformat()
        return deal.to_dict()

    # -- timeout / cancel -----------------------------------------------------

    def expire_deal(self, deal_id: str) -> dict:
        """Apply the mandate's timeout default after the deadline passes.

        Unfunded deals expire; funded deals with no submission follow the
        signed timeout_default (refund by default, or open a dispute).
        """
        deal = self._deal(deal_id)
        if not deal.mandate.deadline_passed():
            raise ValidationError("deal deadline has not passed yet")
        buyer = self.get_agent(deal.mandate.buyer_agent_id)
        if deal.state == DealState.DRAFT:
            self._transition(deal, DealState.EXPIRED, actor=buyer,
                             event_type="deal_expired")
            return deal.to_dict()
        if deal.state in (DealState.FUNDED, DealState.IN_PROGRESS):
            if deal.mandate.timeout_default == "refund":
                self._settle(
                    deal, DealState.REFUNDED, "refunded",
                    seller_amount=0, buyer_amount=deal.mandate.amount_minor,
                    actor=buyer, event_payload={"reason": "deadline_timeout"},
                )
                return deal.to_dict()
            if deal.mandate.timeout_default == "dispute":
                return self.raise_dispute(
                    deal_id, buyer.agent_id, "deadline passed without submission"
                )
            raise ValidationError(
                "timeout_default=release requires a submission to verify first"
            )
        raise InvalidTransitionError(
            f"deal in state {deal.state.value} cannot expire"
        )

    def cancel_deal(self, deal_id: str) -> dict:
        deal = self._deal(deal_id)
        buyer = self.get_agent(deal.mandate.buyer_agent_id)
        if deal.state == DealState.FUNDED:
            # Funded cancellation refunds the buyer in full.
            self._settle(
                deal, DealState.REFUNDED, "refunded",
                seller_amount=0, buyer_amount=deal.mandate.amount_minor,
                actor=buyer, event_payload={"reason": "cancelled_after_funding"},
            )
            return deal.to_dict()
        self._transition(deal, DealState.CANCELLED, actor=buyer,
                         event_type="deal_cancelled")
        return deal.to_dict()

    # -- evidence -------------------------------------------------------------

    def get_evidence(self, deal_id: str) -> dict:
        """Exportable evidence bundle: everything a third party needs to
        audit the deal without trusting this service's word for it."""
        deal = self._deal(deal_id)
        recorder = self._recorders[deal_id]
        buyer = self.get_agent(deal.mandate.buyer_agent_id)
        seller = self.get_agent(deal.mandate.seller_agent_id)
        public_keys = {
            buyer.agent_id: buyer.public_key_b64,
            seller.agent_id: seller.public_key_b64,
        }
        return {
            "deal_id": deal_id,
            "simulated": True,
            "notice": (
                "Simulated escrow: no real money moved. Evidence proves what "
                "was agreed, delivered, and verified — not a payment record."
            ),
            "state": deal.state.value,
            "outcome": deal.outcome,
            "mandate": deal.mandate.to_dict(),
            "mandate_hash": deal.mandate.mandate_hash(),
            "mandate_signatures_valid": deal.mandate.verify_both(
                buyer.public_key_b64, seller.public_key_b64
            ),
            "agents": [buyer.public_dict(), seller.public_dict()],
            "deliverable_hash": deal.deliverable_hash,
            "deliverable_files": sorted(deal.deliverable_files),
            "verification": deal.verification.to_dict() if deal.verification else None,
            "dispute": deal.dispute.to_dict() if deal.dispute else None,
            "events": recorder.export(),
            "chain_head_hash": recorder.head_hash,
            "chain_valid": recorder.verify_chain(public_keys=public_keys),
            "ledger_entries": self.ledger.entries_for_deal(deal_id),
            "escrow_balance_minor": self.ledger.escrow_balance(
                deal_id, deal.mandate.currency
            ),
        }
