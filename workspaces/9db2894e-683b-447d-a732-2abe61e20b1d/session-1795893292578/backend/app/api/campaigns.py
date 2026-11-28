import uuid
from datetime import datetime, timezone
from typing import Optional
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.api.deps import get_current_user, require_roles
from app.config import get_settings
from app.database.connection import AsyncSessionLocal, get_db
from app.database.models import Campaign, CampaignRecipient, User
from app.schemas.schemas import (
    CampaignCreate,
    CampaignOut,
    CampaignRecipientOut,
    CampaignSendRequest,
    CampaignTestRequest,
    CampaignUpdate,
)
from app.services.audit_service import record_audit_log
from app.services.campaign_service import (
    build_campaign_recipients,
    get_workspace_settings,
    process_campaign_dispatch,
)
from app.services.resend_service import ResendError, resend_service
from app.utils.template_renderer import append_unsubscribe_footer, render_template_string

router = APIRouter(prefix="/api/campaigns", tags=["Campaigns"])


async def _bg_dispatch(campaign_id: uuid.UUID) -> None:
    async with AsyncSessionLocal() as db:
        await process_campaign_dispatch(db, campaign_id)


@router.get("", response_model=list[CampaignOut])
async def list_campaigns(
    status_filter: Optional[str] = Query(default=None, alias="status"),
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_user),
):
    stmt = select(Campaign).order_by(Campaign.created_at.desc())
    if status_filter:
        stmt = stmt.where(Campaign.status == status_filter)
    res = await db.execute(stmt)
    return list(res.scalars().all())


@router.post("", response_model=CampaignOut, status_code=status.HTTP_201_CREATED)
async def create_campaign(
    payload: CampaignCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_roles("admin", "editor")),
):
    campaign = Campaign(
        name=payload.name.strip(),
        subject=payload.subject.strip(),
        from_email=payload.from_email,
        reply_to=str(payload.reply_to) if payload.reply_to else None,
        html_body=payload.html_body,
        text_body=payload.text_body,
        template_id=payload.template_id,
        list_id=payload.list_id,
        scheduled_at=payload.scheduled_at,
        status="scheduled" if payload.scheduled_at else "draft",
        idempotency_key=f"campaign-{uuid.uuid4()}",
        created_by=current_user.id,
    )
    db.add(campaign)
    await db.flush()

    manual = [{"email": r.email, "variables": r.variables} for r in payload.manual_recipients]
    await build_campaign_recipients(db, campaign, manual)

    await record_audit_log(
        db,
        action="campaign.created",
        resource_type="campaign",
        resource_id=str(campaign.id),
        actor_id=current_user.id,
        actor_email=current_user.email,
        details={"name": campaign.name, "total_recipients": campaign.total_recipients},
    )
    await db.commit()
    await db.refresh(campaign)
    return campaign


@router.get("/{campaign_id}", response_model=CampaignOut)
async def get_campaign(
    campaign_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_user),
):
    res = await db.execute(select(Campaign).where(Campaign.id == campaign_id))
    campaign = res.scalar_one_or_none()
    if not campaign:
        raise HTTPException(status_code=404, detail="Campaign not found")
    return campaign


@router.get("/{campaign_id}/recipients", response_model=list[CampaignRecipientOut])
async def get_campaign_recipients(
    campaign_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_user),
):
    res = await db.execute(
        select(CampaignRecipient)
        .where(CampaignRecipient.campaign_id == campaign_id)
        .order_by(CampaignRecipient.created_at.asc())
        .limit(500)
    )
    return list(res.scalars().all())


@router.put("/{campaign_id}", response_model=CampaignOut)
async def update_campaign(
    campaign_id: uuid.UUID,
    payload: CampaignUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_roles("admin", "editor")),
):
    res = await db.execute(select(Campaign).where(Campaign.id == campaign_id))
    campaign = res.scalar_one_or_none()
    if not campaign:
        raise HTTPException(status_code=404, detail="Campaign not found")
    if campaign.status in ("sending", "sent"):
        raise HTTPException(status_code=400, detail="Cannot edit a campaign that is sending or already sent")

    for field in ("name", "subject", "from_email", "html_body", "text_body", "template_id", "list_id", "scheduled_at"):
        val = getattr(payload, field)
        if val is not None:
            setattr(campaign, field, val)
    if payload.reply_to is not None:
        campaign.reply_to = str(payload.reply_to)
    if payload.status is not None:
        campaign.status = payload.status

    if payload.list_id is not None:
        await build_campaign_recipients(db, campaign)

    await record_audit_log(
        db,
        action="campaign.updated",
        resource_type="campaign",
        resource_id=str(campaign.id),
        actor_id=current_user.id,
        actor_email=current_user.email,
    )
    await db.commit()
    await db.refresh(campaign)
    return campaign


@router.post("/{campaign_id}/duplicate", response_model=CampaignOut, status_code=status.HTTP_201_CREATED)
async def duplicate_campaign(
    campaign_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_roles("admin", "editor")),
):
    res = await db.execute(select(Campaign).where(Campaign.id == campaign_id))
    orig = res.scalar_one_or_none()
    if not orig:
        raise HTTPException(status_code=404, detail="Campaign not found")

    copy = Campaign(
        name=f"{orig.name} (Copy)",
        subject=orig.subject,
        from_email=orig.from_email,
        reply_to=orig.reply_to,
        html_body=orig.html_body,
        text_body=orig.text_body,
        template_id=orig.template_id,
        list_id=orig.list_id,
        status="draft",
        idempotency_key=f"campaign-{uuid.uuid4()}",
        created_by=current_user.id,
    )
    db.add(copy)
    await db.flush()
    await build_campaign_recipients(db, copy)
    await db.commit()
    await db.refresh(copy)
    return copy


@router.delete("/{campaign_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_campaign(
    campaign_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_roles("admin", "editor")),
):
    res = await db.execute(select(Campaign).where(Campaign.id == campaign_id))
    campaign = res.scalar_one_or_none()
    if not campaign:
        raise HTTPException(status_code=404, detail="Campaign not found")
    await db.delete(campaign)
    await record_audit_log(
        db,
        action="campaign.deleted",
        resource_type="campaign",
        resource_id=str(campaign_id),
        actor_id=current_user.id,
        actor_email=current_user.email,
    )
    await db.commit()


@router.post("/{campaign_id}/test")
async def send_test_email(
    campaign_id: uuid.UUID,
    payload: CampaignTestRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_roles("admin", "editor")),
):
    res = await db.execute(select(Campaign).where(Campaign.id == campaign_id))
    campaign = res.scalar_one_or_none()
    if not campaign:
        raise HTTPException(status_code=404, detail="Campaign not found")

    ws = await get_workspace_settings(db)
    app_settings = get_settings()
    merged = {
        "name": "Test Recipient",
        "email": str(payload.to_email),
        "company": "PulseMail Preview",
        **payload.variables,
    }
    subject = f"[TEST] {render_template_string(campaign.subject, merged)}"
    html = append_unsubscribe_footer(
        render_template_string(campaign.html_body, merged),
        f"{app_settings.resolved_public_api_url}/api/contacts/unsubscribe?email={payload.to_email}",
    )
    text = render_template_string(campaign.text_body, merged) if campaign.text_body else None

    try:
        result = await resend_service.send_email(
            to=str(payload.to_email),
            subject=subject,
            html=html,
            text=text,
            from_email=campaign.from_email or ws.from_email,
            reply_to=campaign.reply_to,
        )
    except ResendError as exc:
        raise HTTPException(status_code=exc.status_code or 502, detail=str(exc)) from exc

    await record_audit_log(
        db,
        action="campaign.test_sent",
        resource_type="campaign",
        resource_id=str(campaign.id),
        actor_id=current_user.id,
        actor_email=current_user.email,
        details={"to": str(payload.to_email), "resend_id": result.get("id")},
    )
    await db.commit()
    return {"status": "sent", "resend_id": result.get("id")}


@router.post("/{campaign_id}/send", response_model=CampaignOut)
async def send_campaign(
    campaign_id: uuid.UUID,
    payload: CampaignSendRequest,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_roles("admin", "editor")),
):
    if not payload.confirm:
        raise HTTPException(
            status_code=400,
            detail="Explicit confirmation (confirm=true) is required before sending a campaign.",
        )

    res = await db.execute(select(Campaign).where(Campaign.id == campaign_id))
    campaign = res.scalar_one_or_none()
    if not campaign:
        raise HTTPException(status_code=404, detail="Campaign not found")
    if campaign.status in ("sending", "sent"):
        raise HTTPException(status_code=400, detail=f"Campaign is already {campaign.status}")

    await build_campaign_recipients(db, campaign)
    if campaign.total_recipients == 0:
        raise HTTPException(status_code=400, detail="Campaign has 0 eligible subscribed recipients")

    if payload.scheduled_at and payload.scheduled_at > datetime.now(timezone.utc):
        campaign.scheduled_at = payload.scheduled_at
        campaign.status = "scheduled"
        await record_audit_log(
            db,
            action="campaign.scheduled",
            resource_type="campaign",
            resource_id=str(campaign.id),
            actor_id=current_user.id,
            actor_email=current_user.email,
            details={"scheduled_at": payload.scheduled_at.isoformat()},
        )
        await db.commit()
        await db.refresh(campaign)
        return campaign

    campaign.status = "sending"
    await record_audit_log(
        db,
        action="campaign.send_triggered",
        resource_type="campaign",
        resource_id=str(campaign.id),
        actor_id=current_user.id,
        actor_email=current_user.email,
        details={"total_recipients": campaign.total_recipients},
    )
    await db.commit()

    # Queue Celery task if broker reachable, otherwise run in FastAPI background task
    queued_celery = False
    try:
        from app.workers.email_worker import dispatch_campaign_task
        dispatch_campaign_task.delay(str(campaign.id))
        queued_celery = True
    except Exception:
        queued_celery = False

    if not queued_celery:
        background_tasks.add_task(_bg_dispatch, campaign.id)

    await db.refresh(campaign)
    return campaign
