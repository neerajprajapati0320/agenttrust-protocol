"""Real Docker-backend check, run by the docker-verifier CI job.

Requires Docker and the verifier image:
  docker build -f docker/verifier.Dockerfile -t agenttrust-verifier:latest .
  python examples/docker_verify_check.py

Verifies three things inside actual containers: a correct deliverable
passes, a wrong deliverable fails, and outbound network from inside the
sandbox is blocked (--network none).
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from agenttrust import verify_deliverable  # noqa: E402

TESTS = {
    "test_solution.py": (
        "from solution import add\n\n"
        "def test_add():\n    assert add(2, 3) == 5\n"
    )
}
NETWORK_TESTS = {
    "test_network.py": (
        "import socket\n\n"
        "def test_network_is_blocked():\n"
        "    try:\n"
        "        socket.create_connection(('1.1.1.1', 53), timeout=3)\n"
        "    except OSError:\n"
        "        return  # blocked, as required\n"
        "    raise AssertionError('network reachable from sandbox!')\n"
    )
}


def main() -> int:
    correct = verify_deliverable(
        {"solution.py": "def add(a, b):\n    return a + b\n"},
        TESTS, timeout_seconds=60, backend="docker",
    )
    print(f"correct deliverable in container: passed={correct.passed}")
    wrong = verify_deliverable(
        {"solution.py": "def add(a, b):\n    return a - b\n"},
        TESTS, timeout_seconds=60, backend="docker",
    )
    print(f"wrong deliverable in container: passed={wrong.passed}")
    network = verify_deliverable(
        {"solution.py": "x = 1\n"}, NETWORK_TESTS,
        timeout_seconds=60, backend="docker",
    )
    print(f"network blocked in container: passed={network.passed}")
    ok = correct.passed and not wrong.passed and network.passed
    print("docker verifier check:", "OK" if ok else "FAILED")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
