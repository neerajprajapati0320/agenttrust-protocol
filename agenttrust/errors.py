"""Typed errors raised by the AgentTrust protocol core."""


class AgentTrustError(Exception):
    """Base class for all AgentTrust errors."""


class ValidationError(AgentTrustError):
    """Input failed protocol validation."""


class NotFoundError(AgentTrustError):
    """Referenced agent, deal, or dispute does not exist."""


class InvalidTransitionError(AgentTrustError):
    """Deal state machine rejected a transition."""


class InsufficientFundsError(AgentTrustError):
    """A debit would drive a non-faucet account negative."""


class SignatureError(AgentTrustError):
    """A signature is missing or does not verify."""


class IdempotencyConflictError(AgentTrustError):
    """An idempotency key was reused for a different operation."""


class RailNotConfiguredError(AgentTrustError):
    """A payment-rail adapter stub was called without a real integration."""


class VerifierBackendError(AgentTrustError):
    """The configured verifier backend is unavailable or misconfigured."""
