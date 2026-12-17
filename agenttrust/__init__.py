"""AgentTrust Protocol — verified-delivery settlement for agent-to-agent
digital work.

MVP status: simulated escrow only. No real money moves through this
package; real funds must be held by a licensed payment aggregator or bank.
"""

from .canonical import canonical_json, hash_file_bundle, hash_object
from .data_verifiers import api_acceptance_bundle, csv_acceptance_bundle
from .evidence import verify_evidence_bundle
from .dispute import Dispute, RubricCriterion, StubLLMJudge, rubric_score
from .errors import (
    AgentTrustError,
    IdempotencyConflictError,
    InsufficientFundsError,
    InvalidTransitionError,
    NotFoundError,
    RailNotConfiguredError,
    SignatureError,
    ValidationError,
    VerifierBackendError,
)
from .identity import AgentIdentity, verify_signature
from .ledger import SimulatedLedger
from .mandate import Mandate
from .rails import (
    PaymentRail,
    RazorpayRouteRail,
    SimulatedRail,
    StripeConnectRail,
    X402Rail,
)
from .recorder import Event, FlightRecorder
from .sdk import AgentTrustClient
from .standards import export_aat_records, export_ap2_mandates, import_ap2_mandates
from .service import AgentTrustService, Deal
from .states import DealState
from .verifier import VerificationResult, verify_deliverable

__version__ = "0.2.1"

__all__ = [
    "AgentIdentity",
    "AgentTrustClient",
    "AgentTrustError",
    "AgentTrustService",
    "Deal",
    "DealState",
    "Dispute",
    "Event",
    "FlightRecorder",
    "IdempotencyConflictError",
    "InsufficientFundsError",
    "InvalidTransitionError",
    "Mandate",
    "NotFoundError",
    "PaymentRail",
    "RailNotConfiguredError",
    "RazorpayRouteRail",
    "RubricCriterion",
    "SignatureError",
    "SimulatedLedger",
    "SimulatedRail",
    "StripeConnectRail",
    "StubLLMJudge",
    "ValidationError",
    "VerifierBackendError",
    "api_acceptance_bundle",
    "csv_acceptance_bundle",
    "VerificationResult",
    "X402Rail",
    "canonical_json",
    "export_aat_records",
    "export_ap2_mandates",
    "import_ap2_mandates",
    "hash_file_bundle",
    "hash_object",
    "rubric_score",
    "verify_deliverable",
    "verify_evidence_bundle",
    "verify_signature",
    "__version__",
]
