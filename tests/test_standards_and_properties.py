"""Standards exports (AAT/AP2) + hypothesis property tests."""

from hypothesis import given, settings
from hypothesis import strategies as st

from agenttrust import AgentTrustClient
from agenttrust.errors import InvalidTransitionError
from agenttrust.mandate import Mandate
from agenttrust.standards import (
    export_aat_records,
    export_ap2_mandates,
    import_ap2_mandates,
)
from agenttrust.states import (
    TERMINAL_STATES,
    TRANSITIONS,
    DealState,
    assert_transition,
    can_transition,
)
from conftest import CORRECT, TEST_BUNDLE

AAT_MANDATORY = {
    "record_id", "timestamp", "agent_id", "principal", "agent_version",
    "session_id", "action_type", "action_detail", "outcome",
    "trust_level", "parent_record_id", "prev_hash", "record_phase",
}


def settled_client_and_deal():
    client = AgentTrustClient()
    buyer = client.create_agent("buyer-bot", "Acme Pvt Ltd", balance_minor=100_000)
    seller = client.create_agent("seller-bot", "Dev Studio LLP")
    deal = client.create_deal(
        buyer_agent_id=buyer.agent_id, seller_agent_id=seller.agent_id,
        title="Math utils", deliverables=["solution.py with add/multiply"],
        acceptance_criteria=["tests pass"], test_bundle=TEST_BUNDLE,
        amount_minor=50_000, currency="INR",
    )
    client.fund_deal(deal["deal_id"])
    client.submit_deliverable(deal["deal_id"], CORRECT)
    client.verify_deal(deal["deal_id"])
    return client, deal["deal_id"]


def test_aat_export_has_mandatory_fields_and_chain():
    client, deal_id = settled_client_and_deal()
    records = export_aat_records(client.get_evidence(deal_id))
    assert records
    for record in records:
        assert AAT_MANDATORY <= set(record)
        assert record["principal"]["authority_ref"]
    assert records[0]["parent_record_id"] is None
    assert records[0]["prev_hash"] is None
    for prev, cur in zip(records, records[1:]):
        assert cur["parent_record_id"] == prev["record_id"]
        assert cur["prev_hash"] == prev["action_detail"]["event_hash"]


def test_ap2_export_import_round_trip():
    client, deal_id = settled_client_and_deal()
    bundle = client.get_evidence(deal_id)
    mandate = Mandate.from_dict(bundle["mandate"])
    exported = export_ap2_mandates(mandate)
    assert exported["payment_mandate"]["payment_amount"] == {
        "amount_minor": 50_000, "currency": "INR"
    }
    fields = import_ap2_mandates(exported)
    assert fields["amount_minor"] == mandate.amount_minor
    assert fields["acceptance_bundle_hash"] == mandate.acceptance_bundle_hash
    assert fields["missing_for_verified_delivery"] == []


def test_ap2_import_reports_missing_verified_delivery_fields():
    bare_ap2 = {
        "checkout_mandate": {"checkout": {"line_items": []}},
        "payment_mandate": {
            "payee": "Shop", "payment_amount": {"amount_minor": 100,
                                                "currency": "INR"},
        },
    }
    fields = import_ap2_mandates(bare_ap2)
    assert "acceptance_bundle_hash" in fields["missing_for_verified_delivery"]


# -- property-based state machine tests ------------------------------------

STATES = st.sampled_from(list(DealState))


@given(current=STATES, target=STATES)
@settings(max_examples=200)
def test_transition_allowed_iff_in_table(current, target):
    if can_transition(current, target):
        assert_transition(current, target)  # must not raise
    else:
        try:
            assert_transition(current, target)
        except InvalidTransitionError:
            pass
        else:
            raise AssertionError(f"{current}->{target} should be rejected")


@given(path=st.lists(STATES, max_size=30))
@settings(max_examples=200)
def test_terminal_states_are_absorbing(path):
    state = DealState.DRAFT
    for target in path:
        if state in TERMINAL_STATES:
            assert TRANSITIONS[state] == frozenset()
            assert not can_transition(state, target)
            break
        if can_transition(state, target):
            state = target


@given(start=STATES)
@settings(max_examples=50)
def test_every_state_reaches_terminal_or_is_terminal(start):
    # BFS: from any state, some path reaches a terminal state (no dead
    # non-terminal traps where money could be stuck forever).
    seen, frontier = {start}, [start]
    while frontier:
        nxt = []
        for state in frontier:
            for target in TRANSITIONS[state]:
                if target not in seen:
                    seen.add(target)
                    nxt.append(target)
        frontier = nxt
    assert seen & TERMINAL_STATES
