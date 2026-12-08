import time
from collections import defaultdict

import jwt
from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from ...core.security import create_access_token, decode_token, hash_password, revoke_token, verify_password
from ...database.session import get_db
from ...models import User
from ...schemas.api import LoginRequest, TokenResponse, UserCreate, UserOut
from ..deps import get_current_user, require_admin

router = APIRouter(prefix="/api", tags=["auth"])
_fails: dict[str, list[float]] = defaultdict(list)
MAX_FAILS, WINDOW = 5, 300.0


@router.post("/auth/login", response_model=TokenResponse)
def login(body: LoginRequest, db: Session = Depends(get_db)):
    key = body.username.lower()
    now = time.time()
    _fails[key] = [t for t in _fails[key] if now - t < WINDOW]
    if len(_fails[key]) >= MAX_FAILS:
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "Too many failed attempts. Try again in a few minutes.")
    user = db.scalar(select(User).where(or_(User.username == body.username, User.email == body.username.lower())))
    if not user or not user.is_active or not verify_password(body.password, user.hashed_password):
        _fails[key].append(now)
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Incorrect username or password")
    _fails.pop(key, None)
    token, ttl = create_access_token(user.id, user.role)
    return TokenResponse(access_token=token, expires_in=ttl, user=UserOut.model_validate(user))


@router.get("/auth/me", response_model=UserOut)
def me(user: User = Depends(get_current_user)):
    return user


@router.post("/auth/logout", status_code=204)
def logout(request: Request, user: User = Depends(get_current_user)):
    token = request.headers.get("Authorization", "")[7:]
    try:
        revoke_token(decode_token(token))
    except jwt.PyJWTError:
        pass


@router.get("/users", response_model=list[UserOut], dependencies=[Depends(require_admin)])
def list_users(db: Session = Depends(get_db)):
    return db.scalars(select(User).order_by(User.id)).all()


@router.post("/users", response_model=UserOut, status_code=201, dependencies=[Depends(require_admin)])
def create_user(body: UserCreate, db: Session = Depends(get_db)):
    if db.scalar(select(User).where(or_(User.username == body.username, User.email == body.email.lower()))):
        raise HTTPException(status.HTTP_409_CONFLICT, "Username or e-mail already exists")
    u = User(email=body.email.lower(), username=body.username, full_name=body.full_name,
             hashed_password=hash_password(body.password), role=body.role)
    db.add(u)
    db.commit()
    return u
