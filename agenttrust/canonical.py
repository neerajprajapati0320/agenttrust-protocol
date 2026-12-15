"""Canonical JSON encoding and hashing.

Every signed or hashed structure in AgentTrust is first encoded as canonical
JSON: keys sorted, no insignificant whitespace, UTF-8. Two parties that build
the same logical object therefore produce byte-identical input for hashing
and signing, regardless of dict insertion order.
"""

from __future__ import annotations

import hashlib
import json
from typing import Any, Mapping


def canonical_json(obj: Any) -> bytes:
    """Encode ``obj`` as deterministic canonical JSON bytes."""
    return json.dumps(
        obj,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    ).encode("utf-8")


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def hash_object(obj: Any) -> str:
    """SHA-256 of the canonical JSON encoding of ``obj``."""
    return sha256_hex(canonical_json(obj))


def hash_file_bundle(files: Mapping[str, str]) -> str:
    """Hash a bundle of named text files (acceptance tests or a deliverable).

    The hash commits to both file names and contents, so renaming a file or
    changing a single byte produces a different bundle hash. This is how a
    mandate locks the acceptance-test bundle before work begins: the buyer
    cannot quietly swap in harder tests afterwards, and the seller cannot
    claim a different deliverable was submitted.
    """
    normalized = {name: files[name] for name in sorted(files)}
    return hash_object(normalized)
