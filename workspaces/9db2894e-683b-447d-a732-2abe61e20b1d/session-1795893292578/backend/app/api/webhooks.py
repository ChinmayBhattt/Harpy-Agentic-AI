import json
import logging
from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.ext.asyncio import AsyncSession
from app.config import get_settings
from app.database.connection import get_db
from app.services.analytics_service import process_resend_webhook_event
from app.utils.security import verify_resend_webhook_signature

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/webhooks", tags=["Webhooks"])


@router.post("/resend")
async def resend_webhook(
    request: Request,
    db: AsyncSession = Depends(get_db),
):
    settings = get_settings()
    raw_body = await request.body()
    headers = {k.lower(): v for k, v in request.headers.items()}
    svix_id = headers.get("svix-id")

    if settings.RESEND_WEBHOOK_SECRET and not settings.RESEND_WEBHOOK_SECRET.startswith("whsec_your_"):
        try:
            payload = verify_resend_webhook_signature(
                raw_body, headers, settings.RESEND_WEBHOOK_SECRET
            )
        except ValueError as exc:
            logger.warning("Rejected invalid Resend webhook signature: %s", exc)
            raise HTTPException(status_code=401, detail=str(exc)) from exc
    else:
        if settings.ENVIRONMENT == "production":
            raise HTTPException(status_code=500, detail="RESEND_WEBHOOK_SECRET must be configured in production")
        try:
            payload = json.loads(raw_body.decode("utf-8"))
        except Exception as exc:
            raise HTTPException(status_code=400, detail="Invalid JSON payload") from exc

    event, duplicate = await process_resend_webhook_event(db, svix_id=svix_id, payload=payload)
    return {
        "status": "duplicate_ignored" if duplicate else "processed",
        "event_id": str(event.id),
        "event_type": event.event_type,
    }
