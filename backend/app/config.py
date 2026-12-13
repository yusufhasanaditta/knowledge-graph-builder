"""Runtime configuration, loaded from environment / backend/.env (never hard-code secrets)."""
from __future__ import annotations

import base64
from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=BACKEND_DIR / ".env", env_file_encoding="utf-8", extra="ignore")

    env: str = "dev"
    data_dir: Path = BACKEND_DIR / "data"

    # --- Security -----------------------------------------------------------
    jwt_secret: str = Field(default="", description="HS256 signing secret (>= 32 chars)")
    jwt_ttl_minutes: int = 12 * 60
    data_encryption_key: str = Field(default="", description="base64 32-byte AES-256-GCM key")
    cookie_secure: bool = False  # set true behind HTTPS
    # "lax" when UI and API share a site (localhost). "none" when they are on different sites
    # (e.g. Vercel UI + Render API); requires COOKIE_SECURE=true. CSRF stays covered by the
    # X-Requested-With guard + explicit CORS origins.
    cookie_samesite: str = "lax"  # lax | strict | none
    allowed_origins: str = "http://localhost:3000,http://127.0.0.1:3000"
    # Seed passwords for demo accounts (admin/editor/viewer/reviewer). Change them.
    seed_password: str = "change-me-now"
    retention_days: int = 90
    redact_before_llm: bool = True

    # --- AI providers (all free tiers) ----------------------------------------
    llm_provider: str = "auto"  # auto | groq | gemini | offline
    groq_api_key: str = ""
    groq_text_model: str = "llama-3.3-70b-versatile"
    groq_vision_model: str = "meta-llama/llama-4-scout-17b-16e-instruct"
    groq_stt_model: str = "whisper-large-v3-turbo"
    gemini_api_key: str = ""
    gemini_model: str = "gemini-2.5-flash"
    llm_timeout_s: float = 30.0

    embeddings: str = "auto"  # auto | fastembed | hash

    # --- Pipeline tuning --------------------------------------------------------
    extraction_window_s: float = 8.0
    dedup_threshold: float = 0.86
    contradiction_top_k: int = 4

    @property
    def origins(self) -> list[str]:
        return [o.strip() for o in self.allowed_origins.split(",") if o.strip()]

    @property
    def aes_key(self) -> bytes:
        key = base64.b64decode(self.data_encryption_key) if self.data_encryption_key else b""
        if len(key) != 32:
            raise RuntimeError("DATA_ENCRYPTION_KEY must be a base64-encoded 32-byte key. Run: python -m app.setup")
        return key

    @property
    def resolved_llm(self) -> str:
        if self.llm_provider != "auto":
            return self.llm_provider
        if self.groq_api_key:
            return "groq"
        if self.gemini_api_key:
            return "gemini"
        return "offline"


@lru_cache
def get_settings() -> Settings:
    s = Settings()
    if len(s.jwt_secret) < 32:
        raise RuntimeError("JWT_SECRET missing or too short. Run: python -m app.setup")
    if s.cookie_samesite not in ("lax", "strict", "none"):
        raise RuntimeError("COOKIE_SAMESITE must be lax, strict or none")
    if s.cookie_samesite == "none" and not s.cookie_secure:
        raise RuntimeError("COOKIE_SAMESITE=none requires COOKIE_SECURE=true")
    s.data_dir.mkdir(parents=True, exist_ok=True)
    return s


def reset_settings_cache() -> None:
    get_settings.cache_clear()
