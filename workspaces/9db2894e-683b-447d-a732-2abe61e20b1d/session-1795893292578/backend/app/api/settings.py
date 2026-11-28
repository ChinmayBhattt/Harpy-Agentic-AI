from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from app.api.deps import get_current_user, require_roles
from app.config import get_settings
from app.database.connection import get_db
from app.database.models import User
from app.schemas.schemas import WorkspaceSettingsOut, WorkspaceSettingsUpdate
from app.services.audit_service import record_audit_log
from app.services.campaign_service import get_workspace_settings
from app.services.resend_service import resend_service

router = APIRouter(prefix="/api/settings", tags=["Settings"])


@router.get("", response_model=WorkspaceSettingsOut)
async def get_settings_endpoint(
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_user),
):
    ws = await get_workspace_settings(db)
    app_settings = get_settings()
    return WorkspaceSettingsOut(
        id=ws.id,
        workspace_name=ws.workspace_name,
        from_name=ws.from_name,
        from_email=ws.from_email,
        reply_to_email=ws.reply_to_email,
        daily_send_quota=ws.daily_send_quota,
        rate_limit_per_sec=ws.rate_limit_per_sec,
        track_opens=ws.track_opens,
        track_clicks=ws.track_clicks,
        webhook_url=ws.webhook_url,
        resend_configured=resend_service.is_configured,
        webhook_secret_configured=bool(
            app_settings.RESEND_WEBHOOK_SECRET
            and not app_settings.RESEND_WEBHOOK_SECRET.startswith("whsec_your_")
        ),
        updated_at=ws.updated_at,
    )


@router.put("", response_model=WorkspaceSettingsOut)
async def update_settings_endpoint(
    payload: WorkspaceSettingsUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_roles("admin")),
):
    ws = await get_workspace_settings(db)
    for field in (
        "workspace_name",
        "from_name",
        "from_email",
        "daily_send_quota",
        "rate_limit_per_sec",
        "track_opens",
        "track_clicks",
        "webhook_url",
    ):
        val = getattr(payload, field)
        if val is not None:
            setattr(ws, field, val)
    if payload.reply_to_email is not None:
        ws.reply_to_email = str(payload.reply_to_email)

    await record_audit_log(
        db,
        action="settings.updated",
        resource_type="workspace_settings",
        resource_id=str(ws.id),
        actor_id=current_user.id,
        actor_email=current_user.email,
    )
    await db.commit()
    await db.refresh(ws)
    app_settings = get_settings()
    return WorkspaceSettingsOut(
        id=ws.id,
        workspace_name=ws.workspace_name,
        from_name=ws.from_name,
        from_email=ws.from_email,
        reply_to_email=ws.reply_to_email,
        daily_send_quota=ws.daily_send_quota,
        rate_limit_per_sec=ws.rate_limit_per_sec,
        track_opens=ws.track_opens,
        track_clicks=ws.track_clicks,
        webhook_url=ws.webhook_url,
        resend_configured=resend_service.is_configured,
        webhook_secret_configured=bool(
            app_settings.RESEND_WEBHOOK_SECRET
            and not app_settings.RESEND_WEBHOOK_SECRET.startswith("whsec_your_")
        ),
        updated_at=ws.updated_at,
    )


@router.get("/resend-status")
async def resend_status(_: User = Depends(get_current_user)):
    domains_info = await resend_service.get_domains()
    app_settings = get_settings()
    return {
        "api_key_configured": resend_service.is_configured,
        "webhook_secret_configured": bool(
            app_settings.RESEND_WEBHOOK_SECRET
            and not app_settings.RESEND_WEBHOOK_SECRET.startswith("whsec_your_")
        ),
        "from_email": app_settings.RESEND_FROM_EMAIL,
        "rate_limit_per_sec": app_settings.RESEND_RATE_LIMIT_PER_SEC,
        "daily_quota": app_settings.RESEND_DAILY_QUOTA,
        **domains_info,
    }
