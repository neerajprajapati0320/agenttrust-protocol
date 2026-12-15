import pytest

from agenttrust import verify_deliverable
from agenttrust.errors import ValidationError
from conftest import CORRECT, PARTIAL, TEST_BUNDLE, WRONG


def test_verifier_pass():
    result = verify_deliverable(CORRECT, TEST_BUNDLE, timeout_seconds=20)
    assert result.passed
    assert result.pass_fraction == 1.0
    assert [t.outcome for t in result.tests] == ["passed", "passed"]


def test_verifier_fail():
    result = verify_deliverable(WRONG, TEST_BUNDLE, timeout_seconds=20)
    assert not result.passed
    assert result.pass_fraction == 0.0
    assert all(t.outcome == "failed" for t in result.tests)


def test_verifier_partial_fraction():
    result = verify_deliverable(PARTIAL, TEST_BUNDLE, timeout_seconds=20)
    assert not result.passed
    assert result.pass_fraction == 0.5


def test_verifier_timeout():
    slow_tests = {
        "test_slow.py": "import time\n\ndef test_sleep():\n    time.sleep(10)\n"
    }
    result = verify_deliverable(
        {"solution.py": "x = 1\n"}, slow_tests, timeout_seconds=1.5
    )
    assert result.timed_out
    assert not result.passed


def test_verifier_empty_bundle_rejected():
    with pytest.raises(ValidationError):
        verify_deliverable(CORRECT, {})
    with pytest.raises(ValidationError):
        verify_deliverable({}, TEST_BUNDLE)


def test_verifier_no_tests_collected_never_passes():
    empty_tests = {"test_empty.py": "# no tests here\n"}
    result = verify_deliverable(CORRECT, empty_tests, timeout_seconds=20)
    assert not result.passed


def test_verifier_path_traversal_rejected():
    with pytest.raises(ValidationError):
        verify_deliverable({"../evil.py": "x = 1\n"}, TEST_BUNDLE)


def test_verifier_hashes_are_stable():
    first = verify_deliverable(CORRECT, TEST_BUNDLE, timeout_seconds=20)
    second = verify_deliverable(CORRECT, TEST_BUNDLE, timeout_seconds=20)
    assert first.deliverable_hash == second.deliverable_hash
    assert first.bundle_hash == second.bundle_hash
