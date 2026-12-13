"""Session persistence (encrypted snapshot per session) + live in-memory runtime state."""
from __future__ import annotations

import asyncio
import re
import secrets
import shutil
import threading
import time
from pathlib import Path

import networkx as nx

from ..config import get_settings
from ..schemas import SessionMeta, SessionSnapshot
from ..security.crypto import read_encrypted, read_json, write_encrypted, write_json

_SAFE_ID = re.compile(r"^[a-z0-9_]{3,64}$")


def new_id(prefix: str) -> str:
    return f"{prefix}_{secrets.token_hex(6)}"


def _check_id(value: str) -> str:
    # Ids become path segments: strict allow-list prevents traversal.
    if not _SAFE_ID.match(value):
        raise ValueError("invalid id")
    return value


def ws_dir(ws: str) -> Path:
    return get_settings().data_dir / "workspaces" / _check_id(ws)


def session_dir(ws: str, sid: str) -> Path:
    return ws_dir(ws) / "sessions" / _check_id(sid)


class LiveSession:
    """Runtime state for one session: snapshot, NetworkX graph, subscribers, buffers."""

    def __init__(self, snap: SessionSnapshot) -> None:
        self.snap = snap
        self.graph = nx.DiGraph()
        for n in snap.nodes:
            self.graph.add_node(n.id)
        for e in snap.edges:
            self.graph.add_edge(e.source, e.target, id=e.id, relation=e.relation)
        self.lock = asyncio.Lock()
        self.subscribers: set = set()
        self.pending_text: list[str] = []  # transcript lines awaiting extraction
        self.last_extract = time.monotonic()
        self.started_mono = time.monotonic() - snap.meta.duration_sec
        self.replay_task: asyncio.Task | None = None
        self.replay_speed = 1.0
        self.replay_paused = False
        self.replay_use_ai = False
        self.label_vecs: dict = {}  # node id -> label embedding (dedup cache)
        self.metrics = {"audio_to_node_ms": [], "merges": 0, "frames_received": 0, "frames_skipped": 0}

    @property
    def meta(self) -> SessionMeta:
        return self.snap.meta

    def now_sec(self) -> float:
        return round(time.monotonic() - self.started_mono, 1)

    def node(self, nid: str):
        return next((n for n in self.snap.nodes if n.id == nid), None)

    def save(self) -> None:
        save_snapshot(self.snap)

    async def broadcast(self, message: dict) -> None:
        dead = []
        for ws in list(self.subscribers):
            try:
                await ws.send_json(message)
            except Exception:  # client went away
                dead.append(ws)
        for ws in dead:
            self.subscribers.discard(ws)


# --------------------------------------------------------------------------- persistence
def save_snapshot(snap: SessionSnapshot) -> None:
    d = session_dir(snap.meta.workspace_id, snap.meta.id)
    write_json(d / "snapshot.enc", snap.model_dump())


def load_snapshot(ws: str, sid: str) -> SessionSnapshot | None:
    p = session_dir(ws, sid) / "snapshot.enc"
    data = read_json(p)
    return SessionSnapshot.model_validate(data) if data else None


def list_sessions(ws: str) -> list[SessionMeta]:
    root = ws_dir(ws) / "sessions"
    if not root.exists():
        return []
    out = []
    for d in root.iterdir():
        snap = _cache.get(d.name)
        if snap:
            out.append(snap.meta)
            continue
        data = read_json(d / "snapshot.enc")
        if data:
            out.append(SessionMeta.model_validate(data["meta"]))
    return sorted(out, key=lambda m: m.created_at, reverse=True)


def save_frame(ws: str, sid: str, fid: str, jpeg: bytes) -> None:
    write_encrypted(session_dir(ws, sid) / "frames" / f"{_check_id(fid)}.enc", jpeg)


def load_frame(ws: str, sid: str, fid: str) -> bytes | None:
    p = session_dir(ws, sid) / "frames" / f"{_check_id(fid)}.enc"
    return read_encrypted(p) if p.exists() else None


def hard_delete(ws: str, sid: str) -> bool:
    """Removes snapshot, transcript, frames. Caller also purges vector memory."""
    root = (ws_dir(ws) / "sessions").resolve()
    target = session_dir(ws, sid).resolve()
    # Destructive op on a derived path: must sit strictly below the workspace sessions root.
    if root not in target.parents or not (target / "snapshot.enc").exists():
        return False
    shutil.rmtree(target)
    _cache.pop(sid, None)
    return True


# --------------------------------------------------------------------------- live registry
_cache: dict[str, LiveSession] = {}
_reg_lock = threading.Lock()


def get_live(ws: str, sid: str) -> LiveSession | None:
    with _reg_lock:
        live = _cache.get(sid)
        if live:
            return live if live.meta.workspace_id == ws else None  # tenant isolation
        try:
            snap = load_snapshot(ws, sid)
        except ValueError:
            return None
        if not snap:
            return None
        live = LiveSession(snap)
        _cache[sid] = live
        return live


def register(snap: SessionSnapshot) -> LiveSession:
    live = LiveSession(snap)
    with _reg_lock:
        _cache[snap.meta.id] = live
    live.save()
    return live


def reset_cache() -> None:
    with _reg_lock:
        _cache.clear()
