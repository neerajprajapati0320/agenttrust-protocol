"""Docker verifier backend: command hardening, backend selection, and
the no-silent-fallback rule. These tests do not need a Docker daemon;
the real container run is exercised by the docker-verifier CI job."""

from pathlib import Path

import pytest

from agenttrust import verify_deliverable
from agenttrust.errors import VerifierBackendError
from agenttrust.verifier import build_docker_command, resolve_backend
from conftest import CORRECT, TEST_BUNDLE


def test_docker_command_is_locked_down():
    cmd = build_docker_command(Path("/tmp/del"), Path("/tmp/tests"))
    joined = " ".join(cmd)
    assert cmd[:3] == ["docker", "run", "--rm"]
    assert "--network none" in joined          # no network at all
    assert "--read-only" in cmd                # read-only root filesystem
    assert "--tmpfs" in cmd                    # only /tmp writable
    assert "--user 10001:10001" in joined      # non-root
    assert "--cap-drop ALL" in joined
    assert "no-new-privileges" in joined
    assert "--cpus" in cmd and "--memory" in cmd and "--pids-limit" in cmd
    assert "/tmp/del:/work/deliverable:ro" in cmd   # read-only mounts
    assert "/tmp/tests:/work/tests:ro" in cmd
    assert "agenttrust-verifier:latest" in cmd


def test_backend_selection(monkeypatch):
    monkeypatch.delenv("AGENTTRUST_VERIFIER_BACKEND", raising=False)
    assert resolve_backend() == "subprocess"
    assert resolve_backend("docker") == "docker"
    monkeypatch.setenv("AGENTTRUST_VERIFIER_BACKEND", "docker")
    assert resolve_backend() == "docker"
    with pytest.raises(VerifierBackendError):
        resolve_backend("firecracker")


def test_docker_backend_without_docker_raises(monkeypatch):
    monkeypatch.setattr("agenttrust.verifier.docker_available", lambda: False)
    monkeypatch.delenv("AGENTTRUST_VERIFIER_FALLBACK", raising=False)
    with pytest.raises(VerifierBackendError):
        verify_deliverable(CORRECT, TEST_BUNDLE, backend="docker")


def test_docker_fallback_only_when_explicitly_opted_in(monkeypatch, caplog):
    monkeypatch.setattr("agenttrust.verifier.docker_available", lambda: False)
    monkeypatch.setenv("AGENTTRUST_VERIFIER_FALLBACK", "subprocess")
    with caplog.at_level("WARNING"):
        result = verify_deliverable(
            CORRECT, TEST_BUNDLE, timeout_seconds=20, backend="docker"
        )
    assert result.passed
    assert "falling back" in caplog.text  # warned, never silent
