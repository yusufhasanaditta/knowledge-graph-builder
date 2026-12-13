"""Tamper-evident (hash-chained) append-only audit log.

Each entry stores sha256(prev_hash + canonical_entry). Editing or deleting any line
breaks the chain, which `verify()` detects. Entries contain ids and actions only - never
transcript text or secrets.
"""
from __future__ import annotations

import hashlib
import json
import threading
import time
from pathlib import Path
from typing import Any

from ..config import get_settings

_lock = threading.Lock()
GENESIS = "0" * 64


def _path() -> Path:
    return get_settings().data_dir / "audit.log.jsonl"


def _last_hash(p: Path) -> str:
    if not p.exists():
        return GENESIS
    last = GENESIS
    with p.open("rb") as f:
        for line in f:
            if line.strip():
                last = json.loads(line)["hash"]
    return last


def record(actor: str, workspace_id: str, action: str, target: str = "", **details: Any) -> None:
    p = _path()
    with _lock:
        prev = _last_hash(p)
        body = {
            "ts": round(time.time(), 3),
            "actor": actor,
            "workspace_id": workspace_id,
            "action": action,
            "target": target,
            "details": details,
            "prev": prev,
        }
        canonical = json.dumps(body, sort_keys=True, separators=(",", ":"))
        body["hash"] = hashlib.sha256((prev + canonical).encode()).hexdigest()
        with p.open("a", encoding="utf-8") as f:
            f.write(json.dumps(body) + "\n")


def read(workspace_id: str, limit: int = 200) -> list[dict[str, Any]]:
    p = _path()
    if not p.exists():
        return []
    rows = [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()]
    rows = [r for r in rows if r["workspace_id"] == workspace_id]
    return rows[-limit:][::-1]


def verify() -> tuple[bool, int]:
    """Returns (chain_ok, entries_checked)."""
    p = _path()
    if not p.exists():
        return True, 0
    prev = GENESIS
    n = 0
    for line in p.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        row = json.loads(line)
        h = row.pop("hash")
        if row.get("prev") != prev:
            return False, n
        canonical = json.dumps(row, sort_keys=True, separators=(",", ":"))
        if hashlib.sha256((prev + canonical).encode()).hexdigest() != h:
            return False, n
        prev = h
        n += 1
    return True, n
