import pytest

from agenttrust import AgentTrustClient, AgentTrustService

TEST_BUNDLE = {
    "test_solution.py": (
        "from solution import add, multiply\n\n"
        "def test_add():\n    assert add(2, 3) == 5\n\n"
        "def test_multiply():\n    assert multiply(6, 7) == 42\n"
    )
}
CORRECT = {"solution.py": "def add(a, b):\n    return a + b\n\n"
                          "def multiply(a, b):\n    return a * b\n"}
WRONG = {"solution.py": "def add(a, b):\n    return a - b\n\n"
                        "def multiply(a, b):\n    return a + b\n"}
PARTIAL = {"solution.py": "def add(a, b):\n    return a + b\n\n"
                          "def multiply(a, b):\n    return a + b\n"}


@pytest.fixture()
def client() -> AgentTrustClient:
    return AgentTrustClient(AgentTrustService(verifier_timeout_seconds=20))


@pytest.fixture()
def agents(client):
    buyer = client.create_agent("buyer", "Buyer Principal", balance_minor=1_000_000)
    seller = client.create_agent("seller", "Seller Principal", balance_minor=0)
    return buyer, seller


def make_deal(client, buyer, seller, amount_minor=50_000, **overrides):
    kwargs = dict(
        buyer_agent_id=buyer.agent_id,
        seller_agent_id=seller.agent_id,
        title="Math utils",
        deliverables=["solution.py with add/multiply"],
        acceptance_criteria=["All acceptance tests pass"],
        test_bundle=TEST_BUNDLE,
        amount_minor=amount_minor,
        currency="INR",
    )
    kwargs.update(overrides)
    return client.create_deal(**kwargs)
