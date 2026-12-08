"""Seed data: default users and camera sources only. No accident records are ever seeded."""
from __future__ import annotations

import logging

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..core.config import get_settings
from ..core.security import hash_password
from ..models import Camera, User

log = logging.getLogger(__name__)


def seed(db: Session) -> None:
    s = get_settings()
    if not db.scalar(select(User).where(User.username == s.ADMIN_USERNAME)):
        db.add(User(email=s.ADMIN_EMAIL, username=s.ADMIN_USERNAME, full_name="Administrator",
                    hashed_password=hash_password(s.ADMIN_PASSWORD), role="admin"))
        log.info("Seeded admin user '%s'", s.ADMIN_USERNAME)
    if not db.scalar(select(User).where(User.username == s.USER_USERNAME)):
        db.add(User(email=s.USER_EMAIL, username=s.USER_USERNAME, full_name="Operator",
                    hashed_password=hash_password(s.USER_PASSWORD), role="user"))
    cams = [
        ("Uploaded Videos", "Offline analysis of uploaded files", "upload", None),
        ("Local Webcam", "Webcam attached to the computer running the backend", "webcam", "0"),
    ]
    for name, loc, typ, url in cams:
        if not db.scalar(select(Camera).where(Camera.name == name)):
            db.add(Camera(name=name, location=loc, source_type=typ, source_url=url))
    db.commit()
