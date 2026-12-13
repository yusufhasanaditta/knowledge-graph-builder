"""WebSocket /ws/sessions/{sid}: pushes graph diffs, transcript, alerts; accepts browser-STT text."""
from __future__ import annotations

import asyncio
import json
import logging

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from ..pipeline.engine import add_transcript, maybe_extract
from ..security.auth import ws_user
from ..store.sessions import get_live

log = logging.getLogger(__name__)
router = APIRouter()
MAX_MSG = 16_000


@router.websocket("/ws/sessions/{sid}")
async def session_ws(ws: WebSocket, sid: str):
    user = ws_user(ws)
    try:
        live = get_live(user.workspace_id, sid) if user else None
    except ValueError:
        live = None
    if not user or not live:
        await ws.close(code=4401 if not user else 4404)
        return
    await ws.accept()
    live.subscribers.add(ws)
    await ws.send_json({"type": "snapshot", "snapshot": live.snap.model_dump()})

    async def ticker():
        # Flush the fast-path window even when speech pauses.
        while True:
            await asyncio.sleep(2)
            try:
                await maybe_extract(live)
            except Exception:  # never kill the socket because of one bad extraction
                log.exception("extraction failed")

    tick = asyncio.create_task(ticker())
    try:
        while True:
            raw = await ws.receive_text()
            if len(raw) > MAX_MSG:
                await ws.send_json({"type": "error", "message": "message too large"})
                continue
            try:
                msg = json.loads(raw)
            except json.JSONDecodeError:
                continue
            kind = msg.get("type")
            if kind == "ping":
                await ws.send_json({"type": "pong", "client_ts": msg.get("ts")})
            elif kind == "transcript":
                if not user.can("stream") or live.meta.status != "live":
                    await ws.send_json({"type": "error", "message": "not allowed to stream to this session"})
                    continue
                ts = msg.get("ts")
                await add_transcript(
                    live, str(msg.get("speaker") or "Speaker 0")[:40], str(msg.get("text") or ""),
                    ts=float(ts) if isinstance(ts, (int, float)) else None,
                )
                await maybe_extract(live)
            elif kind == "flush" and user.can("stream"):
                await maybe_extract(live, force=True)
    except WebSocketDisconnect:
        pass
    finally:
        tick.cancel()
        live.subscribers.discard(ws)
