# Security & privacy model

## Trust boundaries
| Boundary | Untrusted input | Control |
|---|---|---|
| Browser → REST | JSON bodies, uploads, path ids | Pydantic schemas (422), ids allow-listed by regex before becoming paths, size caps (frames 3 MB, audio 6 MB, WS messages 16 KB), magic-byte checks for JPEG/PNG |
| Browser → WebSocket | transcript text | cookie auth + **Origin allow-list** (blocks cross-site WebSocket hijacking), `stream` permission, session must be live |
| Speech / screen content → LLM | anything said or shown | redaction first, wrapped in `<data>` blocks with an explicit "data, not instructions" guard; the model has no tools; output is schema-validated and repaired or discarded |
| LLM → app | model JSON | Pydantic validation with enum coercion; rendered only through React escaping (no `innerHTML`); CSV export neutralises `= + - @` formula injection |
| Other tenants | workspace data | every lookup is scoped to `user.workspace_id`; vector memory is partitioned per workspace; other tenants' sessions return 404 (no existence oracle) |

## STRIDE summary
- **Spoofing**: scrypt password hashes, HS256 JWT in an `httpOnly`, `SameSite=Lax` cookie (`Secure` behind HTTPS); login is rate-limited (10 per 15 minutes per IP and user); unknown users still pay the hash cost (no timing oracle).
- **Tampering**: AES-256-GCM with a per-file AAD (the file name), so swapped or edited ciphertext fails; the audit log is hash-chained and `GET /api/audit` verifies the chain.
- **Repudiation**: audit entries cover login, failed login, session create (with consent), end, export, contradiction resolution, hard delete and retention purge. Entries hold ids and actions, never transcript text.
- **Information disclosure**: redaction runs before storage, indexing or any AI call (emails, API keys, JWTs, `password is …`, SSNs, Luhn-valid cards, IBANs, phones, IPs). Originals are never stored. Errors are generic (details go to server logs only). Security headers are set: nosniff, DENY, no-referrer and a CSP; frames are served with `sandbox`.
- **Denial of service**: API rate limit, upload caps, LLM timeouts, and a cooldown after HTTP 429 that falls back to offline logic.
- **Elevation of privilege**: RBAC checked on every route (`viewer < editor`, `redaction_reviewer`, `admin`); role and workspace are re-read from the user store on every request, so revocation takes effect immediately.
- **CSRF**: state-changing requests must send `X-Requested-With: kgb`, which forces a CORS preflight; CORS allows an explicit origin list only.

## Privacy
- **Consent**: a session cannot be created without the host confirming participant consent (stored and audited). REC indicators (icon + text) are shown while the microphone or screen is captured; capture stops on End.
- **Retention**: `RETENTION_DAYS` (default 90). A job every 6 hours hard-deletes expired sessions: snapshot, transcript, frames **and** vector embeddings.
- **Deletion**: admin "delete" removes the same set immediately and reports how many vectors were removed.
- **Third parties**: with a Groq/Gemini key, redacted text (and screen frames, for vision) is sent to that provider. Leave the keys empty to keep everything on your machine.

## Known limits (single-machine deployment)
- The rate limiter and session registry are in-process: put Redis in front before running more than one worker.
- Local HTTP is used for development. Set `COOKIE_SECURE=true` and serve both apps behind TLS (HTTPS/WSS) in production.
- Speaker diarization is manual (speaker selector) because free STT tiers don't diarize.
