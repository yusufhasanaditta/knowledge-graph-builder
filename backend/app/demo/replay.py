"""Historical seeding + deterministic replay of the demo meeting (no network)."""
from __future__ import annotations

import asyncio
import logging
import time

from ..providers.llm import get_llm
from ..schemas import Extraction, SessionMeta, SessionSnapshot
from ..security import audit
from ..store.memory import memory
from ..store.sessions import LiveSession, list_sessions, new_id, register
from ..pipeline.engine import FrameAnalysis, add_frame, add_transcript, apply_fixture, maybe_extract
from .data import DEMO_SCRIPT, HISTORICAL, slide_ocr, slide_svg

log = logging.getLogger(__name__)


async def seed_historical() -> None:
    for ws, meetings in HISTORICAL.items():
        existing = {m.title for m in list_sessions(ws)}
        for spec in meetings:
            if spec["title"] in existing:
                continue
            meta = SessionMeta(
                id=new_id("sess"), title=spec["title"], workspace_id=ws, created_by="seed",
                created_at=time.time() - spec["days_ago"] * 86400, status="ended", is_historical=True,
                consent_by="seed", consent_at=time.time(),
            )
            live = register(SessionSnapshot(meta=meta))
            for i, (speaker, text) in enumerate(spec["lines"]):
                await add_transcript(live, speaker, text, ts=10.0 + i * 15)
            live.pending_text.clear()
            await apply_fixture(live, Extraction.model_validate(spec["extract"]), ts=10.0)
            live.meta.duration_sec = 10.0 + len(spec["lines"]) * 15
            memory(ws).save()
            live.save()
            audit.record("seed", ws, "session.seed", meta.id)
            log.info("seeded historical meeting %s / %s", ws, spec["title"])


async def run_replay(live: LiveSession, use_ai: bool = False) -> None:
    live.replay_paused = False
    ai = use_ai and get_llm().available
    clock, ticks = 0.0, 0  # script seconds elapsed
    await live.broadcast({"type": "replay", "state": "started", "ai": ai})
    try:
        for step in DEMO_SCRIPT:
            while clock < step["t"]:
                await asyncio.sleep(0.1)
                if live.replay_paused:
                    continue
                clock += 0.1 * live.replay_speed
                ticks += 1
                if ticks % 5 == 0:
                    await live.broadcast({"type": "clock", "t": round(clock, 1)})
            ts = float(step["t"])
            if step.get("slide"):
                key = step["slide"]
                await add_frame(live, slide_svg(key), diff_ratio=0.42, ts=ts,
                                analysis=FrameAnalysis(caption=f"Slide: {slide_ocr(key).split('.')[0]}", ocr_text=slide_ocr(key)),
                                is_svg=True)
            await add_transcript(live, step["speaker"], step["text"], ts=ts)
            if ai:
                await maybe_extract(live, force=True)
            else:
                live.pending_text.clear()
                if step.get("extract"):
                    await apply_fixture(live, Extraction.model_validate(step["extract"]), ts=ts)
            live.meta.duration_sec = ts
        live.save()
        memory(live.meta.workspace_id).save()
        await live.broadcast({"type": "replay", "state": "done"})
    except asyncio.CancelledError:
        live.save()
        await live.broadcast({"type": "replay", "state": "stopped"})
        raise
