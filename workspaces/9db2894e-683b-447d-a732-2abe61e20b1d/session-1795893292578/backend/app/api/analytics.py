from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from app.api.deps import get_current_user
from app.database.connection import get_db
from app.database.models import User
from app.services.analytics_service import get_overview_analytics

router = APIRouter(prefix="/api/analytics", tags=["Analytics"])


@router.get("")
async def analytics_overview(
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_user),
):
    return await get_overview_analytics(db)
