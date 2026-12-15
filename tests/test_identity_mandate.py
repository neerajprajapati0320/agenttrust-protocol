import pytest

from agenttrust import AgentIdentity, Mandate, hash_file_bundle, verify_signature
from agenttrust.errors import SignatureError, ValidationError

BUNDLE = {"test_solution.py": "def test_x():\n    assert True\n"}


def make_mandate(buyer, seller, **overrides):
    kwargs = dict(
        buyer_agent_id=buyer.agent_id,
        seller_agent_id=seller.agent_id,
        buyer_principal=buyer.principal,
        seller_principal=seller.principal,
        title="Math utils",
        deliverables=["solution.py"],
        acceptance_criteria=["tests pass"],
        acceptance_bundle_hash=hash_file_bundle(BUNDLE),
        amount_minor=50_000,
        currency="INR",
        deadline="2030-01-01T00:00:00+00:00",
    )
    kwargs.update(overrides)
    return Mandate(**kwargs)


@pytest.fixture()
def parties():
    return (
        AgentIdentity.generate("buyer", "Buyer Principal"),
        AgentIdentity.generate("seller", "Seller Principal"),
    )


def test_identity_sign_and_verify():
    identity = AgentIdentity.generate("bot", "Principal")
    signature = identity.sign(b"hello")
    assert identity.verify(b"hello", signature)
    assert not identity.verify(b"tampered", signature)
    assert verify_signature(identity.public_key_b64, b"hello", signature)


def test_identity_save_load_roundtrip(tmp_path):
    identity = AgentIdentity.generate("bot", "Principal")
    path = tmp_path / "identity.json"
    identity.save(path)
    loaded = AgentIdentity.load(path)
    assert loaded.agent_id == identity.agent_id
    assert loaded.verify(b"data", loaded.sign(b"data"))


def test_public_only_identity_cannot_sign(parties):
    buyer, _ = parties
    public_only = AgentIdentity.from_public_key(
        buyer.name, buyer.principal, buyer.public_key_b64
    )
    with pytest.raises(SignatureError):
        public_only.sign(b"data")


def test_mandate_dual_sign_and_verify(parties):
    buyer, seller = parties
    mandate = make_mandate(buyer, seller)
    mandate.sign(buyer)
    assert not mandate.verify_both(buyer.public_key_b64, seller.public_key_b64)
    mandate.sign(seller)
    assert mandate.verify_both(buyer.public_key_b64, seller.public_key_b64)


def test_mandate_tamper_detection(parties):
    buyer, seller = parties
    mandate = make_mandate(buyer, seller)
    mandate.sign(buyer)
    mandate.sign(seller)
    mandate.amount_minor = 1  # tamper after signing
    assert not mandate.verify_both(buyer.public_key_b64, seller.public_key_b64)


def test_mandate_bundle_hash_tamper_detection(parties):
    buyer, seller = parties
    mandate = make_mandate(buyer, seller)
    mandate.sign(buyer)
    mandate.sign(seller)
    mandate.acceptance_bundle_hash = hash_file_bundle({"test_evil.py": "x"})
    assert not mandate.verify_both(buyer.public_key_b64, seller.public_key_b64)


def test_mandate_roundtrip_dict(parties):
    buyer, seller = parties
    mandate = make_mandate(buyer, seller)
    mandate.sign(buyer)
    mandate.sign(seller)
    restored = Mandate.from_dict(mandate.to_dict())
    assert restored.mandate_hash() == mandate.mandate_hash()
    assert restored.verify_both(buyer.public_key_b64, seller.public_key_b64)


def test_mandate_validation(parties):
    buyer, seller = parties
    with pytest.raises(ValidationError):
        make_mandate(buyer, buyer)
    with pytest.raises(ValidationError):
        make_mandate(buyer, seller, amount_minor=0)
    with pytest.raises(ValidationError):
        make_mandate(buyer, seller, amount_minor=-5)
    with pytest.raises(ValidationError):
        make_mandate(buyer, seller, timeout_default="keep")
    with pytest.raises(ValidationError):
        make_mandate(buyer, seller, deliverables=[])


def test_non_party_cannot_sign(parties):
    buyer, seller = parties
    outsider = AgentIdentity.generate("outsider", "Outsider Principal")
    mandate = make_mandate(buyer, seller)
    with pytest.raises(SignatureError):
        mandate.sign(outsider)
