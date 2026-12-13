"""FastAPI entry point:  uvicorn app.main:app --reload --port 8000"""
from __future__ import annotations

import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from .api import routes, ws
from .config import get_settings
from .demo.replay import seed_historical
from .security.auth import api_limiter, ensure_seed_users

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("kgb")


async def _retention_loop():
    while True:
        try:
            purged = await asyncio.to_thread(routes.purge_expired)
            if purged:
                log.info("retention purged %d session(s)", len(purged))
        except Exception:
            log.exception("retention job failed")
        await asyncio.sleep(6 * 3600)


@asynccontextmanager
async def lifespan(app: FastAPI):
    s = get_settings()
    _ = s.aes_key  # fail fast on a bad key
    ensure_seed_users()
    await seed_historical()
    job = asyncio.create_task(_retention_loop())
    log.info("LLM provider: %s", s.resolved_llm)
    yield
    job.cancel()


app = FastAPI(title="Live Knowledge Graph Builder", version="1.0.0", lifespan=lifespan,
              docs_url="/api/docs", openapi_url="/api/openapi.json", redoc_url=None)

app.add_middleware(
    CORSMiddleware,
    allow_origins=get_settings().origins,  # explicit list, never "*" with credentials
    allow_credentials=True,
    allow_methods=["GET", "POST", "PATCH", "DELETE"],
    allow_headers=["Content-Type", "X-Requested-With"],
)


@app.middleware("http")
async def guard(request: Request, call_next):
    # CSRF: state-changing requests must carry a custom header (forces a CORS preflight)
    if request.method in ("POST", "PATCH", "DELETE") and request.url.path.startswith("/api/") \
            and request.headers.get("x-requested-with") != "kgb":
        return JSONResponse({"detail": "Missing X-Requested-With header"}, status_code=403)
    ip = request.client.host if request.client else "?"
    if request.url.path.startswith("/api/") and not api_limiter.hit(ip):
        return JSONResponse({"detail": "Rate limit exceeded"}, status_code=429)
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "no-referrer")
    response.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
    if not request.url.path.startswith("/api/docs"):
        response.headers.setdefault("Content-Security-Policy", "default-src 'none'; frame-ancestors 'none'")
    if get_settings().cookie_secure:
        response.headers.setdefault("Strict-Transport-Security", "max-age=63072000; includeSubDomains")
    return response


@app.exception_handler(Exception)
async def unhandled(request: Request, exc: Exception):
    log.exception("unhandled error on %s", request.url.path)  # details stay in server logs
    return JSONResponse({"detail": "Internal server error"}, status_code=500)


@app.get("/healthz")
def healthz():
    return {"ok": True}


app.include_router(routes.router)
app.include_router(ws.router)
