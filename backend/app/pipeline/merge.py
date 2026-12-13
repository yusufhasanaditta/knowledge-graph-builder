"""Node deduplication + incremental graph diffs.

Resolution order for every extracted label:
 1. exact normalised label / alias match
 2. semantic similarity of label embeddings >= threshold (type-compatible)
 3. otherwise a new node
"""
from __future__ import annotations

import re

import numpy as np

from ..config import get_settings
from ..providers.embeddings import cosine, get_embedder
from ..schemas import ActionItem, Edge, Extraction, GraphDiff, Node, fmt_ts
from ..store.sessions import LiveSession, new_id

_FILLER = {"the", "a", "an", "our", "new", "of", "for", "to"}
_ALIASES = {"postgresql": "postgres", "k8s": "kubernetes", "oauth 2": "oauth2", "oauth 2.0": "oauth2", "db": "database"}
# Types that may merge with each other (a concept later confirmed as a system, etc.)
_COMPAT = {
    "concept": {"concept", "system", "claim"},
    "system": {"system", "concept"},
    "decision": {"decision", "claim"},
    "claim": {"claim", "decision", "concept"},
    "question": {"question"},
}


def normalise(label: str) -> str:
    s = label.lower().strip()
    for a, b in _ALIASES.items():
        s = re.sub(rf"\b{re.escape(a)}\b", b, s)
    s = re.sub(r"[^\w\s?]", " ", s)
    words = [w for w in s.split() if w not in _FILLER]
    words = [w[:-1] if len(w) > 4 and w.endswith("s") and not w.endswith("ss") else w for w in words]
    return " ".join(words)


def _slug(label: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "_", label.lower()).strip("_")[:40] or "node"
    return f"n_{s}"


class Resolver:
    """Maps labels -> node ids for one LiveSession, caching label embeddings."""

    def __init__(self, live: LiveSession) -> None:
        self.live = live
        self.threshold = get_settings().dedup_threshold
        self.vecs: dict[str, np.ndarray] = live.label_vecs

    def _vec_matrix(self) -> tuple[list[Node], np.ndarray]:
        nodes = self.live.snap.nodes
        missing = [n for n in nodes if n.id not in self.vecs]
        if missing:
            for n, v in zip(missing, get_embedder().embed([n.label for n in missing])):
                self.vecs[n.id] = v
        if not nodes:
            return [], np.zeros((0, get_embedder().dim), dtype=np.float32)
        return nodes, np.stack([self.vecs[n.id] for n in nodes])

    def find(self, label: str, type_: str | None = None) -> Node | None:
        key = normalise(label)
        for n in self.live.snap.nodes:
            if normalise(n.label) == key or key in (normalise(a) for a in n.aliases):
                return n
        nodes, mat = self._vec_matrix()
        if not nodes:
            return None
        scores = cosine(get_embedder().embed([label])[0], mat)
        best = int(np.argmax(scores))
        if scores[best] >= self.threshold:
            cand = nodes[best]
            if type_ is None or cand.type in _COMPAT.get(type_, {type_}):
                return cand
        return None


def apply_extraction(
    live: LiveSession,
    ext: Extraction,
    ts: float,
    source: str = "audio",
    frame_id: str | None = None,
    default_speaker: str | None = None,
) -> GraphDiff:
    snap = live.snap
    diff = GraphDiff(session_id=snap.meta.id, timestamp_sec=ts)
    res = Resolver(live)
    label_to_id: dict[str, str] = {}
    updated: dict[str, Node] = {}

    for xn in ext.nodes:
        speaker = xn.speaker or default_speaker
        existing = res.find(xn.label, xn.type)
        if existing:
            live.metrics["merges"] += 1
            existing.mentions += 1
            existing.updated_at_sec = ts
            existing.confidence = round(max(existing.confidence, xn.confidence), 2)
            if xn.label != existing.label and xn.label not in existing.aliases and len(existing.aliases) < 8:
                existing.aliases.append(xn.label)
            if speaker and speaker not in existing.speakers:
                existing.speakers.append(speaker)
            if xn.summary and xn.summary not in existing.summary and len(existing.summary) < 400:
                existing.summary = (existing.summary + " " + xn.summary).strip()[:600]
            # A concept later stated as a decision gets promoted.
            if xn.type == "decision" and existing.type in ("concept", "claim"):
                existing.type = "decision"
            if frame_id and not existing.frame_id:
                existing.frame_id = frame_id
            label_to_id[xn.label] = existing.id
            if not any(n.id == existing.id for n in diff.added_nodes):
                updated[existing.id] = existing
            continue
        nid = _slug(xn.label)
        if any(n.id == nid for n in snap.nodes):
            nid = f"{nid}_{new_id('x')[-4:]}"
        node = Node(
            id=nid,
            label=xn.label,
            type=xn.type,
            source=source,  # type: ignore[arg-type]
            timestamp_sec=ts,
            timestamp_label=fmt_ts(ts),
            summary=xn.summary,
            confidence=xn.confidence,
            speakers=[speaker] if speaker else [],
            frame_id=frame_id,
            updated_at_sec=ts,
        )
        snap.nodes.append(node)
        live.graph.add_node(nid)
        label_to_id[xn.label] = nid
        diff.added_nodes.append(node)

    def resolve(label: str) -> str | None:
        if label in label_to_id:
            return label_to_id[label]
        n = res.find(label)
        return n.id if n else None

    existing_edges = {(e.source, e.target, e.relation): e for e in snap.edges}
    for xe in ext.edges:
        s, t = resolve(xe.source), resolve(xe.target)
        if not s or not t or s == t:
            continue
        key = (s, t, xe.relation)
        if key in existing_edges:
            existing_edges[key].weight = min(10.0, existing_edges[key].weight + 0.5)
            continue
        edge = Edge(id=new_id("e"), source=s, target=t, relation=xe.relation, timestamp_sec=ts)
        snap.edges.append(edge)
        existing_edges[key] = edge
        live.graph.add_edge(s, t, id=edge.id, relation=edge.relation)
        diff.added_edges.append(edge)

    known_tasks = {normalise(a.task) for a in snap.action_items}
    for xa in ext.action_items:
        if normalise(xa.task) in known_tasks:
            continue
        known_tasks.add(normalise(xa.task))
        owner = (xa.owner or "Unassigned").strip()
        owner = snap.meta.speaker_names.get(owner, owner)
        linked = res.find(xa.task)
        item = ActionItem(
            id=new_id("act"),
            task=xa.task,
            owner=owner,
            deadline=xa.deadline,
            source_timestamp=fmt_ts(ts),
            timestamp_sec=ts,
            node_id=linked.id if linked else None,
        )
        snap.action_items.append(item)
        diff.action_items.append(item)

    diff.updated_nodes = list(updated.values())
    return diff
