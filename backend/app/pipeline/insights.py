"""Extra features: Ask-the-meeting Q&A, auto minutes (MD/PDF/JSON), cross-session global graph."""
from __future__ import annotations

import re
import numpy as np

from ..providers.embeddings import get_embedder
from ..providers.llm import get_llm, wrap_data
from ..schemas import AskOut, Citation, SessionSnapshot, fmt_ts
from ..store.memory import memory
from ..store.sessions import get_live, list_sessions
from .merge import normalise

# =========================================================================== Q&A
QA_SYSTEM = """Answer the user's question using ONLY the numbered meeting excerpts provided.
Cite excerpts inline like [1] or [2][3]. If the excerpts do not contain the answer, say so plainly.
Be concise: 1-4 sentences or a short bullet list. Mention when something was decided and by whom when known."""


async def ask(ws: str, question: str, session_id: str | None) -> AskOut:
    raw = memory(ws).search(question, k=20, session_id=session_id)
    # A moment is indexed as both a transcript line and a node: keep one per (session, second).
    seen: set[tuple[str, int]] = set()
    unique = []
    for e, s in raw:
        key = (e.session_id, int(e.timestamp_sec))
        if key not in seen:
            seen.add(key)
            unique.append((e, s))
    # Diversity: the best moment from each of up to 3 meetings first, so history isn't drowned out.
    lead, lead_sessions = [], set()
    for e, s in unique:
        if e.session_id not in lead_sessions and len(lead_sessions) < 3:
            lead_sessions.add(e.session_id)
            lead.append((e, s))
    hits = (lead + [h for h in unique if h not in lead])[:8]
    titles = {m.id: m.title for m in list_sessions(ws)}
    cites = [
        Citation(
            n=i + 1,
            session_id=e.session_id,
            session_title=titles.get(e.session_id, e.session_title),
            timestamp_label=fmt_ts(e.timestamp_sec),
            timestamp_sec=e.timestamp_sec,
            speaker=e.speaker,
            text=e.text[:400],
            node_id=e.node_id,
        )
        for i, (e, _s) in enumerate(hits)
    ]
    if not cites:
        return AskOut(answer="I couldn't find anything about that in the recorded meetings yet.", citations=[], mode="none")
    excerpts = "\n".join(f"[{c.n}] ({c.session_title} @ {c.timestamp_label}) {c.text}" for c in cites)
    llm = get_llm()
    answer = await llm.text(QA_SYSTEM, f"EXCERPTS:\n{wrap_data(excerpts)}\n\nQUESTION: {question}") if llm.available else None
    if answer:
        used = {int(n) for n in re.findall(r"\[(\d+)\]", answer)}
        cites = [c for c in cites if c.n in used] or cites[:3]
        return AskOut(answer=answer, citations=cites, mode=llm.provider)
    # Offline: extractive answer from the best matches.
    top = cites[:4]
    answer = "Most relevant moments:\n" + "\n".join(f"- {c.text} [{c.n}]" for c in top)
    return AskOut(answer=answer, citations=top, mode="offline")


# =========================================================================== summary / minutes
SUM_SYSTEM = """Write a crisp executive summary (3-5 sentences) of this meeting from the structured notes.
Focus on outcomes: what was decided, what is blocked, what is unresolved. No preamble."""


async def summarize(snap: SessionSnapshot) -> str:
    decisions = [n for n in snap.nodes if n.type == "decision"]
    questions = [n for n in snap.nodes if n.type == "question"]
    llm = get_llm()
    if llm.available:
        notes = "\n".join(
            [f"DECISION: {n.label} - {n.summary}" for n in decisions]
            + [f"OPEN QUESTION: {n.label}" for n in questions]
            + [f"ACTION: {a.task} ({a.owner}, {a.deadline or 'no deadline'})" for a in snap.action_items]
            + [f"CONFLICT: {c.current_claim} vs prior '{c.prior_claim}' ({c.prior_meeting})" for c in snap.contradictions]
            + [f"TOPIC: {n.label}" for n in sorted(snap.nodes, key=lambda n: -n.mentions)[:10] if n.type in ("concept", "system")]
        )
        text = await llm.text(SUM_SYSTEM, wrap_data(notes))
        if text:
            return text
    top = [n.label for n in sorted(snap.nodes, key=lambda n: -n.mentions) if n.type in ("concept", "system")][:5]
    parts = [f"This {snap.meta.kind} covered {', '.join(top) or 'several topics'}."]
    if decisions:
        parts.append(f"{len(decisions)} decision(s) were made, including: {decisions[0].summary or decisions[0].label}")
    if snap.action_items:
        parts.append(f"{len(snap.action_items)} action item(s) were assigned.")
    if snap.contradictions:
        parts.append(f"{len(snap.contradictions)} conflict(s) with earlier meetings need resolution.")
    if questions:
        parts.append(f"{len(questions)} question(s) remain open.")
    return " ".join(parts)


def minutes_markdown(snap: SessionSnapshot, summary: str) -> str:
    m = snap.meta
    out = [f"# {m.title}", "", f"*{m.kind.title()} · duration {fmt_ts(m.duration_sec)} · {len(snap.nodes)} concepts · "
           f"{len(snap.transcript)} transcript lines*", "", "## Summary", "", summary, ""]
    dec = [n for n in snap.nodes if n.type == "decision"]
    if dec:
        out += ["## Decisions", ""] + [f"- **{n.label}** ({n.timestamp_label}) - {n.summary}" for n in dec] + [""]
    if snap.action_items:
        out += ["## Action items", "", "| Status | Task | Owner | Deadline | At |", "|---|---|---|---|---|"]
        out += [f"| {'[x]' if a.status == 'completed' else '[ ]'} {a.status} | {a.task} | {a.owner} | {a.deadline or '-'} | {a.source_timestamp} |"
                for a in snap.action_items] + [""]
    if snap.contradictions:
        out += ["## Conflicts with earlier meetings", ""]
        out += [f"- **[{c.severity.upper()}] {c.status}** - now: \"{c.current_claim}\" vs *{c.prior_meeting}*: \"{c.prior_claim}\"" +
                (f" - {c.rationale}" if c.rationale else "") for c in snap.contradictions] + [""]
    qs = [n for n in snap.nodes if n.type == "question"]
    if qs:
        out += ["## Open questions", ""] + [f"- {n.label} ({n.timestamp_label})" for n in qs] + [""]
    topics = [n for n in snap.nodes if n.type in ("concept", "system")]
    if topics:
        out += ["## Key topics", ""] + [f"- {n.label}" + (f" - {n.summary}" if n.summary else "") for n in sorted(topics, key=lambda n: -n.mentions)[:15]] + [""]
    return "\n".join(out)


def _latin1(s: str) -> str:
    return s.encode("latin-1", "replace").decode("latin-1")


def minutes_pdf(snap: SessionSnapshot, summary: str) -> bytes:
    from fpdf import FPDF

    pdf = FPDF()
    pdf.set_auto_page_break(True, 15)
    pdf.add_page()
    pdf.set_font("Helvetica", "B", 18)
    pdf.multi_cell(0, 9, _latin1(snap.meta.title), new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "", 9)
    pdf.set_text_color(100, 100, 100)
    pdf.multi_cell(0, 5, _latin1(f"{snap.meta.kind.title()} - duration {fmt_ts(snap.meta.duration_sec)} - generated by Knowledge Graph Builder"), new_x="LMARGIN", new_y="NEXT")
    pdf.set_text_color(0, 0, 0)

    def section(title: str) -> None:
        pdf.ln(4)
        pdf.set_font("Helvetica", "B", 13)
        pdf.multi_cell(0, 7, _latin1(title), new_x="LMARGIN", new_y="NEXT")
        pdf.set_font("Helvetica", "", 10)

    def bullet(text: str) -> None:
        pdf.multi_cell(0, 5.5, _latin1("- " + text), new_x="LMARGIN", new_y="NEXT")

    section("Summary")
    pdf.multi_cell(0, 5.5, _latin1(summary), new_x="LMARGIN", new_y="NEXT")
    dec = [n for n in snap.nodes if n.type == "decision"]
    if dec:
        section("Decisions")
        for n in dec:
            bullet(f"{n.label} ({n.timestamp_label}): {n.summary}")
    if snap.action_items:
        section("Action items")
        for a in snap.action_items:
            bullet(f"[{a.status}] {a.task} - owner: {a.owner}; deadline: {a.deadline or '-'}; at {a.source_timestamp}")
    if snap.contradictions:
        section("Conflicts with earlier meetings")
        for c in snap.contradictions:
            bullet(f"[{c.severity.upper()}/{c.status}] now: \"{c.current_claim}\" vs {c.prior_meeting}: \"{c.prior_claim}\"")
    qs = [n for n in snap.nodes if n.type == "question"]
    if qs:
        section("Open questions")
        for n in qs:
            bullet(f"{n.label} ({n.timestamp_label})")
    return bytes(pdf.output())


def actions_csv(snap: SessionSnapshot) -> str:
    import csv
    import io

    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["Summary", "Assignee", "Due", "Status", "Source", "Timestamp"])
    for a in snap.action_items:
        # Leading =,+,-,@ would execute as formulas in Excel/Sheets (CSV injection).
        safe = [("'" + v) if v and v[0] in "=+-@" else v for v in (a.task, a.owner, a.deadline or "")]
        w.writerow([safe[0], safe[1], safe[2], a.status, snap.meta.title, a.source_timestamp])
    return buf.getvalue()


# =========================================================================== global graph
def global_graph(ws: str, threshold: float = 0.88) -> dict:
    """Merge every session's graph in the workspace into one organisation-wide map."""
    metas = sorted(list_sessions(ws), key=lambda m: m.created_at)
    gnodes: list[dict] = []
    key_index: dict[str, int] = {}
    vecs: list[np.ndarray] = []
    node_map: dict[tuple[str, str], int] = {}
    emb = get_embedder()

    for m in metas:
        live = get_live(ws, m.id)
        if not live:
            continue
        snap = live.snap
        labels = [n.label for n in snap.nodes]
        lv = emb.embed(labels) if labels else []
        for n, v in zip(snap.nodes, lv):
            key = normalise(n.label)
            gi = key_index.get(key)
            if gi is None and vecs:
                sims = np.stack(vecs) @ v
                best = int(np.argmax(sims))
                if sims[best] >= threshold and gnodes[best]["type"] == n.type:
                    gi = best
            occ = {"session_id": m.id, "session_title": m.title, "created_at": m.created_at,
                   "timestamp_label": n.timestamp_label, "summary": n.summary, "node_id": n.id}
            if gi is None:
                gi = len(gnodes)
                key_index[key] = gi
                vecs.append(v)
                gnodes.append({"id": f"g{gi}", "label": n.label, "type": n.type, "occurrences": [occ],
                               "has_conflict": n.has_conflict, "mentions": n.mentions})
            else:
                g = gnodes[gi]
                g["occurrences"].append(occ)
                g["mentions"] += n.mentions
                g["has_conflict"] = g["has_conflict"] or n.has_conflict
                if n.type == "decision":
                    g["type"] = "decision"
            node_map[(m.id, n.id)] = gi

    edges: dict[tuple[int, int, str], dict] = {}
    for m in metas:
        live = get_live(ws, m.id)
        if not live:
            continue
        for e in live.snap.edges:
            s, t = node_map.get((m.id, e.source)), node_map.get((m.id, e.target))
            if s is None or t is None or s == t:
                continue
            k = (s, t, e.relation)
            if k in edges:
                edges[k]["weight"] += 1
                if m.id not in edges[k]["sessions"]:
                    edges[k]["sessions"].append(m.id)
            else:
                edges[k] = {"id": f"ge{len(edges)}", "source": f"g{s}", "target": f"g{t}", "relation": e.relation, "weight": 1, "sessions": [m.id]}

    for g in gnodes:
        g["session_count"] = len({o["session_id"] for o in g["occurrences"]})
    sessions = [{"id": m.id, "title": m.title, "created_at": m.created_at, "is_historical": m.is_historical} for m in metas]
    return {"nodes": gnodes, "edges": list(edges.values()), "sessions": sessions}
