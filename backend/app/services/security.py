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
