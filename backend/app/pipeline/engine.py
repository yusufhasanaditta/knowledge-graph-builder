"""Dual-path orchestration.

Fast path: transcript line -> redact -> store/broadcast -> (windowed) extract -> merge -> diff.
Slow path: changed screen frame -> store encrypted -> vision extraction -> merge -> diff.
Both paths finish with the cross-session contradiction check and memory indexing."""
from __future__ import annotations

import base64
import logging
import time

from ..config import get_settings
from ..providers.llm import get_llm, wrap_data
from ..schemas import Extraction, Frame, GraphDiff, TranscriptLine, fmt_ts
from ..security.redaction import redact
from ..store.memory import MemoryEntry, memory
from ..store.sessions import LiveSession, new_id, save_frame
from .contradiction import check_nodes, index_nodes
from .extract import extract
from .merge import apply_extraction

log = logging.getLogger(__name__)


class FrameAnalysis(Extraction):
    caption: str = ""
    ocr_text: str = ""


VISION_SYSTEM = """You read a screen-share frame from a meeting or lecture (slide, whiteboard, diagram, code).
Return: caption (one sentence), ocr_text (the important visible text, max ~80 words),
and knowledge-graph nodes/edges for the concepts, systems, decisions and questions shown, using the same rules
as a transcript: short Title Case labels, reuse EXISTING labels when they match."""


def _current_frame(live: LiveSession, ts: float) -> str | None:
    if live.snap.frames and ts - live.snap.frames[-1].timestamp_sec <= 90:
        return live.snap.frames[-1].id
    return None


async def _finish(live: LiveSession, diff: GraphDiff, t_received: float | None = None) -> GraphDiff:
    touched = diff.added_nodes + diff.updated_nodes
    contradictions = await check_nodes(live, touched)
    if contradictions:
        diff.contradictions = contradictions
        flagged = {c.conflicting_node_id for c in contradictions}
        for n in live.snap.nodes:
            if n.id in flagged and n not in diff.added_nodes and n not in diff.updated_nodes:
                diff.updated_nodes.append(n)
    index_nodes(live, touched)
    live.meta.duration_sec = max(live.meta.duration_sec, diff.timestamp_sec)
    live.save()
    if t_received is not None and diff.added_nodes:
        ms = (time.monotonic() - t_received) * 1000
        live.metrics["audio_to_node_ms"] = (live.metrics["audio_to_node_ms"] + [round(ms)])[-200:]
    if not diff.is_empty():
        await live.broadcast({"type": "graph_diff", "diff": diff.model_dump()})
    return diff


async def add_transcript(live: LiveSession, speaker: str, text: str, ts: float | None = None, source: str = "audio") -> TranscriptLine | None:
    text = (text or "").strip()[:4000]
    if not text:
        return None
    ts = live.now_sec() if ts is None else ts
    r = redact(text) if get_settings().redact_before_llm else None
    speaker = live.meta.speaker_names.get(speaker, speaker)[:60]
    line = TranscriptLine(
        id=new_id("t"), speaker=speaker, text=r.text if r else text, timestamp_sec=ts, source=source, redactions=r.total if r else 0  # type: ignore[arg-type]
    )
    live.snap.transcript.append(line)
    live.pending_text.append(line.id)
    memory(live.meta.workspace_id).add(
        [MemoryEntry(id=new_id("mem"), session_id=live.meta.id, session_title=live.meta.title, kind="transcript",
                     text=f"{line.speaker}: {line.text}", timestamp_sec=ts, speaker=line.speaker)],
        save=False,
    )
    await live.broadcast({"type": "transcript", "line": line.model_dump()})
    return line


async def maybe_extract(live: LiveSession, force: bool = False) -> GraphDiff | None:
    """Run extraction when the window elapsed (fast path cadence ~ every few seconds)."""
    if not live.pending_text:
        return None
    if not force and time.monotonic() - live.last_extract < get_settings().extraction_window_s:
        return None
    async with live.lock:
        ids = set(live.pending_text)
        live.pending_text.clear()
        live.last_extract = time.monotonic()
        t0 = time.monotonic()
        lines = [l for l in live.snap.transcript if l.id in ids]
        if not lines:
            return None
        # Give the model a little preceding context for pronouns / references.
        first = live.snap.transcript.index(lines[0])
        context = live.snap.transcript[max(0, first - 3) : first]
        window = [(l.speaker, fmt_ts(l.timestamp_sec), l.text) for l in context + lines]
        ext, mode = await extract(window, [n.label for n in live.snap.nodes])
        ts = lines[-1].timestamp_sec
        diff = apply_extraction(live, ext, ts, source="audio", frame_id=_current_frame(live, ts), default_speaker=lines[-1].speaker)
        memory(live.meta.workspace_id).save()
        await live.broadcast({"type": "status", "extractor": mode})
        return await _finish(live, diff, t0)


async def apply_fixture(live: LiveSession, ext: Extraction, ts: float, source: str = "replay") -> GraphDiff:
    """Deterministic path used by demo/replay and historical seeding."""
    async with live.lock:
        diff = apply_extraction(live, ext, ts, source=source, frame_id=_current_frame(live, ts))
        return await _finish(live, diff)


async def add_frame(live: LiveSession, image: bytes, diff_ratio: float, ts: float | None = None,
                    analysis: FrameAnalysis | None = None, is_svg: bool = False) -> Frame:
    ts = live.now_sec() if ts is None else ts
    frame = Frame(id=new_id("f"), timestamp_sec=ts, diff_ratio=round(diff_ratio, 3))
    save_frame(live.meta.workspace_id, live.meta.id, frame.id, image)
    live.metrics["frames_received"] += 1

    llm = get_llm()
    if analysis is None and llm.vision_available and not is_svg:
        analysis = await llm.structured(
            VISION_SYSTEM,
            f"EXISTING NODE LABELS: {', '.join(n.label for n in live.snap.nodes[-60:]) or '(none)'}\n"
            f"Recent speech for context:\n{wrap_data(' '.join(l.text for l in live.snap.transcript[-4:]))}",
            FrameAnalysis,
            image_b64_jpeg=base64.b64encode(image).decode(),
        )
    if analysis:
        frame.caption = redact(analysis.caption).text[:300]
        frame.ocr_text = redact(analysis.ocr_text).text[:1500]
    live.snap.frames.append(frame)
    await live.broadcast({"type": "frame", "frame": frame.model_dump()})
    if frame.ocr_text:
        ocr_line = await add_transcript(live, "Screen", frame.ocr_text, ts, source="ocr")
        if ocr_line and ocr_line.id in live.pending_text:  # already covered by the vision extraction below
            live.pending_text.remove(ocr_line.id)
    if analysis and (analysis.nodes or analysis.edges):
        async with live.lock:
            diff = apply_extraction(live, analysis, ts, source="screen", frame_id=frame.id)
            await _finish(live, diff)
    else:
        live.save()
    return frame
