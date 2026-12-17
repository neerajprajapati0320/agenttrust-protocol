"""Deterministic data verifiers: CSV datasets and API/JSON responses.

Code is not the only deliverable agents trade. A data agent delivers a
CSV; an API agent delivers a JSON response. These verifiers check those
deliverables against machine-readable rules locked into the mandate,
with the same outcome model as the pytest verifier: every rule is one
check, ``passed`` only when all checks pass, and ``pass_fraction`` gives
the dispute rubric a partial-credit score.

How a deal selects one: the acceptance bundle contains a single
``acceptance.json`` file instead of pytest files::

    {"verifier": "csv", "file": "sales.csv", "min_rows": 100,
     "columns": {"city": {"type": "string", "nullable": false},
                 "amount": {"type": "float", "min": 0}}}

    {"verifier": "api_response", "file": "response.json", "status": 200,
     "fields": {"data.id": {"type": "int"},
                "data.items": {"type": "array", "min_length": 1}}}

Because the bundle hash is inside the dual-signed mandate, the rules
cannot be changed after work starts — exactly like acceptance tests.

Safety: no code from the deliverable is executed and no network call is
made. Input size and row count are capped so a hostile or broken
deliverable cannot exhaust memory; malformed input fails checks instead
of raising.
"""

from __future__ import annotations

import csv
import io
import json
import re
import time
from datetime import date
from typing import Mapping, Optional

from .canonical import hash_file_bundle
from .errors import ValidationError
from .verifier import TestOutcome, VerificationResult

ACCEPTANCE_FILE = "acceptance.json"
MAX_DELIVERABLE_BYTES = 5 * 1024 * 1024
MAX_CSV_ROWS = 100_000
MAX_COLUMNS = 200

_CSV_TYPES = ("string", "int", "float", "bool", "date")
_JSON_TYPES = ("string", "int", "float", "number", "bool", "array",
               "object", "null", "any")


def csv_acceptance_bundle(rules: dict) -> dict[str, str]:
    """Build an acceptance bundle for a CSV deliverable deal.

    ``rules`` is the rule dict described in the module docstring minus
    the ``verifier`` key. The returned bundle is what ``create_deal``
    takes as ``test_bundle``; its hash is locked into the mandate.
    """
    return _bundle("csv", rules)


def api_acceptance_bundle(rules: dict) -> dict[str, str]:
    """Build an acceptance bundle for an API/JSON response deal."""
    return _bundle("api_response", rules)


def _bundle(kind: str, rules: dict) -> dict[str, str]:
    if not isinstance(rules, dict) or not rules:
        raise ValidationError("acceptance rules must be a non-empty dict")
    spec = {"verifier": kind, **rules}
    _validate_spec(spec)
    return {ACCEPTANCE_FILE: json.dumps(spec, indent=2, sort_keys=True)}


def parse_acceptance_spec(
    test_files: Mapping[str, str],
) -> Optional[dict]:
    """Return the data-verifier spec if the bundle declares one.

    A bundle with an ``acceptance.json`` naming a known data verifier
    is a data deal; anything else returns ``None`` and the caller runs
    the pytest verifier. A malformed acceptance.json raises: silently
    treating a broken rule file as "no rules" could release money.
    """
    raw = test_files.get(ACCEPTANCE_FILE)
    if raw is None:
        return None
    try:
        spec = json.loads(raw)
    except (json.JSONDecodeError, TypeError) as exc:
        raise ValidationError(f"{ACCEPTANCE_FILE} is not valid JSON") from exc
    if not isinstance(spec, dict) or spec.get("verifier") not in (
        "csv", "api_response",
    ):
        return None
    _validate_spec(spec)
    return spec


def _validate_spec(spec: dict) -> None:
    if spec["verifier"] == "csv":
        columns = spec.get("columns")
        if not isinstance(columns, dict) or not columns:
            raise ValidationError("csv rules need a non-empty 'columns' dict")
        for name, rule in columns.items():
            if not isinstance(rule, dict):
                raise ValidationError(f"column {name!r} rule must be a dict")
            if rule.get("type", "string") not in _CSV_TYPES:
                raise ValidationError(
                    f"column {name!r} type must be one of {_CSV_TYPES}"
                )
            if "pattern" in rule:
                try:
                    re.compile(rule["pattern"])
                except re.error as exc:
                    raise ValidationError(
                        f"column {name!r} pattern is invalid: {exc}"
                    ) from exc
    else:
        fields = spec.get("fields")
        if not isinstance(fields, dict) or not fields:
            raise ValidationError(
                "api_response rules need a non-empty 'fields' dict"
            )
        for path, rule in fields.items():
            if not isinstance(rule, dict):
                raise ValidationError(f"field {path!r} rule must be a dict")
            if rule.get("type", "any") not in _JSON_TYPES:
                raise ValidationError(
                    f"field {path!r} type must be one of {_JSON_TYPES}"
                )


def verify_data_deliverable(
    deliverable_files: Mapping[str, str],
    spec: dict,
    bundle_files: Mapping[str, str],
) -> VerificationResult:
    """Run the CSV or API-response checks named by ``spec``."""
    started = time.monotonic()
    if spec["verifier"] == "csv":
        checks = _csv_checks(deliverable_files, spec)
    else:
        checks = _api_checks(deliverable_files, spec)
    counted = [c for c in checks if c.outcome in ("passed", "failed", "error")]
    return VerificationResult(
        passed=bool(counted) and all(c.outcome == "passed" for c in counted),
        tests=checks,
        duration_seconds=time.monotonic() - started,
        deliverable_hash=hash_file_bundle(deliverable_files),
        bundle_hash=hash_file_bundle(bundle_files),
    )


def _pick_file(
    files: Mapping[str, str], spec: dict, suffix: str
) -> tuple[Optional[str], Optional[str]]:
    """(name, content) of the deliverable file the rules apply to."""
    wanted = spec.get("file")
    if wanted:
        return wanted, files.get(wanted)
    matches = sorted(n for n in files if n.lower().endswith(suffix))
    if len(matches) == 1:
        return matches[0], files[matches[0]]
    return None, None


def _check(name: str, ok: bool, detail: str = "") -> TestOutcome:
    return TestOutcome(name, "passed" if ok else "failed",
                       "" if ok else detail[:500])


# -- CSV --------------------------------------------------------------------


def _csv_value_ok(value: str, rule: dict) -> Optional[str]:
    """None if the cell satisfies the rule, else a short reason."""
    kind = rule.get("type", "string")
    text = value.strip()
    if text == "":
        return None if rule.get("nullable", True) else "empty value"
    number: Optional[float] = None
    if kind == "int":
        try:
            number = float(int(text))
        except ValueError:
            return f"{text!r} is not an int"
    elif kind == "float":
        try:
            number = float(text)
        except ValueError:
            return f"{text!r} is not a float"
    elif kind == "bool":
        if text.lower() not in ("true", "false", "1", "0", "yes", "no"):
            return f"{text!r} is not a bool"
    elif kind == "date":
        try:
            date.fromisoformat(text)
        except ValueError:
            return f"{text!r} is not an ISO date"
    if number is not None:
        if "min" in rule and number < rule["min"]:
            return f"{text} below min {rule['min']}"
        if "max" in rule and number > rule["max"]:
            return f"{text} above max {rule['max']}"
    if "allowed" in rule and text not in [str(a) for a in rule["allowed"]]:
        return f"{text!r} not in allowed values"
    if "pattern" in rule and not re.fullmatch(rule["pattern"], text):
        return f"{text!r} does not match pattern"
    if "min_length" in rule and len(text) < rule["min_length"]:
        return "value shorter than min_length"
    return None


def _csv_checks(files: Mapping[str, str], spec: dict) -> list[TestOutcome]:
    name, content = _pick_file(files, spec, ".csv")
    if content is None:
        wanted = spec.get("file") or "a single .csv file"
        return [_check("csv:file_present", False,
                       f"deliverable does not contain {wanted}")]
    checks = [_check("csv:file_present", True)]
    if len(content.encode("utf-8")) > MAX_DELIVERABLE_BYTES:
        checks.append(_check("csv:size_limit", False,
                             "deliverable exceeds 5 MiB limit"))
        return checks
    checks.append(_check("csv:size_limit", True))

    try:
        reader = csv.DictReader(io.StringIO(content))
        header = reader.fieldnames
        if not header or all(not (h or "").strip() for h in header):
            raise csv.Error("missing header row")
        rows = []
        for row in reader:
            rows.append(row)
            if len(rows) > MAX_CSV_ROWS:
                break
    except (csv.Error, UnicodeDecodeError) as exc:
        checks.append(_check("csv:parseable", False, str(exc)))
        return checks
    checks.append(_check("csv:parseable", True))

    columns: dict = spec["columns"]
    header_set = [h.strip() for h in header if h]
    checks.append(_check(
        "csv:column_count_limit", len(header_set) <= MAX_COLUMNS,
        f"{len(header_set)} columns over limit {MAX_COLUMNS}"))
    missing = [c for c in columns if c not in header_set]
    checks.append(_check(
        "csv:columns_present", not missing,
        f"missing columns: {', '.join(missing)}"))
    if not spec.get("allow_extra_columns", False):
        extra = [h for h in header_set if h not in columns]
        checks.append(_check(
            "csv:no_extra_columns", not extra,
            f"unexpected columns: {', '.join(extra)}"))

    min_rows = spec.get("min_rows", 0)
    max_rows = spec.get("max_rows")
    row_ok = len(rows) >= min_rows and (
        max_rows is None or len(rows) <= max_rows)
    checks.append(_check(
        "csv:row_count", row_ok,
        f"{len(rows)} rows, expected "
        f"{min_rows}..{max_rows if max_rows is not None else 'unbounded'}"))

    for column, rule in columns.items():
        if column in missing:
            checks.append(_check(f"csv:column:{column}", False,
                                 "column missing"))
            continue
        problem: Optional[str] = None
        seen: set[str] = set()
        for index, row in enumerate(rows, start=2):  # line 1 is the header
            value = row.get(column)
            if value is None:
                problem = f"line {index}: row has no {column!r} value"
                break
            reason = _csv_value_ok(value, rule)
            if reason:
                problem = f"line {index}: {reason}"
                break
            if rule.get("unique"):
                key = value.strip()
                if key and key in seen:
                    problem = f"line {index}: duplicate value {key!r}"
                    break
                seen.add(key)
        checks.append(_check(f"csv:column:{column}", problem is None,
                             problem or ""))
    return checks


# -- API / JSON response -----------------------------------------------------


def _json_type_ok(value, kind: str) -> bool:
    if kind == "any":
        return True
    if kind == "null":
        return value is None
    if kind == "bool":
        return isinstance(value, bool)
    if kind == "int":
        return isinstance(value, int) and not isinstance(value, bool)
    if kind in ("float", "number"):
        return isinstance(value, (int, float)) and not isinstance(
            value, bool)
    if kind == "string":
        return isinstance(value, str)
    if kind == "array":
        return isinstance(value, list)
    if kind == "object":
        return isinstance(value, dict)
    return False


def _lookup(body, path: str):
    """(found, value) for a dotted path; numeric parts index arrays."""
    current = body
    for part in path.split("."):
        if isinstance(current, dict) and part in current:
            current = current[part]
        elif isinstance(current, list) and part.isdigit() \
                and int(part) < len(current):
            current = current[int(part)]
        else:
            return False, None
    return True, current


def _field_problem(found: bool, value, rule: dict) -> Optional[str]:
    if not found:
        return None if not rule.get("required", True) else "field missing"
    kind = rule.get("type", "any")
    if not _json_type_ok(value, kind):
        return f"expected {kind}, got {type(value).__name__}"
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        if "min" in rule and value < rule["min"]:
            return f"{value} below min {rule['min']}"
        if "max" in rule and value > rule["max"]:
            return f"{value} above max {rule['max']}"
    if isinstance(value, (str, list, dict)):
        if "min_length" in rule and len(value) < rule["min_length"]:
            return f"length {len(value)} below min_length"
        if "max_length" in rule and len(value) > rule["max_length"]:
            return f"length {len(value)} above max_length"
    if "allowed" in rule and value not in rule["allowed"]:
        return f"{value!r} not in allowed values"
    if "pattern" in rule and isinstance(value, str) \
            and not re.fullmatch(rule["pattern"], value):
        return "value does not match pattern"
    return None


def _api_checks(files: Mapping[str, str], spec: dict) -> list[TestOutcome]:
    name, content = _pick_file(files, spec, ".json")
    if content is None:
        wanted = spec.get("file") or "a single .json file"
        return [_check("api:file_present", False,
                       f"deliverable does not contain {wanted}")]
    checks = [_check("api:file_present", True)]
    if len(content.encode("utf-8")) > MAX_DELIVERABLE_BYTES:
        checks.append(_check("api:size_limit", False,
                             "deliverable exceeds 5 MiB limit"))
        return checks
    checks.append(_check("api:size_limit", True))
    try:
        payload = json.loads(content)
    except (json.JSONDecodeError, TypeError) as exc:
        checks.append(_check("api:parseable", False, str(exc)))
        return checks
    checks.append(_check("api:parseable", True))

    # Envelope form {"status": 200, "headers": {...}, "body": {...}}
    # or a bare JSON body. No network call is ever made: the seller
    # delivers the captured response, the rules judge it.
    envelope = isinstance(payload, dict) and "body" in payload and (
        "status" in payload or "headers" in payload)
    body = payload["body"] if envelope else payload
    status = payload.get("status") if envelope else None
    headers = payload.get("headers", {}) if envelope else {}

    if "status" in spec:
        expected = spec["status"]
        allowed = expected if isinstance(expected, list) else [expected]
        checks.append(_check(
            "api:status", status in allowed,
            f"status {status!r}, expected one of {allowed}"))
    for header, expected in (spec.get("headers") or {}).items():
        actual = None
        if isinstance(headers, dict):
            for key, value in headers.items():
                if key.lower() == header.lower():
                    actual = value
                    break
        checks.append(_check(
            f"api:header:{header.lower()}", actual == expected,
            f"header {header!r} is {actual!r}, expected {expected!r}"))

    for path, rule in spec["fields"].items():
        found, value = _lookup(body, path)
        problem = _field_problem(found, value, rule)
        checks.append(_check(f"api:field:{path}", problem is None,
                             problem or ""))
    return checks
