"""Authentication (scrypt + JWT in an httpOnly cookie), RBAC and login rate limiting."""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
import threading
import time
from dataclasses import dataclass
from typing import Callable

import jwt
from fastapi import Depends, HTTPException, Request, WebSocket, status

from ..config import get_settings

COOKIE = "kgb_session"

# Role -> permissions. Least privilege: viewers read, editors run sessions,
# reviewers audit redactions, admins delete and manage retention.
PERMISSIONS: dict[str, set[str]] = {
    "viewer": {"read", "ask", "export"},
    "editor": {"read", "ask", "export", "write", "stream"},
    "redaction_reviewer": {"read", "ask", "export", "review_redactions", "audit_read"},
    "admin": {"read", "ask", "export", "write", "stream", "review_redactions", "audit_read", "delete", "admin"},
}


@dataclass(frozen=True)
class User:
    username: str
    role: str
    workspace_id: str
    display_name: str

    def can(self, perm: str) -> bool:
        return perm in PERMISSIONS.get(self.role, set())


# --------------------------------------------------------------------------- password hashing
def hash_password(pw: str) -> str:
    salt = secrets.token_bytes(16)
    dk = hashlib.scrypt(pw.encode(), salt=salt, n=2**14, r=8, p=1, dklen=32)
    return "scrypt$" + base64.b64encode(salt).decode() + "$" + base64.b64encode(dk).decode()


def verify_password(pw: str, stored: str) -> bool:
    try:
        _, salt_b64, dk_b64 = stored.split("$")
        dk = hashlib.scrypt(pw.encode(), salt=base64.b64decode(salt_b64), n=2**14, r=8, p=1, dklen=32)
        return hmac.compare_digest(dk, base64.b64decode(dk_b64))
    except (ValueError, TypeError):
        return False


# --------------------------------------------------------------------------- user store
_SEED = [
    ("admin", "admin", "ws_default", "Avery (Admin)"),
    ("editor", "editor", "ws_default", "Sarah (Editor)"),
    ("viewer", "viewer", "ws_default", "Victor (Viewer)"),
    ("reviewer", "redaction_reviewer", "ws_default", "Rita (Redaction Reviewer)"),
    ("partner", "editor", "ws_partner", "Paula (Other workspace)"),
]
_users_lock = threading.Lock()


def _users_path():
    return get_settings().data_dir / "users.json"


def ensure_seed_users() -> None:
    p = _users_path()
    if p.exists():
        return
    pw = get_settings().seed_password
    users = {
        u: {"role": r, "workspace_id": ws, "display_name": dn, "password": hash_password(pw)}
        for u, r, ws, dn in _SEED
    }
    p.write_text(json.dumps(users, indent=2), encoding="utf-8")


def _load_users() -> dict:
    with _users_lock:
        ensure_seed_users()
        return json.loads(_users_path().read_text(encoding="utf-8"))


def authenticate(username: str, password: str) -> User | None:
    rec = _load_users().get(username)
    # Always run a hash to keep timing uniform for unknown users.
    stored = rec["password"] if rec else "scrypt$AAAAAAAAAAAAAAAAAAAAAA==$AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA="
    ok = verify_password(password, stored)
    if not rec or not ok:
        return None
    return User(username, rec["role"], rec["workspace_id"], rec["display_name"])


def get_user(username: str) -> User | None:
    rec = _load_users().get(username)
    return User(username, rec["role"], rec["workspace_id"], rec["display_name"]) if rec else None


# --------------------------------------------------------------------------- tokens
def issue_token(user: User) -> str:
    s = get_settings()
    now = int(time.time())
    return jwt.encode(
        {"sub": user.username, "ws": user.workspace_id, "role": user.role, "iat": now, "exp": now + s.jwt_ttl_minutes * 60},
        s.jwt_secret,
        algorithm="HS256",
    )


def _decode(token: str | None) -> User | None:
    if not token:
        return None
    try:
        claims = jwt.decode(token, get_settings().jwt_secret, algorithms=["HS256"])
    except jwt.PyJWTError:
        return None
    user = get_user(claims.get("sub", ""))
    # Role/workspace are re-read from the store so revocations take effect immediately.
    return user


def current_user(request: Request) -> User:
    user = _decode(request.cookies.get(COOKIE))
    if not user:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Not authenticated")
    return user


def require(perm: str) -> Callable[[User], User]:
    def dep(user: User = Depends(current_user)) -> User:
        if not user.can(perm):
            raise HTTPException(status.HTTP_403_FORBIDDEN, f"Role '{user.role}' lacks '{perm}' permission")
        return user

    return dep


def ws_user(ws: WebSocket) -> User | None:
    """Authenticate a WebSocket: valid cookie AND an allow-listed Origin (blocks cross-site WS hijacking)."""
    origin = ws.headers.get("origin")
    if origin not in get_settings().origins:
        return None
    return _decode(ws.cookies.get(COOKIE))


# --------------------------------------------------------------------------- rate limiting (single-process)
class RateLimiter:
    """Sliding-window limiter. In-memory: valid for the single-process deployment this app ships with.
    Use a shared store (e.g. Redis) before running more than one worker."""

    def __init__(self, max_hits: int, window_s: float):
        self.max_hits, self.window_s = max_hits, window_s
        self._hits: dict[str, list[float]] = {}
        self._lock = threading.Lock()

    def hit(self, key: str) -> bool:
        now = time.monotonic()
        with self._lock:
            hits = [t for t in self._hits.get(key, []) if now - t < self.window_s]
            allowed = len(hits) < self.max_hits
            if allowed:
                hits.append(now)
            self._hits[key] = hits
            return allowed

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()


login_limiter = RateLimiter(max_hits=10, window_s=15 * 60)
api_limiter = RateLimiter(max_hits=600, window_s=60)
