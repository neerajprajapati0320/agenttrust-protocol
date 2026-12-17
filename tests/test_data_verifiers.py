"""CSV and API-response verifier tests: pass, fail, partial, hostile."""

import json

import pytest

from agenttrust import (
    AgentTrustClient,
    ValidationError,
    api_acceptance_bundle,
    csv_acceptance_bundle,
    verify_deliverable,
)

CSV_RULES = {
    "file": "sales.csv",
    "min_rows": 2,
    "max_rows": 10,
    "columns": {
        "city": {"type": "string", "nullable": False},
        "amount": {"type": "float", "min": 0, "nullable": False},
        "order_id": {"type": "int", "unique": True, "nullable": False},
    },
}
GOOD_CSV = "city,amount,order_id\nMumbai,1200.5,1\nDelhi,900,2\nPune,300,3\n"


def csv_result(content, rules=CSV_RULES):
    return verify_deliverable({"sales.csv": content},
                              csv_acceptance_bundle(rules))


def test_csv_good_passes_all_checks():
    result = csv_result(GOOD_CSV)
    assert result.passed
    assert result.pass_fraction == 1.0


def test_csv_wrong_type_and_negative_amount_fail():
    result = csv_result("city,amount,order_id\nMumbai,-5,1\nDelhi,abc,2\n")
    assert not result.passed
    failed = {t.name for t in result.tests if t.outcome == "failed"}
    assert "csv:column:amount" in failed


def test_csv_partial_score_between_zero_and_one():
    # Only the amount column is bad; schema/rows/other columns pass.
    result = csv_result("city,amount,order_id\nMumbai,-5,1\nDelhi,10,2\n")
    assert not result.passed
    assert 0 < result.pass_fraction < 1


def test_csv_missing_column_and_extra_column():
    result = csv_result("city,amount,extra\nMumbai,10,x\nDelhi,20,y\n")
    assert not result.passed
    failed = {t.name for t in result.tests if t.outcome == "failed"}
    assert "csv:columns_present" in failed
    assert "csv:no_extra_columns" in failed


def test_csv_row_count_range_and_duplicates_and_nulls():
    too_few = csv_result("city,amount,order_id\nMumbai,10,1\n")
    assert not too_few.passed
    dup = csv_result("city,amount,order_id\nMumbai,10,1\nDelhi,20,1\n")
    assert not dup.passed
    null = csv_result("city,amount,order_id\n,10,1\nDelhi,20,2\n")
    assert not null.passed


def test_csv_malformed_and_missing_file_fail_not_raise():
    assert not csv_result("").passed
    missing = verify_deliverable({"other.txt": "x"},
                                 csv_acceptance_bundle(CSV_RULES))
    assert not missing.passed


def test_csv_oversized_deliverable_rejected():
    big = "city,amount,order_id\n" + "Mumbai,1,1\n" * 600_000
    result = csv_result(big)
    assert not result.passed
    assert any(t.name == "csv:size_limit" and t.outcome == "failed"
               for t in result.tests)


def test_csv_bad_rules_rejected_at_bundle_build():
    with pytest.raises(ValidationError):
        csv_acceptance_bundle({"columns": {"a": {"type": "nope"}}})
    with pytest.raises(ValidationError):
        csv_acceptance_bundle({})


API_RULES = {
    "file": "response.json",
    "status": 200,
    "headers": {"content-type": "application/json"},
    "fields": {
        "data.id": {"type": "int", "min": 1},
        "data.name": {"type": "string", "min_length": 1},
        "data.items": {"type": "array", "min_length": 1},
        "data.items.0.price": {"type": "number", "min": 0},
        "data.note": {"type": "string", "required": False},
    },
}
GOOD_API = json.dumps({
    "status": 200,
    "headers": {"Content-Type": "application/json"},
    "body": {"data": {"id": 7, "name": "widget",
                      "items": [{"price": 499}]}},
})


def api_result(content, rules=API_RULES):
    return verify_deliverable({"response.json": content},
                              api_acceptance_bundle(rules))


def test_api_good_envelope_passes():
    result = api_result(GOOD_API)
    assert result.passed
    assert result.pass_fraction == 1.0


def test_api_wrong_status_and_missing_field_fail():
    bad = json.dumps({"status": 500, "headers": {},
                      "body": {"data": {"name": "x", "items": []}}})
    result = api_result(bad)
    assert not result.passed
    failed = {t.name for t in result.tests if t.outcome == "failed"}
    assert "api:status" in failed
    assert "api:field:data.id" in failed
    assert 0 < result.pass_fraction < 1  # partial credit exists


def test_api_bare_body_without_envelope():
    rules = {"fields": {"ok": {"type": "bool"}}}
    assert api_result('{"ok": true}', rules).passed
    assert not api_result('{"ok": 1}', rules).passed  # 1 is not a bool


def test_api_malformed_json_and_oversized_fail_not_raise():
    assert not api_result("{not json").passed
    big = json.dumps({"data": "x" * (6 * 1024 * 1024)})
    assert not api_result(big).passed


def test_malformed_acceptance_json_raises():
    with pytest.raises(ValidationError):
        verify_deliverable({"sales.csv": GOOD_CSV},
                           {"acceptance.json": "{broken"})


def _deal(client, bundle, deliverable):
    buyer = client.create_agent("buyer", "Buyer Co", balance_minor=100_000)
    seller = client.create_agent("seller", "Seller Co")
    deal = client.create_deal(
        buyer_agent_id=buyer.agent_id, seller_agent_id=seller.agent_id,
        title="data deal", deliverables=["dataset"],
        acceptance_criteria=["rules in acceptance.json"],
        test_bundle=bundle, amount_minor=50_000)
    client.fund_deal(deal["deal_id"])
    client.submit_deliverable(deal["deal_id"], deliverable)
    return client.verify_deal(deal["deal_id"]), buyer, seller


def test_csv_deal_releases_and_bad_csv_refunds():
    client = AgentTrustClient()
    deal, buyer, seller = _deal(client, csv_acceptance_bundle(CSV_RULES),
                                {"sales.csv": GOOD_CSV})
    assert deal["state"] == "SETTLED"
    assert client.balance(seller.agent_id) == 50_000

    client2 = AgentTrustClient()
    deal2, buyer2, seller2 = _deal(
        client2, csv_acceptance_bundle(CSV_RULES),
        {"sales.csv": "city,amount,order_id\nMumbai,-1,1\n"})
    assert deal2["state"] == "SETTLED"
    assert client2.balance(seller2.agent_id) == 0
    assert client2.balance(buyer2.agent_id) == 100_000


def test_api_deal_releases():
    client = AgentTrustClient()
    deal, buyer, seller = _deal(client, api_acceptance_bundle(API_RULES),
                                {"response.json": GOOD_API})
    assert deal["state"] == "SETTLED"
    assert client.balance(seller.agent_id) == 50_000
