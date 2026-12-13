# Live Knowledge Graph Builder

Turns live meetings and lectures into an interactive concept graph **while people talk**. It extracts
concepts, decisions, systems, open questions and dated claims; links them with directed relationships;
captures action items with owners and deadlines; and flags **contradictions with earlier meetings**.

Everything runs **free**: with no API keys it works fully offline (browser speech recognition, a rule-based
extractor, local embeddings and a deterministic demo). Add a free Groq or Gemini key for better quality.

## Quick start (Windows)

```powershell
powershell -ExecutionPolicy Bypass -File start.ps1
```

The script installs everything on first run, creates `backend/.env` with random secrets, starts both servers and
opens http://localhost:3000. Sign in as `editor` (or `admin`, `viewer`, `reviewer`, `partner`) with the password
it prints (`SEED_PASSWORD` in `backend/.env`).

**Try the demo:** Sessions → **Run demo** → confirm consent → **Play demo**. A scripted architecture meeting
replays with slides. Within about a minute it raises two conflicts with seeded history: a HIGH one (launch Oct 15
vs. "frozen until Nov 1") and a MEDIUM one (1000 rpm vs. 500 rpm).

### Manual start

```powershell
cd backend
python -m venv .venv; .\.venv\Scripts\pip install -r requirements.txt -r requirements-embeddings.txt
.\.venv\Scripts\python -m app.setup                 # creates .env with secrets
.\.venv\Scripts\python -m uvicorn app.main:app --port 8000

cd ..\frontend
npm install; npm run build; npm run start           # or: npm run dev
```

## Deploy (free): Vercel UI + Render API

The frontend runs on Vercel. The FastAPI backend needs WebSockets and a disk, so it runs on Render.

1. **Backend:** Render dashboard → New → Blueprint → pick this repo. `render.yaml` sets everything; you only
   choose `SEED_PASSWORD` (and optional AI keys). Note the service URL, e.g. `https://kgb-api.onrender.com`.
2. **Frontend:** in the Vercel project (root directory `frontend`) set
   `NEXT_PUBLIC_API_URL=https://<your-render-service>.onrender.com` and redeploy.
3. If your Vercel domain differs, update `ALLOWED_ORIGINS` on Render to match it exactly.

Free-tier limits: Render sleeps after ~15 min idle (first request wakes it in about a minute) and its disk is
not persistent, so sessions vanish on restart. Login uses a `SameSite=None; Secure` cookie across the two sites:
Chrome, Edge and Firefox accept it; Safari blocks third-party cookies by default.

## Free AI upgrades (optional)

| Key in `backend/.env` | Get it (free, no card) | Unlocks |
|---|---|---|
| `GROQ_API_KEY` | https://console.groq.com/keys | Whisper speech-to-text, Llama graph extraction, slide/whiteboard reading, written Q&A answers, AI summaries, AI contradiction checks |
| `GEMINI_API_KEY` | https://aistudio.google.com/apikey | Alternative LLM + vision provider |

Restart the backend after adding a key. Free tiers have rate limits; on a limit the app backs off and falls back
to offline logic, so the live session never stops.

## Features

**Blueprint features**
- Live audio: browser speech recognition (free) or Groq Whisper chunks, a speaker selector, and session timestamps on every line
- Change-gated screen capture: an offscreen canvas diff uploads only when more than 10% of pixels change; slides and whiteboards are read by a vision model
- Dual-path pipeline: fast path for transcript → extraction → incremental graph diffs over WebSocket; slow path for frames → vision
- Node deduplication: normalised labels, aliases and embedding similarity; mentions are counted rather than duplicated
- Cross-session contradiction detector: top-k retrieval of prior decisions in the same workspace, then a verification pass
- Action items with owner, deadline and status (open, completed, dismissed); export to Markdown, PDF, JSON and CSV (imports into Jira, Trello, Linear)
- Deterministic Replay/Demo mode at 1x, 2x or 4x with zero network
- Command-center UI: graph canvas, conflicts/actions/transcript rail, inspector with provenance (speaker, timestamp, captured screen), auto-layout (LR/TB), search, and filters by type and speaker

**Extra features**
- **Ask-the-meeting Q&A**: ask about this meeting or all meetings; answers cite clickable moments
- **Timeline scrubber**: replay how the graph grew, with markers for decisions and conflicts
- **Auto minutes**: summary, decisions, actions, conflicts and open questions as a page, Markdown or PDF
- **Cross-session global graph**: every meeting merged into one map, with a "how it evolved" history per topic
- **Governance console**: tamper-evident audit log, redaction review, pipeline metrics, retention control

## Security & privacy

See [docs/SECURITY.md](docs/SECURITY.md). In brief: the host must confirm consent before recording; a REC
indicator shows whenever capture is on; PII and secrets are redacted **before** storage, indexing and any AI call;
AES-256-GCM encryption at rest; httpOnly-cookie JWT; RBAC (viewer, editor, redaction reviewer, admin); tenant
isolation; a hash-chained audit log; retention TTL with hard delete; and prompt-injection guards that treat all
captured content as data.

## Tests

```powershell
cd backend; .\.venv\Scripts\python -m pytest      # 33 tests: security, pipeline, API, RBAC, isolation, exports
cd frontend; npx eslint src; npm run build
```

## Layout

```
backend/app
  api/         REST routes + WebSocket stream
  pipeline/    extract (LLM/offline) · merge (dedup + diffs) · contradiction · engine (fast/slow paths) · insights (Q&A, minutes, global graph)
  providers/   free LLM (Groq/Gemini), Groq Whisper STT, local embeddings
  security/    auth/RBAC · AES-GCM crypto · redaction · audit chain
  store/       encrypted session snapshots · per-workspace vector memory
  demo/        seeded history + replay script
frontend/src
  app/         routes: / · /session/[id] · /session/[id]/summary · /global · /governance
  components/  graph canvas, session command center, panels
  lib/         types (mirror of backend schemas), API client, resilient socket, store, capture
```
