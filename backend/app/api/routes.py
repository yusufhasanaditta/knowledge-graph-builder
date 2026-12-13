"""REST API. Every route: authenticated, permission-checked, workspace-scoped."""
from __future__ import annotations

import asyncio
import time
from typing import Literal

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, Response, UploadFile
from pydantic import BaseModel, Field

from ..config import get_settings
from ..demo.data import DEMO_TITLE, SPEAKERS
from ..demo.replay import run_replay
from ..pipeline import insights
from ..pipeline.engine import add_frame, add_transcript, maybe_extract
from ..providers.embeddings import get_embedder
from ..providers.llm import Stats, get_llm
from ..providers.stt import stt_available, transcribe
from ..schemas import AskIn, LoginIn, SessionCreate, SessionMeta, SessionSnapshot, SpeakerPatch, StatusPatch
from ..security import audit
from ..security.auth import (
    COOKIE, User, authenticate, current_user, issue_token, login_limiter, require,
)
from ..store.memory import memory
from ..store.sessions import LiveSession, get_live, hard_delete, list_sessions, load_frame, new_id, register

router = APIRouter(prefix="/api")

MAX_FRAME_BYTES = 3 * 1024 * 1024
MAX_AUDIO_BYTES = 6 * 1024 * 1024


def _live(user: User, sid: str) -> LiveSession:
    try:
        live = get_live(user.workspace_id, sid)
    except ValueError:
        live = None
    if not live:  # same 404 for "missing" and "other tenant" - no existence oracle
        raise HTTPException(404, "Session not found")
    return live


# =========================================================================== auth
@router.post("/auth/login")
def login(body: LoginIn, request: Request, response: Response):
    ip = request.client.host if request.client else "?"
    if not login_limiter.hit(f"{ip}:{body.username.lower()}"):
        raise HTTPException(429, "Too many login attempts. Try again in 15 minutes.")
    user = authenticate(body.username, body.password)
    if not user:
        audit.record(body.username[:64], "-", "auth.login_failed", ip=ip)
        raise HTTPException(401, "Invalid username or password")
    s = get_settings()
    response.set_cookie(
        COOKIE, issue_token(user), httponly=True, secure=s.cookie_secure, samesite=s.cookie_samesite,
        max_age=s.jwt_ttl_minutes * 60, path="/",
    )
    audit.record(user.username, user.workspace_id, "auth.login", ip=ip)
    return {"username": user.username, "role": user.role, "workspace_id": user.workspace_id, "display_name": user.display_name}


@router.post("/auth/logout")
def logout(response: Response):
    s = get_settings()
    response.delete_cookie(COOKIE, path="/", secure=s.cookie_secure, httponly=True, samesite=s.cookie_samesite)
    return {"ok": True}


@router.get("/auth/me")
def me(user: User = Depends(current_user)):
    from ..security.auth import PERMISSIONS

    return {"username": user.username, "role": user.role, "workspace_id": user.workspace_id,
            "display_name": user.display_name, "permissions": sorted(PERMISSIONS[user.role])}


@router.get("/config")
def config(user: User = Depends(require("read"))):
    llm = get_llm()
    return {
        "llm_provider": llm.provider,
        "llm_available": llm.available,
        "server_stt": stt_available(),
        "embedder": get_embedder().name,
        "retention_days": get_settings().retention_days,
    }


# =========================================================================== sessions
@router.get("/sessions", response_model=list[SessionMeta])
def sessions(user: User = Depends(require("read"))):
    return list_sessions(user.workspace_id)


def _create(user: User, title: str, kind: str, consent: bool, speakers: dict | None = None) -> LiveSession:
    if not consent:
        raise HTTPException(400, "Recording requires explicit consent from the host on behalf of all participants.")
    meta = SessionMeta(
        id=new_id("sess"), title=title, kind=kind, workspace_id=user.workspace_id, created_by=user.username,  # type: ignore[arg-type]
        created_at=time.time(), consent_by=user.username, consent_at=time.time(), speaker_names=speakers or {},
    )
    live = register(SessionSnapshot(meta=meta))
    audit.record(user.username, user.workspace_id, "session.create", meta.id, consent=True, kind=kind)
    return live


@router.post("/sessions", response_model=SessionMeta)
def create_session(body: SessionCreate, user: User = Depends(require("write"))):
    return _create(user, body.title, body.kind, body.consent_confirmed).meta


class DemoIn(BaseModel):
    consent_confirmed: bool = False
    speed: float = Field(default=2.0, ge=0.5, le=8)
    use_ai: bool = False


@router.post("/demo", response_model=SessionMeta)
async def start_demo(body: DemoIn, user: User = Depends(require("stream"))):
    live = _create(user, DEMO_TITLE, "meeting", body.consent_confirmed, dict(SPEAKERS))
    live.meta.is_demo = True
    live.save()
    live.replay_speed = body.speed
    live.replay_use_ai = body.use_ai
    return live.meta


class ReplayControl(BaseModel):
    action: Literal["start", "pause", "resume", "stop", "speed"]
    speed: float | None = Field(default=None, ge=0.5, le=8)
    use_ai: bool | None = None


@router.post("/sessions/{sid}/replay")
async def replay(sid: str, body: ReplayControl, user: User = Depends(require("stream"))):
    live = _live(user, sid)
    if body.speed:
        live.replay_speed = body.speed
    if body.action == "start":
        if live.replay_task and not live.replay_task.done():
            return {"state": "running"}
        if live.snap.transcript:
            raise HTTPException(409, "Replay only runs on a fresh session.")
        use_ai = body.use_ai if body.use_ai is not None else live.replay_use_ai
        live.replay_task = asyncio.create_task(run_replay(live, use_ai=use_ai))
    elif body.action == "pause":
        live.replay_paused = True
    elif body.action == "resume":
        live.replay_paused = False
    elif body.action == "stop" and live.replay_task:
        live.replay_task.cancel()
    return {"state": body.action, "speed": live.replay_speed}


@router.get("/sessions/{sid}", response_model=SessionSnapshot)
def get_session(sid: str, user: User = Depends(require("read"))):
    return _live(user, sid).snap


@router.patch("/sessions/{sid}/speakers", response_model=SessionMeta)
def set_speakers(sid: str, body: SpeakerPatch, user: User = Depends(require("write"))):
    live = _live(user, sid)
    clean = {k[:40]: v[:40] for k, v in body.speaker_names.items() if k.strip() and v.strip()}
    live.meta.speaker_names.update(clean)
    for line in live.snap.transcript:
        line.speaker = clean.get(line.speaker, line.speaker)
    for a in live.snap.action_items:
        a.owner = clean.get(a.owner, a.owner)
    live.save()
    return live.meta


@router.post("/sessions/{sid}/end", response_model=SessionMeta)
async def end_session(sid: str, user: User = Depends(require("write"))):
    live = _live(user, sid)
    if live.replay_task and not live.replay_task.done():
        live.replay_task.cancel()
    await maybe_extract(live, force=True)
    live.meta.status = "ended"
    live.meta.summary = await insights.summarize(live.snap)
    live.save()
    memory(live.meta.workspace_id).save()
    await live.broadcast({"type": "session", "meta": live.meta.model_dump()})
    audit.record(user.username, user.workspace_id, "session.end", sid)
    return live.meta


@router.delete("/sessions/{sid}")
def delete_session(sid: str, user: User = Depends(require("delete"))):
    live = _live(user, sid)
    if live.replay_task and not live.replay_task.done():
        live.replay_task.cancel()
    removed = memory(user.workspace_id).delete_session(sid)
    ok = hard_delete(user.workspace_id, sid)
    audit.record(user.username, user.workspace_id, "session.hard_delete", sid, vectors_removed=removed, files_removed=ok)
    return {"deleted": ok, "vectors_removed": removed}


# =========================================================================== capture (fast/slow paths)
def _is_image(data: bytes) -> bool:
    return data.startswith(b"\xff\xd8\xff") or data.startswith(b"\x89PNG\r\n\x1a\n")


@router.post("/sessions/{sid}/frames")
async def upload_frame(
    sid: str,
    file: UploadFile = File(...),
    diff_ratio: float = Form(1.0),
    user: User = Depends(require("stream")),
):
    live = _live(user, sid)
    data = await file.read(MAX_FRAME_BYTES + 1)
    if len(data) > MAX_FRAME_BYTES:
        raise HTTPException(413, "Frame too large (max 3 MB)")
    if not _is_image(data):  # magic bytes, not the client's content-type
        raise HTTPException(415, "Only JPEG or PNG frames are accepted")
    frame = await add_frame(live, data, max(0.0, min(1.0, diff_ratio)))
    return frame.model_dump()


@router.get("/sessions/{sid}/frames/{fid}")
def get_frame(sid: str, fid: str, user: User = Depends(require("read"))):
    live = _live(user, sid)
    try:
        data = load_frame(live.meta.workspace_id, sid, fid)
    except ValueError:
        data = None
    if not data:
        raise HTTPException(404, "Frame not found")
    if data.startswith(b"\x89PNG"):
        media = "image/png"
    elif data.startswith(b"\xff\xd8"):
        media = "image/jpeg"
    else:
        media = "image/svg+xml"  # server-generated demo slides only (uploads are JPEG/PNG-checked)
    return Response(data, media_type=media, headers={
        "Cache-Control": "private, max-age=3600",
        "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; sandbox",
    })


@router.post("/sessions/{sid}/audio")
async def upload_audio(
    sid: str,
    file: UploadFile = File(...),
    offset_sec: float = Form(0.0),
    speaker: str = Form("Speaker 0"),
    user: User = Depends(require("stream")),
):
    live = _live(user, sid)
    if not stt_available():
        raise HTTPException(503, "Server speech-to-text needs a free GROQ_API_KEY; use browser speech instead.")
    data = await file.read(MAX_AUDIO_BYTES + 1)
    if len(data) > MAX_AUDIO_BYTES:
        raise HTTPException(413, "Audio chunk too large")
    mime = (file.content_type or "audio/webm").split(";")[0]
    if mime not in {"audio/webm", "audio/ogg", "audio/mp4", "audio/mpeg", "audio/wav", "video/webm"}:
        raise HTTPException(415, "Unsupported audio type")
    segs = await transcribe(data, mime)
    lines = []
    for seg in segs:
        line = await add_transcript(live, speaker[:40], seg["text"], ts=round(offset_sec + seg["start"], 1))
        if line:
            lines.append(line.id)
    await maybe_extract(live)
    return {"lines": len(lines)}


# =========================================================================== action items / contradictions
@router.patch("/sessions/{sid}/actions/{aid}")
async def patch_action(sid: str, aid: str, body: StatusPatch, user: User = Depends(require("write"))):
    if body.status not in ("open", "completed", "dismissed"):
        raise HTTPException(422, "status must be open|completed|dismissed")
    live = _live(user, sid)
    item = next((a for a in live.snap.action_items if a.id == aid), None)
    if not item:
        raise HTTPException(404, "Action item not found")
    item.status = body.status  # type: ignore[assignment]
    live.save()
    await live.broadcast({"type": "action_update", "item": item.model_dump()})
    return item


@router.patch("/sessions/{sid}/contradictions/{cid}")
async def patch_contradiction(sid: str, cid: str, body: StatusPatch, user: User = Depends(require("write"))):
    if body.status not in ("unresolved", "resolved", "dismissed"):
        raise HTTPException(422, "status must be unresolved|resolved|dismissed")
    live = _live(user, sid)
    c = next((c for c in live.snap.contradictions if c.id == cid), None)
    if not c:
        raise HTTPException(404, "Contradiction not found")
    c.status = body.status  # type: ignore[assignment]
    if c.conflicting_node_id:
        still = any(x.conflicting_node_id == c.conflicting_node_id and x.status == "unresolved" for x in live.snap.contradictions)
        node = live.node(c.conflicting_node_id)
        if node:
            node.has_conflict = still
            await live.broadcast({"type": "graph_diff", "diff": {"session_id": sid, "timestamp_sec": node.timestamp_sec,
                                  "added_nodes": [], "updated_nodes": [node.model_dump()], "added_edges": [],
                                  "action_items": [], "contradictions": []}})
    live.save()
    audit.record(user.username, user.workspace_id, "contradiction." + body.status, cid, session=sid)
    await live.broadcast({"type": "contradiction_update", "item": c.model_dump()})
    return c


# =========================================================================== export / summary
@router.get("/sessions/{sid}/export")
async def export(sid: str, format: Literal["json", "md", "pdf", "csv"] = "md", user: User = Depends(require("export"))):
    live = _live(user, sid)
    snap = live.snap
    audit.record(user.username, user.workspace_id, "session.export", sid, format=format)
    safe = "".join(c if c.isalnum() else "_" for c in snap.meta.title)[:60] or "session"
    if format == "json":
        return Response(snap.model_dump_json(indent=2), media_type="application/json",
                        headers={"Content-Disposition": f'attachment; filename="{safe}.json"'})
    if format == "csv":
        return Response(insights.actions_csv(snap), media_type="text/csv",
                        headers={"Content-Disposition": f'attachment; filename="{safe}_actions.csv"'})
    summary = snap.meta.summary or await insights.summarize(snap)
    if format == "pdf":
        return Response(insights.minutes_pdf(snap, summary), media_type="application/pdf",
                        headers={"Content-Disposition": f'attachment; filename="{safe}_minutes.pdf"'})
    return Response(insights.minutes_markdown(snap, summary), media_type="text/markdown; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="{safe}_minutes.md"'})


@router.get("/sessions/{sid}/summary")
async def summary(sid: str, user: User = Depends(require("read"))):
    live = _live(user, sid)
    text = live.meta.summary or await insights.summarize(live.snap)
    return {"summary": text, "markdown": insights.minutes_markdown(live.snap, text)}


# =========================================================================== Q&A / global graph
@router.post("/ask")
async def ask(body: AskIn, user: User = Depends(require("ask"))):
    if body.session_id:
        _live(user, body.session_id)  # authorisation check
    return await insights.ask(user.workspace_id, body.question, body.session_id)


@router.get("/global-graph")
def global_graph(user: User = Depends(require("read"))):
    return insights.global_graph(user.workspace_id)


# =========================================================================== governance
@router.get("/audit")
def audit_log(user: User = Depends(require("audit_read"))):
    ok, n = audit.verify()
    return {"chain_valid": ok, "entries_checked": n, "entries": audit.read(user.workspace_id)}


@router.get("/redactions")
def redactions(user: User = Depends(require("review_redactions"))):
    out = []
    for m in list_sessions(user.workspace_id):
        live = get_live(user.workspace_id, m.id)
        if not live:
            continue
        hits = [l for l in live.snap.transcript if l.redactions]
        if hits:
            out.append({"session_id": m.id, "title": m.title, "lines": [l.model_dump() for l in hits]})
    return out


@router.get("/metrics")
def metrics(user: User = Depends(require("read"))):
    sessions_out = []
    for m in list_sessions(user.workspace_id)[:20]:
        live = get_live(user.workspace_id, m.id)
        if not live or m.is_historical:
            continue
        lat = live.metrics["audio_to_node_ms"]
        total_mentions = sum(n.mentions for n in live.snap.nodes) or 1
        sessions_out.append({
            "session_id": m.id, "title": m.title, "nodes": len(live.snap.nodes), "edges": len(live.snap.edges),
            "merges": live.metrics["merges"],
            "duplicate_merge_rate": round(live.metrics["merges"] / total_mentions, 3),
            "p50_audio_to_node_ms": sorted(lat)[len(lat) // 2] if lat else None,
            "frames_received": live.metrics["frames_received"],
            "contradictions": len(live.snap.contradictions),
        })
    return {"llm": Stats.snapshot(), "sessions": sessions_out}


def purge_expired(actor: str = "retention") -> list[str]:
    from ..security.auth import _load_users

    cutoff = time.time() - get_settings().retention_days * 86400
    purged = []
    workspaces = {u["workspace_id"] for u in _load_users().values()}
    for ws in workspaces:
        for m in list_sessions(ws):
            if m.created_at < cutoff and not m.is_historical:
                memory(ws).delete_session(m.id)
                if hard_delete(ws, m.id):
                    purged.append(m.id)
                    audit.record(actor, ws, "session.retention_purge", m.id)
    return purged


@router.post("/admin/retention/run")
def run_retention(user: User = Depends(require("admin"))):
    return {"purged": purge_expired(user.username)}
