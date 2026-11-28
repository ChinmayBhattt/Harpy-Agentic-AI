from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.api.deps import get_current_user
from app.database.connection import get_db
from app.database.models import AuditLog, EmailEvent, User
from app.schemas.schemas import AuditLogOut, EmailEventOut

router = APIRouter(prefix="/api/logs", tags=["Activity Logs"])


@router.get("/events", response_model=list[EmailEventOut])
async def list_email_events(
    limit: int = Query(default=100, ge=1, le=500),
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_user),
):
    res = await db.execute(select(EmailEvent).order_by(EmailEvent.occurred_at.desc()).limit(limit))
    return list(res.scalars().all())


@router.get("/audit", response_model=list[AuditLogOut])
async def list_audit_logs(
    limit: int = Query(default=100, ge=1, le=500),
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_user),
):
    res = await db.execute(select(AuditLog).order_by(AuditLog.created_at.desc()).limit(limit))
    return list(res.scalars().all())
