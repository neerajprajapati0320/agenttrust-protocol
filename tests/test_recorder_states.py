import copy

import pytest

from agenttrust import AgentIdentity, DealState, FlightRecorder
from agenttrust.errors import InvalidTransitionError
from agenttrust.states import TRANSITIONS, assert_transition, can_transition


@pytest.fixture()
def parties():
    return (
        AgentIdentity.generate("buyer", "Buyer Principal"),
        AgentIdentity.generate("seller", "Seller Principal"),
    )


def test_hash_chain_and_countersignatures(parties):
    buyer, seller = parties
    recorder = FlightRecorder("deal_test")
    recorder.append("deal_created", actor=buyer, payload={"amount": 100},
                    countersigners=[seller])
    recorder.append("deal_funded", actor=buyer, payload={"amount": 100},
                    countersigners=[seller])
    keys = {buyer.agent_id: buyer.public_key_b64,
            seller.agent_id: seller.public_key_b64}
    assert recorder.verify_chain(public_keys=keys)
    events = recorder.events
    assert events[0].prev_hash == "0" * 64
    assert events[1].prev_hash == events[0].event_hash
    assert set(events[0].signatures) == {buyer.agent_id, seller.agent_id}


def test_chain_tamper_detection(parties):
    buyer, seller = parties
    recorder = FlightRecorder("deal_test")
    recorder.append("deal_created", actor=buyer, payload={"amount": 100})
    recorder.append("deal_funded", actor=buyer, payload={"amount": 100})
    tampered = copy.deepcopy(recorder.events)
    tampered[0].payload["amount"] = 999_999
    assert not recorder.verify_chain(events=tampered)


def test_chain_reorder_detection(parties):
    buyer, _ = parties
    recorder = FlightRecorder("deal_test")
    recorder.append("one", actor=buyer)
    recorder.append("two", actor=buyer)
    reordered = list(reversed(copy.deepcopy(recorder.events)))
    assert not recorder.verify_chain(events=reordered)


def test_chain_signature_tamper_detection(parties):
    buyer, seller = parties
    recorder = FlightRecorder("deal_test")
    recorder.append("deal_created", actor=buyer, countersigners=[seller])
    tampered = copy.deepcopy(recorder.events)
    # Forge the seller's countersignature with the buyer's.
    tampered[0].signatures[seller.agent_id] = tampered[0].signatures[buyer.agent_id]
    keys = {buyer.agent_id: buyer.public_key_b64,
            seller.agent_id: seller.public_key_b64}
    assert not recorder.verify_chain(public_keys=keys, events=tampered)


def test_valid_transitions():
    assert can_transition(DealState.DRAFT, DealState.FUNDED)
    assert can_transition(DealState.VERIFYING, DealState.RELEASED)
    assert can_transition(DealState.DISPUTED, DealState.PARTIAL)
    assert can_transition(DealState.PARTIAL, DealState.SETTLED)


def test_invalid_transitions_rejected():
    with pytest.raises(InvalidTransitionError):
        assert_transition(DealState.DRAFT, DealState.RELEASED)
    with pytest.raises(InvalidTransitionError):
        assert_transition(DealState.SETTLED, DealState.FUNDED)
    with pytest.raises(InvalidTransitionError):
        assert_transition(DealState.DRAFT, DealState.SUBMITTED)


def test_terminal_states_have_no_exits():
    for state in (DealState.SETTLED, DealState.EXPIRED, DealState.CANCELLED):
        assert TRANSITIONS[state] == frozenset()
