from __future__ import annotations

from typing import Optional

import jwt
from fastapi import Depends, HTTPException, Query, Request, status
from sqlalchemy.orm import Session

from ..core.security import decode_token
from ..database.session import get_db
from ..models import User


def _user_from_token(token: Optional[str], db: Session) -> User:
    exc = HTTPException(status.HTTP_401_UNAUTHORIZED, "Not authenticated", headers={"WWW-Authenticate": "Bearer"})
    if not token:
        raise exc
    try:
        payload = decode_token(token)
        user = db.get(User, int(payload["sub"]))
    except (jwt.PyJWTError, KeyError, ValueError):
        raise exc
    if user is None or not user.is_active:
        raise exc
    return user


def _bearer(request: Request) -> Optional[str]:
    h = request.headers.get("Authorization", "")
    return h[7:] if h.lower().startswith("bearer ") else None


def get_current_user(request: Request, db: Session = Depends(get_db)) -> User:
    return _user_from_token(_bearer(request), db)


def get_media_user(request: Request, token: Optional[str] = Query(None), db: Session = Depends(get_db)) -> User:
    """For <video>/<img> tags that cannot send headers: accepts ?token= as well as the header."""
    return _user_from_token(_bearer(request) or token, db)


def require_admin(user: User = Depends(get_current_user)) -> User:
    if user.role != "admin":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Administrator privileges required")
    return user
