# Architecture

```
Browser (Next.js 16 / React Flow)
  ├─ mic → Web Speech API (free) ──────────── WS /ws/sessions/{id}  {type:"transcript"}
  │      └ or MediaRecorder 6 s WebM ───────── POST /api/sessions/{id}/audio → Groq Whisper
  ├─ screen → offscreen 64×36 diff (≥10%) ──── POST /api/sessions/{id}/frames (JPEG)
  └─ ◀── graph_diff · transcript · frame · action/contradiction updates (WS)

FastAPI
  FAST PATH  add_transcript → redact → store + index → every 8 s window: extract (LLM | offline rules)
             → merge (normalise · alias · embedding dedup) → GraphDiff
  SLOW PATH  add_frame → encrypt + store → vision extraction (LLM) → OCR line + nodes → GraphDiff
  BOTH       contradiction check (top-k prior decisions, same workspace) → index → save → broadcast
  STORAGE    per-session AES-GCM snapshot (NetworkX graph in memory) · per-workspace numpy vector index
```

## Key decisions
| Decision | Why |
|---|---|
| NetworkX + numpy vector index instead of Neo4j/Qdrant | No Docker needed; easy to encrypt at rest; exact hard delete; enough for thousands of meetings. Swap behind `store/` if needed. |
| Labels, not ids, in the LLM contract | Models can't know ids; the merge step resolves labels → ids with dedup, which also prevents hallucinated references. |
| Offline extractor + deterministic fixtures | The app works with zero keys; the demo can't fail on stage; tests are deterministic. |
| Diffs, not full graphs, over WS | Bandwidth stays O(change); the client upserts by id. |
| Heuristic + LLM contradiction verification | The heuristic (dates, units, polarity, shared subject) is conservative and free; with a key, the LLM judges the subtler cases. |
| httpOnly cookie auth across ports | localhost:3000 and :8000 are the same site, so the cookie flows; no token in JS-readable storage. |

## Data contracts
`backend/app/schemas.py` ↔ `frontend/src/lib/types.ts` (kept 1:1). The blueprint's JSON example maps directly:
`nodes / edges / action_items / contradictions`, plus `transcript`, `frames` and `meta`.

## Benchmarks surfaced (Governance → Pipeline metrics)
Audio-to-node latency (p50), merge (duplicate) rate, frames received, contradictions, LLM calls, failures, repairs and latency.
