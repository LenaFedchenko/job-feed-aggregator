"""Agent state lives in a single encrypted file, data.enc.

The dashboard reads the same file. The scheme matches WebCrypto in the browser:
gzip(JSON) -> AES-256-GCM, key derived from a password with PBKDF2-SHA256.
"""

from __future__ import annotations

import base64
import gzip
import json
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC

ITERATIONS = 250_000


def _key(password: str, salt: bytes) -> bytes:
    kdf = PBKDF2HMAC(algorithm=hashes.SHA256(), length=32, salt=salt, iterations=ITERATIONS)
    return kdf.derive(password.encode())


def encrypt(obj: dict, password: str) -> str:
    salt, iv = os.urandom(16), os.urandom(12)
    plain = gzip.compress(json.dumps(obj, ensure_ascii=False).encode(), mtime=0)
    ct = AESGCM(_key(password, salt)).encrypt(iv, plain, None)
    b64 = lambda b: base64.b64encode(b).decode()
    return json.dumps({"v": 1, "iter": ITERATIONS, "salt": b64(salt), "iv": b64(iv), "data": b64(ct)})


def decrypt(blob: str, password: str) -> dict:
    d = json.loads(blob)
    raw = lambda k: base64.b64decode(d[k])
    key = _key(password, raw("salt"))
    plain = AESGCM(key).decrypt(raw("iv"), raw("data"), None)
    return json.loads(gzip.decompress(plain))


def now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


class State:
    def __init__(self, data: dict | None = None):
        data = data or {}
        self.jobs: list[dict] = data.get("jobs", [])
        self.seen: dict[str, str] = data.get("seen", {})  # id -> first seen at
        self.updated_at: str = data.get("updated_at", "")
        self.meta: dict = data.get("meta", {})  # bookkeeping, e.g. which feeds are already primed
        self.is_new = data == {}

    @classmethod
    def load(cls, path: Path, password: str) -> "State":
        if not path.exists() or path.stat().st_size == 0:
            return cls()
        return cls(decrypt(path.read_text(), password))

    def save(self, path: Path, password: str) -> None:
        self.updated_at = now_iso()
        data = {"updated_at": self.updated_at, "jobs": self.jobs, "seen": self.seen, "meta": self.meta}
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(encrypt(data, password))

    def prune(self, keep_days: int) -> None:
        cutoff = (datetime.now(timezone.utc) - timedelta(days=keep_days)).isoformat()
        seen_cutoff = (datetime.now(timezone.utc) - timedelta(days=keep_days * 2)).isoformat()
        self.jobs = [j for j in self.jobs if j.get("found", "") >= cutoff]
        self.seen = {k: v for k, v in self.seen.items() if v >= seen_cutoff}

    def dedup_keys(self) -> set[str]:
        return {j["dedup"] for j in self.jobs if j.get("dedup")}
