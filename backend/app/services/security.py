import base64
import hashlib
import hmac
import json
import os
import secrets
import time
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
from typing import Any

from fastapi import Request
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.config import DATA_DIR, settings

SECRET_KEY_PATH = DATA_DIR / ".secret_key"
PASSCODE_PATH = DATA_DIR / ".admin_passcode"
CENT = Decimal("0.01")


def to_money(value: float | int | Decimal | None) -> Decimal:
    if value is None:
        return Decimal("0.00")
    return Decimal(str(value)).quantize(CENT, rounding=ROUND_HALF_UP)


def to_float_money(value: float | int | Decimal | None) -> float:
    return float(to_money(value))


def acquire_write_lock(db: Session) -> None:
    """Serialize SQLite write transactions to prevent race conditions in stock reservation & budget checks."""
    bind = db.get_bind()
    if bind and bind.dialect.name == "sqlite" and not db.in_transaction():
        db.execute(text("BEGIN IMMEDIATE"))


def _get_or_create_secret_key() -> bytes:
    if settings.secret_key:
        return settings.secret_key.encode("utf-8")
    if SECRET_KEY_PATH.exists():
        raw = SECRET_KEY_PATH.read_bytes().strip()
        if len(raw) >= 32:
            return raw
    raw = secrets.token_hex(32).encode("utf-8")
    SECRET_KEY_PATH.write_bytes(raw)
    return raw


def get_or_create_admin_passcode() -> str:
    if settings.admin_passcode:
        return settings.admin_passcode
    if PASSCODE_PATH.exists():
        code = PASSCODE_PATH.read_text(encoding="utf-8").strip()
        if code:
            return code
    code = f"supply-{secrets.token_hex(4)}"
    PASSCODE_PATH.write_text(code, encoding="utf-8")
    return code


def encrypt_secret(plaintext: str) -> str:
    """Encrypt external API keys at rest using HMAC-authenticated SHA-256 CTR stream cipher."""
    if not plaintext:
        return ""
    master = hashlib.sha256(_get_or_create_secret_key()).digest()
    nonce = os.urandom(16)
    pt_bytes = plaintext.encode("utf-8")
    keystream = bytearray()
    counter = 0
    while len(keystream) < len(pt_bytes):
        block = hashlib.sha256(master + nonce + counter.to_bytes(4, "big")).digest()
        keystream.extend(block)
        counter += 1
    cipher = bytes(a ^ b for a, b in zip(pt_bytes, keystream[: len(pt_bytes)]))
    tag = hmac.new(master, nonce + cipher, hashlib.sha256).digest()[:16]
    blob = base64.urlsafe_b64encode(nonce + tag + cipher).decode("ascii")
    return f"enc:v1:{blob}"


def decrypt_secret(stored: str) -> str:
    if not stored:
        return ""
    if not stored.startswith("enc:v1:"):
        # Legacy plaintext read (will be re-encrypted on next save)
        return stored
    try:
        raw = base64.urlsafe_b64decode(stored[7:].encode("ascii"))
        nonce, tag, cipher = raw[:16], raw[16:32], raw[32:]
        master = hashlib.sha256(_get_or_create_secret_key()).digest()
        expected_tag = hmac.new(master, nonce + cipher, hashlib.sha256).digest()[:16]
        if not hmac.compare_digest(tag, expected_tag):
            return ""
        keystream = bytearray()
        counter = 0
        while len(keystream) < len(cipher):
            block = hashlib.sha256(master + nonce + counter.to_bytes(4, "big")).digest()
            keystream.extend(block)
            counter += 1
        return bytes(a ^ b for a, b in zip(cipher, keystream[: len(cipher)])).decode("utf-8")
    except Exception:
        return ""


def issue_auth_token(ttl_seconds: int = 86400 * 7) -> str:
    exp = int(time.time()) + ttl_seconds
    payload = base64.urlsafe_b64encode(json.dumps({"sub": "supplyos_admin", "exp": exp}).encode("utf-8")).decode("ascii")
    sig = hmac.new(_get_or_create_secret_key(), payload.encode("ascii"), hashlib.sha256).hexdigest()
    return f"{payload}.{sig}"


def verify_auth_token(token: str) -> bool:
    try:
        payload, sig = token.split(".", 1)
        expected = hmac.new(_get_or_create_secret_key(), payload.encode("ascii"), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(sig, expected):
            return False
        data = json.loads(base64.urlsafe_b64decode(payload.encode("ascii")).decode("utf-8"))
        return int(data.get("exp", 0)) > int(time.time())
    except Exception:
        return False


def is_remote_request(request: Request) -> bool:
    """
    Detect non-loopback or reverse-proxied (e.g., Cloudflare Tunnel) HTTP requests.
    Direct 127.0.0.1/localhost laptop sessions and Starlette TestClient bypass lock unless auth_required=True.
    """
    if settings.auth_required:
        return True
    fwd_headers = ("cf-connecting-ip", "x-forwarded-for", "x-forwarded-host", "x-real-ip")
    for h in fwd_headers:
        val = request.headers.get(h, "").strip().lower()
        if val and val not in ("127.0.0.1", "::1", "localhost"):
            return True
    host_hdr = request.headers.get("host", "").split(":")[0].strip().lower()
    if host_hdr and host_hdr not in ("127.0.0.1", "localhost", "testserver", "::1"):
        return True
    client_host = (request.client.host if request.client else "") or ""
    if client_host and client_host not in ("127.0.0.1", "::1", "testclient", "localhost"):
        return True
    return False
