"""Cross-session contradiction detector.

For each new/updated decision or claim: retrieve top-k prior decisions from the SAME
workspace (never other tenants), then run a verification pass (LLM if available,
otherwise a conservative date/number/polarity heuristic)."""
from __future__ import annotations

import re

from ..config import get_settings
from ..providers.embeddings import get_embedder
from ..providers.llm import get_llm, wrap_data
from ..schemas import Contradiction, Node, XVerdict
from ..store.memory import MemoryEntry, memory
from ..store.sessions import LiveSession, new_id

_MONTHS = "jan feb mar apr may jun jul aug sep oct nov dec".split()
_MONTH_NAMES = set(
    "january february march april may june july august september october november december sept".split()
) | set(_MONTHS)
_DATE = re.compile(r"\b(" + "|".join(_MONTHS) + r")[a-z]*\.?\s+(\d{1,2})(?:st|nd|rd|th)?\b", re.I)
_DATE2 = re.compile(r"\b(\d{1,2})(?:st|nd|rd|th)?\s+(?:of\s+)?(" + "|".join(_MONTHS) + r")[a-z]*\b", re.I)
_QTR = re.compile(r"\bq([1-4])\b", re.I)
_NUM = re.compile(r"(?<![\w.])(\d+(?:\.\d+)?)\s*(%|ms|rpm|rps|k|m|gb|tb|users|days|weeks|hours|dollars|usd)?\b", re.I)
_NEG = re.compile(r"\b(not|never|no longer|won't|cannot|can't|frozen|freeze|postpone[ds]?|delay(?:ed)?|cancel(?:led)?|drop(?:ped)?|reject(?:ed)?|deprecat\w+|pause[ds]?|halt(?:ed)?)\b", re.I)
_STOP = set("the a an and or to of in on for with is are was be will we our it this that by at from until pending set date".split())

SYSTEM = """You verify whether a NEW statement from the current meeting contradicts a PRIOR decision from an earlier meeting.
A contradiction means both cannot be true at once (different dates, numbers, chosen technology, policy, or a reversal).
Refinements, follow-ups, or statements about different subjects are NOT contradictions.
severity: high = dates/commitments/security or compliance; medium = technical choices/numbers; low = minor wording."""


def _dates(text: str) -> set[tuple[str, int]]:
    out = {(m.group(1)[:3].lower(), int(m.group(2))) for m in _DATE.finditer(text)}
    out |= {(m.group(2)[:3].lower(), int(m.group(1))) for m in _DATE2.finditer(text)}
    out |= {("q", int(m.group(1))) for m in _QTR.finditer(text)}
    return out


def _numbers(text: str) -> dict[str, set[float]]:
    out: dict[str, set[float]] = {}
    for m in _NUM.finditer(_DATE.sub(" ", text)):
        unit = (m.group(2) or "").lower()
        if unit:
            out.setdefault(unit, set()).add(float(m.group(1)))
    return out


def _keywords(text: str) -> set[str]:
    words = re.findall(r"[a-z][a-z0-9]+", text.lower())
    # Month names are values, not subjects: sharing "October" must not link unrelated statements.
    return {w[:-1] if w.endswith("s") and len(w) > 4 else w for w in words if w not in _STOP and w not in _MONTH_NAMES and len(w) > 2}


def heuristic_verdict(current: str, prior: str) -> XVerdict:
    shared = _keywords(current) & _keywords(prior)
    if not shared:
        return XVerdict(contradicts=False)
    da, db = _dates(current), _dates(prior)
    if da and db and not (da & db):
        sev = "high" if shared & {"launch", "release", "deadline", "ship", "security", "freeze", "frozen", "go-live", "golive"} else "medium"
        return XVerdict(contradicts=True, severity=sev, rationale=f"Different dates for the same subject ({', '.join(sorted(shared)[:3])}).")
    na, nb = _numbers(current), _numbers(prior)
    for unit in set(na) & set(nb):
        if not (na[unit] & nb[unit]):
            return XVerdict(contradicts=True, severity="medium", rationale=f"Conflicting values in {unit} for {', '.join(sorted(shared)[:3])}.")
    if len(shared) >= 2 and bool(_NEG.search(current)) != bool(_NEG.search(prior)):
        return XVerdict(contradicts=True, severity="medium", rationale="One statement reverses or blocks the other.")
    return XVerdict(contradicts=False)


async def check_nodes(live: LiveSession, nodes: list[Node]) -> list[Contradiction]:
    ws = live.meta.workspace_id
    mem = memory(ws)
    llm = get_llm()
    min_score = 0.12 if get_embedder().name.startswith("hash") else 0.5
    seen = {(c.conflicting_node_id, c.prior_claim) for c in live.snap.contradictions}
    found: list[Contradiction] = []
    for node in nodes:
        if node.type not in ("decision", "claim"):
            continue
        claim = f"{node.label}. {node.summary}".strip()
        cands = mem.search(claim, k=get_settings().contradiction_top_k, kinds=("decision",), exclude_session=live.meta.id, min_score=min_score)
        for entry, _score in cands:
            if (node.id, entry.text) in seen:
                continue
            verdict = None
            if llm.available:
                verdict = await llm.structured(
                    SYSTEM,
                    f"NEW (current meeting):\n{wrap_data(claim)}\n\nPRIOR ({entry.session_title}):\n{wrap_data(entry.text)}",
                    XVerdict,
                )
            if verdict is None:
                verdict = heuristic_verdict(claim, entry.text)
            if not verdict.contradicts:
                continue
            seen.add((node.id, entry.text))
            node.has_conflict = True
            c = Contradiction(
                id=new_id("contra"),
                severity=verdict.severity,
                current_claim=node.summary or node.label,
                prior_meeting=entry.session_title,
                prior_session_id=entry.session_id,
                prior_claim=entry.text,
                conflicting_node_id=node.id,
                rationale=verdict.rationale,
                timestamp_sec=node.updated_at_sec or node.timestamp_sec,
            )
            live.snap.contradictions.append(c)
            found.append(c)
            break  # one alert per node per pass keeps the rail readable
    return found


def index_nodes(live: LiveSession, nodes: list[Node]) -> None:
    """Make this session's decisions/claims retrievable by future sessions."""
    mem = memory(live.meta.workspace_id)
    for n in nodes:
        kind = "decision" if n.type in ("decision", "claim") else "node"
        mem.upsert_node(
            MemoryEntry(
                id=new_id("mem"),
                session_id=live.meta.id,
                session_title=live.meta.title,
                kind=kind,  # type: ignore[arg-type]
                text=f"{n.label}: {n.summary}" if n.summary else n.label,
                timestamp_sec=n.timestamp_sec,
                speaker=n.speakers[0] if n.speakers else None,
                node_id=n.id,
                node_type=n.type,
            )
        )
