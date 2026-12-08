"""Password hashing (bcrypt) and JWT helpers."""
from __future__ import annotations

import threading
import time
import uuid
from datetime import datetime, timedelta, timezone

import bcrypt
import jwt

from .config import get_settings

ALGORITHM = "HS256"
_revoked: dict[str, float] = {}
_lock = threading.Lock()


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8")[:72], bcrypt.gensalt()).decode("utf-8")


def verify_password(password: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode("utf-8")[:72], hashed.encode("utf-8"))
    except ValueError:
        return False


def create_access_token(user_id: int, role: str) -> tuple[str, int]:
    s = get_settings()
    expires = datetime.now(timezone.utc) + timedelta(minutes=s.ACCESS_TOKEN_EXPIRE_MINUTES)
    payload = {"sub": str(user_id), "role": role, "jti": uuid.uuid4().hex, "exp": expires}
    return jwt.encode(payload, s.SECRET_KEY, algorithm=ALGORITHM), s.ACCESS_TOKEN_EXPIRE_MINUTES * 60


def decode_token(token: str) -> dict:
    """Decode and validate a token. Raises jwt.PyJWTError on any problem."""
    payload = jwt.decode(token, get_settings().SECRET_KEY, algorithms=[ALGORITHM])
    with _lock:
        if payload.get("jti") in _revoked:
            raise jwt.InvalidTokenError("token revoked")
    return payload


def revoke_token(payload: dict) -> None:
    """Logout: remember the token id until it would have expired anyway (in-memory)."""
    with _lock:
        now = time.time()
        for k in [k for k, exp in _revoked.items() if exp < now]:
            _revoked.pop(k, None)
        _revoked[payload["jti"]] = float(payload.get("exp", now + 3600))
