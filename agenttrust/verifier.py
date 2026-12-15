"""Deterministic verifier: run the mandate's acceptance tests against the
submitted deliverable.

The deliverable and test bundle are written to a fresh temporary directory
and pytest runs in a subprocess with a scrubbed environment, a hard timeout,
and POSIX resource limits (CPU time, file size, open files) where available.

SECURITY HONESTY: subprocess isolation is NOT a production sandbox. The
submitted code runs as the same OS user and could read files, open network
connections, or worse. Before verifying untrusted code with real money at
stake, run this inside a container/VM with no network, a read-only
filesystem, and dropped privileges. See docs/THREAT_MODEL.md.
"""

from __future__ import annotations

import os
import signal
import subprocess
import sys
import tempfile
import time
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from pathlib import Path
from typing import Mapping

from .canonical import hash_file_bundle
from .errors import ValidationError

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


def verify_deliverable(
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
