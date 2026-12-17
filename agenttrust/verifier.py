"""Deterministic verifier: run the mandate's acceptance tests against the
submitted deliverable.

The deliverable and test bundle are written to a fresh temporary directory
and pytest runs in a subprocess with a scrubbed environment, a hard timeout,
and POSIX resource limits (CPU time, file size, open files) where available.

Two backends:

- ``subprocess`` (default): pytest in a subprocess with a scrubbed
  environment and resource limits. SECURITY HONESTY: this is NOT a
  production sandbox — submitted code runs as the same OS user and could
  read files or open network connections.
- ``docker``: pytest inside a locked-down container — no network,
  read-only root filesystem, non-root user, CPU/memory/pids limits,
  deliverable and tests mounted read-only. This is the backend to use
  before verifying untrusted code with real money at stake.

Select with ``AGENTTRUST_VERIFIER_BACKEND=docker|subprocess`` or the
``backend=`` argument. If Docker is requested but unavailable, the
verifier raises instead of silently falling back to the weaker backend;
fallback happens only when explicitly opted in with
``AGENTTRUST_VERIFIER_FALLBACK=subprocess`` (and is logged as a warning).
See docs/THREAT_MODEL.md.
"""

from __future__ import annotations

import logging
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import uuid
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from pathlib import Path
from typing import Mapping

from .canonical import hash_file_bundle
from .errors import ValidationError, VerifierBackendError

logger = logging.getLogger(__name__)

DEFAULT_DOCKER_IMAGE = "agenttrust-verifier:latest"
_JUNIT_BEGIN = "__AGENTTRUST_JUNIT_BEGIN__"
_JUNIT_END = "__AGENTTRUST_JUNIT_END__"

try:
    import resource
except ImportError:  # non-POSIX platform
    resource = None  # type: ignore[assignment]


@dataclass
class TestOutcome:
    name: str
    outcome: str  # "passed" | "failed" | "error" | "skipped"
    detail: str = ""

    def to_dict(self) -> dict:
        return {"name": self.name, "outcome": self.outcome, "detail": self.detail}


@dataclass
class VerificationResult:
    passed: bool
    tests: list[TestOutcome] = field(default_factory=list)
    timed_out: bool = False
    duration_seconds: float = 0.0
    deliverable_hash: str = ""
    bundle_hash: str = ""
    stdout_tail: str = ""

    @property
    def pass_fraction(self) -> float:
        counted = [t for t in self.tests if t.outcome in ("passed", "failed", "error")]
        if not counted:
            return 0.0
        return sum(1 for t in counted if t.outcome == "passed") / len(counted)

    def to_dict(self) -> dict:
        return {
            "passed": self.passed,
            "timed_out": self.timed_out,
            "duration_seconds": round(self.duration_seconds, 3),
            "deliverable_hash": self.deliverable_hash,
            "bundle_hash": self.bundle_hash,
            "pass_fraction": self.pass_fraction,
            "tests": [t.to_dict() for t in self.tests],
            "stdout_tail": self.stdout_tail,
        }


def _safe_join(base: Path, relative: str) -> Path:
    """Join a bundle file name under ``base``, rejecting path traversal."""
    target = (base / relative).resolve()
    if base.resolve() not in target.parents and target != base.resolve():
        raise ValidationError(f"unsafe file path in bundle: {relative!r}")
    return target


def _write_bundle(base: Path, files: Mapping[str, str]) -> None:
    for name, content in files.items():
        path = _safe_join(base, name)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")


def _resource_limits(timeout_seconds: float):
    if resource is None:
        return None

    def apply() -> None:  # runs in the child before exec
        cpu = max(1, int(timeout_seconds) + 1)
        resource.setrlimit(resource.RLIMIT_CPU, (cpu, cpu + 1))
        resource.setrlimit(resource.RLIMIT_FSIZE, (16 * 1024 * 1024,) * 2)
        resource.setrlimit(resource.RLIMIT_NOFILE, (256, 256))

    return apply


def _parse_junit(path: Path) -> list[TestOutcome]:
    if not path.exists():
        return []
    outcomes: list[TestOutcome] = []
    try:
        root = ET.parse(path).getroot()
    except ET.ParseError:
        return []
    for case in root.iter("testcase"):
        name = f"{case.get('classname', '')}::{case.get('name', '')}".strip(":")
        failure = case.find("failure")
        error = case.find("error")
        skipped = case.find("skipped")
        if failure is not None:
            outcomes.append(
                TestOutcome(name, "failed", (failure.get("message") or "")[:500])
            )
        elif error is not None:
            outcomes.append(
                TestOutcome(name, "error", (error.get("message") or "")[:500])
            )
        elif skipped is not None:
            outcomes.append(TestOutcome(name, "skipped"))
        else:
            outcomes.append(TestOutcome(name, "passed"))
    return outcomes


def _verify_subprocess(
    deliverable_files: Mapping[str, str],
    test_files: Mapping[str, str],
    timeout_seconds: float = 30.0,
) -> VerificationResult:
    """Run ``test_files`` (a pytest bundle) against ``deliverable_files``.

    Both bundles are flat-or-nested ``{relative_path: text_content}`` maps.
    Tests import the deliverable as top-level modules, e.g. a deliverable
    ``{"solution.py": ...}`` is imported by tests as ``import solution``.
    A run with zero collected tests never passes: an empty acceptance bundle
    must not release money.
    """
    if not deliverable_files:
        raise ValidationError("deliverable bundle is empty")
    if not test_files:
        raise ValidationError("acceptance test bundle is empty")

    deliverable_hash = hash_file_bundle(deliverable_files)
    bundle_hash = hash_file_bundle(test_files)
    started = time.monotonic()

    with tempfile.TemporaryDirectory(prefix="agenttrust-verify-") as tmp:
        workdir = Path(tmp)
        _write_bundle(workdir, deliverable_files)
        _write_bundle(workdir, test_files)
        junit_path = workdir / ".agenttrust-junit.xml"

        # Scrubbed environment: no inherited secrets, no user site-packages
        # surprises, bytecode writing off, HOME confined to the temp dir.
        env = {
            "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
            "PYTHONPATH": str(workdir),
            "PYTHONDONTWRITEBYTECODE": "1",
            "PYTHONNOUSERSITE": "1",
            "HOME": str(workdir),
            "TMPDIR": str(workdir),
        }
        command = [
            sys.executable,
            "-m",
            "pytest",
            "-q",
            "-p",
            "no:cacheprovider",
            f"--junitxml={junit_path}",
            "--rootdir",
            str(workdir),
            str(workdir),
        ]
        timed_out = False
        stdout = ""
        proc = subprocess.Popen(
            command,
            cwd=workdir,
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            start_new_session=True,
            preexec_fn=_resource_limits(timeout_seconds),
        )
        try:
            stdout, _ = proc.communicate(timeout=timeout_seconds)
        except subprocess.TimeoutExpired:
            timed_out = True
            # Kill the whole process group so child processes spawned by the
            # deliverable cannot outlive the verification.
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except (ProcessLookupError, PermissionError):
                proc.kill()
            stdout, _ = proc.communicate()

        tests = _parse_junit(junit_path)
        duration = time.monotonic() - started
        counted = [t for t in tests if t.outcome in ("passed", "failed", "error")]
        passed = (
            not timed_out
            and proc.returncode == 0
            and len(counted) > 0
            and all(t.outcome == "passed" for t in counted)
        )
        return VerificationResult(
            passed=passed,
            tests=tests,
            timed_out=timed_out,
            duration_seconds=duration,
            deliverable_hash=deliverable_hash,
            bundle_hash=bundle_hash,
            stdout_tail=(stdout or "")[-2000:],
        )


def resolve_backend(backend: str | None = None) -> str:
    """Backend from the argument, else AGENTTRUST_VERIFIER_BACKEND,
    else the subprocess default. Unknown values raise."""
    chosen = (backend or os.environ.get("AGENTTRUST_VERIFIER_BACKEND")
              or "subprocess").strip().lower()
    if chosen not in ("subprocess", "docker"):
        raise VerifierBackendError(
            f"unknown verifier backend {chosen!r}; expected 'docker' or 'subprocess'"
        )
    return chosen


def docker_available() -> bool:
    return shutil.which("docker") is not None


def build_docker_command(
    deliverable_dir: Path,
    tests_dir: Path,
    *,
    image: str = DEFAULT_DOCKER_IMAGE,
    container_name: str = "agenttrust-verify",
    cpus: str = "1",
    memory: str = "512m",
) -> list[str]:
    """The locked-down `docker run` invocation (pure; unit-tested).

    No network, read-only root filesystem with a small tmpfs /tmp,
    non-root user, all capabilities dropped, CPU/memory/pids limits,
    and the deliverable + acceptance tests mounted read-only. pytest's
    JUnit report is printed to stdout between markers so the host can
    parse per-test outcomes without a writable mount.
    """
    inner = (
        "python -m pytest -q -p no:cacheprovider "
        "--junitxml=/tmp/junit.xml --rootdir /tmp /work/tests; "
        "rc=$?; echo " + _JUNIT_BEGIN + "; cat /tmp/junit.xml 2>/dev/null; "
        "echo " + _JUNIT_END + "; exit $rc"
    )
    return [
        "docker", "run", "--rm",
        "--name", container_name,
        "--network", "none",
        "--read-only",
        "--tmpfs", "/tmp:rw,noexec,nosuid,size=64m",
        "--user", "10001:10001",
        "--cap-drop", "ALL",
        "--security-opt", "no-new-privileges",
        "--cpus", cpus,
        "--memory", memory,
        "--memory-swap", memory,
        "--pids-limit", "128",
        "-v", f"{deliverable_dir}:/work/deliverable:ro",
        "-v", f"{tests_dir}:/work/tests:ro",
        "-e", "PYTHONPATH=/work/deliverable:/work/tests",
        "-e", "PYTHONDONTWRITEBYTECODE=1",
        "-e", "PYTHONNOUSERSITE=1",
        "-e", "HOME=/tmp",
        "-w", "/tmp",
        image,
        "sh", "-c", inner,
    ]


def _extract_junit(stdout: str, dest: Path) -> None:
    begin = stdout.find(_JUNIT_BEGIN)
    end = stdout.find(_JUNIT_END)
    if begin == -1 or end == -1 or end <= begin:
        return
    xml = stdout[begin + len(_JUNIT_BEGIN):end].strip()
    if xml:
        dest.write_text(xml, encoding="utf-8")


def _verify_docker(deliverable_files, test_files, timeout_seconds):
    if not docker_available():
        raise VerifierBackendError(
            "AGENTTRUST_VERIFIER_BACKEND=docker but no 'docker' executable "
            "was found on PATH. Install Docker, or explicitly opt in to the "
            "weaker subprocess backend with "
            "AGENTTRUST_VERIFIER_FALLBACK=subprocess."
        )
    image = os.environ.get("AGENTTRUST_VERIFIER_IMAGE", DEFAULT_DOCKER_IMAGE)
    deliverable_hash = hash_file_bundle(deliverable_files)
    bundle_hash = hash_file_bundle(test_files)
    started = time.monotonic()
    container_name = f"agenttrust-verify-{uuid.uuid4().hex[:12]}"
    with tempfile.TemporaryDirectory(prefix="agenttrust-verify-") as tmp:
        workdir = Path(tmp)
        deliverable_dir = workdir / "deliverable"
        tests_dir = workdir / "tests"
        deliverable_dir.mkdir()
        tests_dir.mkdir()
        _write_bundle(deliverable_dir, deliverable_files)
        _write_bundle(tests_dir, test_files)
        command = build_docker_command(
            deliverable_dir, tests_dir, image=image,
            container_name=container_name,
        )
        timed_out = False
        stdout = ""
        returncode = 1
        proc = subprocess.Popen(
            command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            text=True,
        )
        try:
            stdout, _ = proc.communicate(timeout=timeout_seconds)
            returncode = proc.returncode
        except subprocess.TimeoutExpired:
            timed_out = True
            # Kill the container itself, not just the docker CLI client,
            # so untrusted code cannot outlive the verification.
            subprocess.run(
                ["docker", "kill", container_name],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                timeout=15,
            )
            stdout, _ = proc.communicate()
        junit_path = workdir / ".agenttrust-junit.xml"
        _extract_junit(stdout or "", junit_path)
        tests = _parse_junit(junit_path)
        counted = [t for t in tests if t.outcome in ("passed", "failed", "error")]
        passed = (
            not timed_out
            and returncode == 0
            and len(counted) > 0
            and all(t.outcome == "passed" for t in counted)
        )
        return VerificationResult(
            passed=passed,
            tests=tests,
            timed_out=timed_out,
            duration_seconds=time.monotonic() - started,
            deliverable_hash=deliverable_hash,
            bundle_hash=bundle_hash,
            stdout_tail=(stdout or "")[-2000:],
        )


def verify_deliverable(
    deliverable_files: Mapping[str, str],
    test_files: Mapping[str, str],
    timeout_seconds: float = 30.0,
    backend: str | None = None,
) -> VerificationResult:
    """Run ``test_files`` (a pytest bundle) against ``deliverable_files``.

    Backend: ``backend=`` argument, else ``AGENTTRUST_VERIFIER_BACKEND``,
    else ``subprocess``. A run with zero collected tests never passes: an
    empty acceptance bundle must not release money. Requesting the Docker
    backend without Docker available raises ``VerifierBackendError``
    unless ``AGENTTRUST_VERIFIER_FALLBACK=subprocess`` explicitly opts in
    to the weaker backend (logged as a warning, never silent).
    """
    if not deliverable_files:
        raise ValidationError("deliverable bundle is empty")
    if not test_files:
        raise ValidationError("acceptance test bundle is empty")
    # Data deals: an acceptance.json bundle selects the CSV or
    # API-response verifier (see data_verifiers.py). No deliverable
    # code runs and no network call is made for those.
    from .data_verifiers import parse_acceptance_spec, verify_data_deliverable

    spec = parse_acceptance_spec(test_files)
    if spec is not None:
        return verify_data_deliverable(deliverable_files, spec, test_files)
    chosen = resolve_backend(backend)
    if chosen == "docker":
        try:
            return _verify_docker(deliverable_files, test_files, timeout_seconds)
        except VerifierBackendError:
            fallback = os.environ.get(
                "AGENTTRUST_VERIFIER_FALLBACK", ""
            ).strip().lower()
            if fallback != "subprocess":
                raise
            logger.warning(
                "Docker verifier backend unavailable; falling back to the "
                "subprocess backend because "
                "AGENTTRUST_VERIFIER_FALLBACK=subprocess was set. The "
                "subprocess backend is NOT a production sandbox."
            )
    return _verify_subprocess(deliverable_files, test_files, timeout_seconds)
