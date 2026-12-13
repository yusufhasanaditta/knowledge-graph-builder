"""Core data contracts. Mirrored 1:1 in frontend/src/lib/types.ts - keep them in sync."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

NodeType = Literal["concept", "decision", "system", "question", "claim"]
Relation = Literal["depends_on", "blocks", "part_of", "contradicts", "relates_to", "decides", "answers", "implements"]
Source = Literal["audio", "screen", "manual", "replay"]
Severity = Literal["low", "medium", "high"]
Role = Literal["viewer", "editor", "admin", "redaction_reviewer"]

NODE_TYPES: tuple[str, ...] = ("concept", "decision", "system", "question", "claim")
RELATIONS: tuple[str, ...] = (
    "depends_on", "blocks", "part_of", "contradicts", "relates_to", "decides", "answers", "implements",
)


def fmt_ts(sec: float) -> str:
    sec = max(0, int(sec))
    h, rem = divmod(sec, 3600)
    m, s = divmod(rem, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m:02d}:{s:02d}"


class Strict(BaseModel):
    model_config = ConfigDict(extra="ignore", str_strip_whitespace=True)


# --------------------------------------------------------------------------- graph
class Node(Strict):
    id: str
    label: str = Field(min_length=1, max_length=120)
    type: NodeType = "concept"
    source: Source = "audio"
    timestamp_sec: float = 0
    timestamp_label: str = "00:00"
    summary: str = Field(default="", max_length=600)
    confidence: float = Field(default=0.7, ge=0, le=1)
    speakers: list[str] = Field(default_factory=list)
    aliases: list[str] = Field(default_factory=list)
    frame_id: str | None = None
    mentions: int = 1
    updated_at_sec: float = 0
    has_conflict: bool = False


class Edge(Strict):
    id: str
    source: str
    target: str
    relation: Relation = "relates_to"
    weight: float = Field(default=1.0, ge=0, le=10)
    timestamp_sec: float = 0


class ActionItem(Strict):
    id: str
    task: str = Field(min_length=1, max_length=300)
    owner: str = Field(default="Unassigned", max_length=80)
    deadline: str | None = Field(default=None, max_length=60)
    status: Literal["open", "completed", "dismissed"] = "open"
    source_timestamp: str = "00:00"
    timestamp_sec: float = 0
    node_id: str | None = None


class Contradiction(Strict):
    id: str
    severity: Severity = "medium"
    current_claim: str
    prior_meeting: str
    prior_session_id: str | None = None
    prior_claim: str
    conflicting_node_id: str | None = None
    rationale: str = ""
    status: Literal["unresolved", "resolved", "dismissed"] = "unresolved"
    timestamp_sec: float = 0


class TranscriptLine(Strict):
    id: str
    speaker: str = "Speaker 0"
    text: str = Field(max_length=4000)
    timestamp_sec: float = 0
    source: Literal["audio", "ocr"] = "audio"
    redactions: int = 0


class Frame(Strict):
    id: str
    timestamp_sec: float
    diff_ratio: float = 1.0
    ocr_text: str = ""
    caption: str = ""


class GraphDiff(Strict):
    """Incremental patch pushed to clients; never the full graph."""

    session_id: str
    timestamp_sec: float
    added_nodes: list[Node] = Field(default_factory=list)
    updated_nodes: list[Node] = Field(default_factory=list)
    added_edges: list[Edge] = Field(default_factory=list)
    action_items: list[ActionItem] = Field(default_factory=list)
    contradictions: list[Contradiction] = Field(default_factory=list)

    def is_empty(self) -> bool:
        return not (self.added_nodes or self.updated_nodes or self.added_edges or self.action_items or self.contradictions)


class SessionMeta(Strict):
    id: str
    title: str = Field(max_length=120)
    kind: Literal["meeting", "lecture"] = "meeting"
    workspace_id: str
    created_by: str
    created_at: float
    status: Literal["live", "ended"] = "live"
    duration_sec: float = 0
    consent_by: str | None = None
    consent_at: float | None = None
    speaker_names: dict[str, str] = Field(default_factory=dict)
    is_historical: bool = False
    is_demo: bool = False
    summary: str = ""


class SessionSnapshot(Strict):
    meta: SessionMeta
    nodes: list[Node] = Field(default_factory=list)
    edges: list[Edge] = Field(default_factory=list)
    action_items: list[ActionItem] = Field(default_factory=list)
    contradictions: list[Contradiction] = Field(default_factory=list)
    transcript: list[TranscriptLine] = Field(default_factory=list)
    frames: list[Frame] = Field(default_factory=list)


# --------------------------------------------------------------------------- LLM-facing (labels, not ids)
class XNode(Strict):
    label: str = Field(min_length=1, max_length=120)
    type: NodeType = "concept"
    summary: str = Field(default="", max_length=600)
    confidence: float = Field(default=0.7, ge=0, le=1)
    speaker: str | None = None

    @field_validator("type", mode="before")
    @classmethod
    def _coerce_type(cls, v: object) -> str:
        v = str(v or "concept").lower().strip()
        aliases = {"topic": "concept", "component": "system", "open_question": "question", "open question": "question"}
        v = aliases.get(v, v)
        return v if v in NODE_TYPES else "concept"


class XEdge(Strict):
    source: str = Field(min_length=1, max_length=120)
    target: str = Field(min_length=1, max_length=120)
    relation: Relation = "relates_to"

    @field_validator("relation", mode="before")
    @classmethod
    def _coerce_rel(cls, v: object) -> str:
        v = str(v or "relates_to").lower().strip().replace(" ", "_").replace("-", "_")
        return v if v in RELATIONS else "relates_to"


class XAction(Strict):
    task: str = Field(min_length=1, max_length=300)
    owner: str | None = None
    deadline: str | None = None


class Extraction(Strict):
    nodes: list[XNode] = Field(default_factory=list, max_length=25)
    edges: list[XEdge] = Field(default_factory=list, max_length=40)
    action_items: list[XAction] = Field(default_factory=list, max_length=15)


class XVerdict(Strict):
    contradicts: bool = False
    severity: Severity = "medium"
    rationale: str = Field(default="", max_length=400)


# --------------------------------------------------------------------------- API payloads
class LoginIn(Strict):
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=256)


class SessionCreate(Strict):
    title: str = Field(min_length=1, max_length=120)
    kind: Literal["meeting", "lecture"] = "meeting"
    consent_confirmed: bool = False


class StatusPatch(Strict):
    status: str = Field(max_length=20)


class SpeakerPatch(Strict):
    speaker_names: dict[str, str] = Field(default_factory=dict, max_length=20)


class AskIn(Strict):
    question: str = Field(min_length=2, max_length=500)
    session_id: str | None = None  # None = search all workspace sessions


class Citation(Strict):
    n: int
    session_id: str
    session_title: str
    timestamp_label: str
    timestamp_sec: float
    speaker: str | None = None
    text: str
    node_id: str | None = None


class AskOut(Strict):
    answer: str
    citations: list[Citation]
    mode: str
