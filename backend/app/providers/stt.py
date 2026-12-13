"""Server-side speech-to-text via the Groq Whisper free tier.
(The zero-key path uses the browser's built-in Web Speech API and sends text instead.)"""
from __future__ import annotations

import logging

import httpx

from ..config import get_settings

log = logging.getLogger(__name__)


def stt_available() -> bool:
    return bool(get_settings().groq_api_key)


async def transcribe(audio: bytes, mime: str = "audio/webm") -> list[dict]:
    """Returns [{text, start, end}] segments relative to the chunk start. Empty list on failure."""
    s = get_settings()
    if not s.groq_api_key or len(audio) < 2000:
        return []
    ext = "ogg" if "ogg" in mime else "mp4" if "mp4" in mime else "webm"
    try:
        async with httpx.AsyncClient(timeout=s.llm_timeout_s) as c:
            r = await c.post(
                "https://api.groq.com/openai/v1/audio/transcriptions",
                headers={"Authorization": f"Bearer {s.groq_api_key}"},
                files={"file": (f"chunk.{ext}", audio, mime)},
                data={"model": s.groq_stt_model, "response_format": "verbose_json", "temperature": "0"},
            )
        r.raise_for_status()
        data = r.json()
    except (httpx.HTTPError, ValueError) as e:
        log.warning("STT failed: %s", e.__class__.__name__)
        return []
    segs = data.get("segments") or [{"text": data.get("text", ""), "start": 0, "end": 0}]
    out = []
    for seg in segs:
        text = (seg.get("text") or "").strip()
        # Whisper hallucinates these on silence.
        if text and text.lower().strip(" .!") not in {"thank you", "thanks for watching", "you", "bye"}:
            out.append({"text": text, "start": float(seg.get("start", 0)), "end": float(seg.get("end", 0))})
    return out
