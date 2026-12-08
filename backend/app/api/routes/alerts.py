from typing import Literal, Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from ...database.session import get_db
from ...models import Alert, User
from ...schemas.api import AlertOut
from ...schemas.common import Page
from ...services.serializers import alert_out
from ..deps import get_current_user

router = APIRouter(prefix="/api", tags=["alerts"])


@router.get("/alerts", response_model=Page[AlertOut])
def list_alerts(status: Optional[Literal["pending", "verified", "rejected"]] = None, severity: Optional[str] = None,
                page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=200),
                db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    stmt = select(Alert)
    if status:
        stmt = stmt.where(Alert.status == status)
    if severity:
        stmt = stmt.where(Alert.severity == severity)
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.scalars(stmt.options(selectinload(Alert.accident), selectinload(Alert.camera)).order_by(Alert.id.desc())
                      .offset((page - 1) * page_size).limit(page_size)).all()
    return Page(items=[alert_out(a) for a in rows], total=total, page=page, page_size=page_size)
