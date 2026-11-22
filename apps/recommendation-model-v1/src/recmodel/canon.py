"""Canonical JSON and the roadmap fingerprint."""

from __future__ import annotations

import hashlib
import json


def canonical(obj) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def fingerprint(plan: dict) -> str:
    """Hash of the roadmap content. Version numbers and the diff are left out, so the
    same inputs give the same fingerprint whichever version the roadmap is stored as."""
    body = {k: v for k, v in plan.items() if k not in ("fingerprint", "version", "changes")}
    return hashlib.sha256(canonical(body).encode("utf-8")).hexdigest()
