"""AES-256-GCM encryption at rest for transcripts, graphs, thumbnails and embeddings."""
from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from ..config import get_settings

MAGIC = b"KGB1"  # file format marker + version


def _aead() -> AESGCM:
    return AESGCM(get_settings().aes_key)


def encrypt(data: bytes, aad: bytes = b"") -> bytes:
    nonce = os.urandom(12)
    return MAGIC + nonce + _aead().encrypt(nonce, data, aad or None)


def decrypt(blob: bytes, aad: bytes = b"") -> bytes:
    if not blob.startswith(MAGIC):
        raise ValueError("not an encrypted KGB blob")
    nonce, ct = blob[4:16], blob[16:]
    return _aead().decrypt(nonce, ct, aad or None)


def write_encrypted(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_bytes(encrypt(data, aad=path.name.encode()))
    tmp.replace(path)  # atomic on same volume


def read_encrypted(path: Path) -> bytes:
    return decrypt(path.read_bytes(), aad=path.name.encode())


def write_json(path: Path, obj: Any) -> None:
    write_encrypted(path, json.dumps(obj, ensure_ascii=False).encode())


def read_json(path: Path, default: Any = None) -> Any:
    if not path.exists():
        return default
    return json.loads(read_encrypted(path))
