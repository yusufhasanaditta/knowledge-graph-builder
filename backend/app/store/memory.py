"""Historical memory: per-workspace vector index (encrypted at rest, exact hard-delete).

Partitioned by workspace so retrieval can never cross tenants. A small numpy index is
plenty for thousands of meetings and avoids a server dependency (no Docker needed)."""
from __future__ import annotations

import io
import json
import threading
import time
from dataclasses import asdict, dataclass, field
from typing import Literal

import numpy as np

from ..config import get_settings
from ..providers.embeddings import cosine, get_embedder
from ..security.crypto import read_encrypted, write_encrypted

Kind = Literal["transcript", "node", "decision"]


@dataclass
class MemoryEntry:
    id: str
    session_id: str
    session_title: str
    kind: Kind
    text: str
    timestamp_sec: float = 0
    speaker: str | None = None
    node_id: str | None = None
    node_type: str | None = None
    created_at: float = field(default_factory=time.time)


class WorkspaceIndex:
    def __init__(self, ws: str) -> None:
        self.ws = ws
        self.entries: list[MemoryEntry] = []
        self.vecs = np.zeros((0, get_embedder().dim), dtype=np.float32)
        self.lock = threading.RLock()
        self._load()

    @property
    def path(self):
        return get_settings().data_dir / "workspaces" / self.ws / "memory.enc"

    def _load(self) -> None:
        if not self.path.exists():
            return
        buf = io.BytesIO(read_encrypted(self.path))
        npz = np.load(buf, allow_pickle=False)
        meta = json.loads(str(npz["meta"]))
        self.entries = [MemoryEntry(**e) for e in meta["entries"]]
        emb = get_embedder()
        if meta.get("embedder") == emb.name and len(self.entries) == len(npz["vecs"]):
            self.vecs = npz["vecs"].astype(np.float32)
        else:  # embedder changed -> re-embed from stored text
            self.vecs = emb.embed([e.text for e in self.entries]) if self.entries else self.vecs

    def save(self) -> None:
        with self.lock:
            buf = io.BytesIO()
            meta = {"embedder": get_embedder().name, "entries": [asdict(e) for e in self.entries]}
            np.savez(buf, vecs=self.vecs, meta=np.array(json.dumps(meta)))
            write_encrypted(self.path, buf.getvalue())

    def add(self, entries: list[MemoryEntry], save: bool = True) -> None:
        if not entries:
            return
        with self.lock:
            vecs = get_embedder().embed([e.text for e in entries])
            self.entries.extend(entries)
            self.vecs = np.vstack([self.vecs, vecs]) if len(self.vecs) else vecs
            if save:
                self.save()

    def upsert_node(self, entry: MemoryEntry) -> None:
        with self.lock:
            idx = next((i for i, e in enumerate(self.entries) if e.node_id == entry.node_id and e.session_id == entry.session_id), None)
            if idx is None:
                self.add([entry])
                return
            self.entries[idx] = entry
            self.vecs[idx] = get_embedder().embed([entry.text])[0]
            self.save()

    def search(
        self,
        query: str,
        k: int = 6,
        kinds: tuple[str, ...] | None = None,
        session_id: str | None = None,
        exclude_session: str | None = None,
        min_score: float = 0.0,
    ) -> list[tuple[MemoryEntry, float]]:
        with self.lock:
            if not self.entries:
                return []
            scores = cosine(get_embedder().embed([query])[0], self.vecs)
            order = np.argsort(-scores)
            out = []
            for i in order:
                e = self.entries[int(i)]
                if kinds and e.kind not in kinds:
                    continue
                if session_id and e.session_id != session_id:
                    continue
                if exclude_session and e.session_id == exclude_session:
                    continue
                if scores[i] < min_score:
                    break
                out.append((e, float(scores[i])))
                if len(out) >= k:
                    break
            return out

    def delete_session(self, session_id: str) -> int:
        with self.lock:
            keep = [i for i, e in enumerate(self.entries) if e.session_id != session_id]
            removed = len(self.entries) - len(keep)
            self.entries = [self.entries[i] for i in keep]
            self.vecs = self.vecs[keep] if keep else np.zeros((0, get_embedder().dim), dtype=np.float32)
            self.save()
            return removed


_indexes: dict[str, WorkspaceIndex] = {}
_lock = threading.Lock()


def memory(ws: str) -> WorkspaceIndex:
    with _lock:
        if ws not in _indexes:
            _indexes[ws] = WorkspaceIndex(ws)
        return _indexes[ws]


def reset_memory_cache() -> None:
    with _lock:
        _indexes.clear()
