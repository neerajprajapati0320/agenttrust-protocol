import pytest

from agenttrust import SimulatedLedger
from agenttrust.errors import InsufficientFundsError, ValidationError
from agenttrust.ledger import FAUCET_ACCOUNT


@pytest.fixture()
def ledger():
    led = SimulatedLedger()
    led.fund_agent("buyer", 100_000, "INR")
    return led


def test_hold_release_flow(ledger):
    ledger.hold("deal_1", "buyer", 40_000, "INR", event_hash="abc")
    assert ledger.agent_balance("buyer") == 60_000
    assert ledger.escrow_balance("deal_1") == 40_000
    ledger.release("deal_1", "seller", 40_000, "INR")
    assert ledger.agent_balance("seller") == 40_000
    assert ledger.escrow_balance("deal_1") == 0
    assert ledger.conservation_check()


def test_refund_flow(ledger):
    ledger.hold("deal_1", "buyer", 40_000, "INR")
    ledger.refund("deal_1", "buyer", 40_000, "INR")
    assert ledger.agent_balance("buyer") == 100_000
    assert ledger.escrow_balance("deal_1") == 0


def test_partial_split(ledger):
    ledger.hold("deal_1", "buyer", 50_000, "INR")
    ledger.partial_split("deal_1", "buyer", "seller", 30_000, 20_000, "INR")
    assert ledger.agent_balance("seller") == 30_000
    assert ledger.agent_balance("buyer") == 70_000
    assert ledger.escrow_balance("deal_1") == 0
    assert ledger.conservation_check()


def test_no_negative_balance(ledger):
    with pytest.raises(InsufficientFundsError):
        ledger.hold("deal_1", "buyer", 100_001, "INR")
    # Failed movement changed nothing.
    assert ledger.agent_balance("buyer") == 100_000
    assert ledger.escrow_balance("deal_1") == 0


def test_cannot_release_more_than_escrowed(ledger):
    ledger.hold("deal_1", "buyer", 10_000, "INR")
    with pytest.raises(InsufficientFundsError):
        ledger.release("deal_1", "seller", 10_001, "INR")


def test_invalid_amounts(ledger):
    with pytest.raises(ValidationError):
        ledger.hold("deal_1", "buyer", 0, "INR")
    with pytest.raises(ValidationError):
        ledger.fund_agent("buyer", -1, "INR")


def test_entries_tied_to_deal_and_event(ledger):
    ledger.hold("deal_1", "buyer", 40_000, "INR", event_hash="deadbeef")
    entries = ledger.entries_for_deal("deal_1")
    assert len(entries) == 2
    assert {e["delta_minor"] for e in entries} == {-40_000, 40_000}
    assert all(e["event_hash"] == "deadbeef" for e in entries)
    assert sum(e["delta_minor"] for e in entries) == 0


def test_conservation_with_faucet(ledger):
    ledger.hold("deal_1", "buyer", 25_000, "INR")
    ledger.partial_split("deal_1", "buyer", "seller", 10_000, 15_000, "INR")
    assert ledger.conservation_check()
    # The faucet is the only negative account, by exactly the funded amount.
    assert ledger.balance(FAUCET_ACCOUNT) == -100_000


def test_currency_isolation(ledger):
    ledger.fund_agent("buyer", 5_000, "USD")
    assert ledger.agent_balance("buyer", "INR") == 100_000
    assert ledger.agent_balance("buyer", "USD") == 5_000
    with pytest.raises(InsufficientFundsError):
        ledger.hold("deal_usd", "buyer", 5_001, "USD")
