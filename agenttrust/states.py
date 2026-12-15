"""Deal state machine.

Happy path::

    DRAFT -> FUNDED -> IN_PROGRESS -> SUBMITTED -> VERIFYING
          -> RELEASED -> SETTLED

Failure / dispute paths::

    VERIFYING -> REFUNDED -> SETTLED        (acceptance tests failed)
    SUBMITTED/IN_PROGRESS -> DISPUTED
    DISPUTED  -> RELEASED | REFUNDED | PARTIAL -> SETTLED
    DRAFT     -> CANCELLED | EXPIRED        (never funded)
    FUNDED/IN_PROGRESS -> REFUNDED          (deadline timeout default)

RELEASED / REFUNDED / PARTIAL record *how* the money moved; SETTLED is the
terminal state once the rail confirms the movement. In the simulated MVP
settlement is immediate, so deals pass through the outcome state into
SETTLED in the same operation, with every step recorded in the flight
recorder.
"""

from __future__ import annotations

from enum import Enum

from .errors import InvalidTransitionError


class DealState(str, Enum):
    DRAFT = "DRAFT"
    FUNDED = "FUNDED"
    IN_PROGRESS = "IN_PROGRESS"
    SUBMITTED = "SUBMITTED"
    VERIFYING = "VERIFYING"
    DISPUTED = "DISPUTED"
    RELEASED = "RELEASED"
    REFUNDED = "REFUNDED"
    PARTIAL = "PARTIAL"
    SETTLED = "SETTLED"
    EXPIRED = "EXPIRED"
    CANCELLED = "CANCELLED"


TRANSITIONS: dict[DealState, frozenset[DealState]] = {
    DealState.DRAFT: frozenset(
        {DealState.FUNDED, DealState.CANCELLED, DealState.EXPIRED}
    ),
    DealState.FUNDED: frozenset(
        {
            DealState.IN_PROGRESS,
            DealState.SUBMITTED,
            DealState.DISPUTED,
            DealState.REFUNDED,
            DealState.CANCELLED,
        }
    ),
    DealState.IN_PROGRESS: frozenset(
        {DealState.SUBMITTED, DealState.DISPUTED, DealState.REFUNDED}
    ),
    DealState.SUBMITTED: frozenset({DealState.VERIFYING, DealState.DISPUTED}),
    DealState.VERIFYING: frozenset(
        {
            DealState.RELEASED,
            DealState.REFUNDED,
            DealState.PARTIAL,
            DealState.DISPUTED,
        }
    ),
    DealState.DISPUTED: frozenset(
        {DealState.RELEASED, DealState.REFUNDED, DealState.PARTIAL}
    ),
    DealState.RELEASED: frozenset({DealState.SETTLED}),
    DealState.REFUNDED: frozenset({DealState.SETTLED}),
    DealState.PARTIAL: frozenset({DealState.SETTLED}),
    DealState.SETTLED: frozenset(),
    DealState.EXPIRED: frozenset(),
    DealState.CANCELLED: frozenset(),
}

TERMINAL_STATES = frozenset(
    {DealState.SETTLED, DealState.EXPIRED, DealState.CANCELLED}
)


def can_transition(current: DealState, target: DealState) -> bool:
    return target in TRANSITIONS[current]


def assert_transition(current: DealState, target: DealState) -> None:
    if not can_transition(current, target):
        raise InvalidTransitionError(
            f"deal cannot move from {current.value} to {target.value}"
        )
