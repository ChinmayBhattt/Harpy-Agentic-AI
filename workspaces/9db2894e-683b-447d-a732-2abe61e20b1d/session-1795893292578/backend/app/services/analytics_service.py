from datetime import datetime, timezone
from typing import Any, Optional
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from app.database.models import Campaign, CampaignRecipient, Contact, EmailEvent


async def get_overview_analytics(db: AsyncSession) -> dict[str, Any]:
    campaigns = (await db.execute(select(Campaign).order_by(Campaign.created_at.desc()))).scalars().all()
    total_contacts = (await db.execute(select(func.count(Contact.id)))).scalar() or 0
    subscribed_contacts = (
        await db.execute(select(func.count(Contact.id)).where(Contact.status == "subscribed"))
    ).scalar() or 0
    unsubscribed_contacts = (
        await db.execute(select(func.count(Contact.id)).where(Contact.status == "unsubscribed"))
    ).scalar() or 0

    total_sent = sum(c.sent_count for c in campaigns)
    total_delivered = sum(c.delivered_count for c in campaigns)
    total_failed = sum(c.failed_count for c in campaigns)
    total_bounced = sum(c.bounced_count for c in campaigns)
    total_complained = sum(c.complained_count for c in campaigns)
    total_opened = sum(c.opened_count for c in campaigns)
    total_clicked = sum(c.clicked_count for c in campaigns)
    total_unsubscribed = sum(c.unsubscribed_count for c in campaigns)

    denom = total_delivered if total_delivered > 0 else total_sent
    open_rate = round((total_opened / denom) * 100, 2) if denom > 0 else 0.0
    click_rate = round((total_clicked / denom) * 100, 2) if denom > 0 else 0.0
    bounce_rate = round((total_bounced / total_sent) * 100, 2) if total_sent > 0 else 0.0
    unsubscribe_rate = round((total_unsubscribed / denom) * 100, 2) if denom > 0 else 0.0

    # Event breakdown for charts
    events = (
        await db.execute(select(EmailEvent).order_by(EmailEvent.occurred_at.desc()).limit(200))
    ).scalars().all()

    by_day: dict[str, dict[str, int]] = {}
    for ev in events:
        day_key = ev.occurred_at.strftime("%Y-%m-%d")
        bucket = by_day.setdefault(
            day_key,
            {"sent": 0, "delivered": 0, "opened": 0, "clicked": 0, "bounced": 0},
        )
        if ev.event_type == "email.sent":
            bucket["sent"] += 1
        elif ev.event_type == "email.delivered":
            bucket["delivered"] += 1
        elif ev.event_type == "email.opened":
            bucket["opened"] += 1
        elif ev.event_type == "email.clicked":
            bucket["clicked"] += 1
        elif ev.event_type == "email.bounced":
            bucket["bounced"] += 1

    timeline = [{"date": k, **v} for k, v in sorted(by_day.items())]

    campaign_perf = [
        {
            "id": str(c.id),
            "name": c.name,
            "status": c.status,
            "sent": c.sent_count,
            "delivered": c.delivered_count,
            "failed": c.failed_count,
            "bounced": c.bounced_count,
            "opened": c.opened_count,
            "clicked": c.clicked_count,
            "unsubscribed": c.unsubscribed_count,
        }
        for c in campaigns[:15]
    ]

    return {
        "summary": {
            "total_campaigns": len(campaigns),
            "total_contacts": total_contacts,
            "subscribed_contacts": subscribed_contacts,
            "unsubscribed_contacts": unsubscribed_contacts,
            "total_sent": total_sent,
            "total_delivered": total_delivered,
            "total_failed": total_failed,
            "total_bounced": total_bounced,
            "total_complained": total_complained,
            "total_opened": total_opened,
            "total_clicked": total_clicked,
            "total_unsubscribed": total_unsubscribed,
            "open_rate": open_rate,
            "click_rate": click_rate,
            "bounce_rate": bounce_rate,
            "unsubscribe_rate": unsubscribe_rate,
        },
        "timeline": timeline,
        "campaigns": campaign_perf,
    }


async def process_resend_webhook_event(
    db: AsyncSession,
    *,
    svix_id: Optional[str],
    payload: dict[str, Any],
) -> tuple[EmailEvent, bool]:
    """Idempotently process a Resend webhook event and update campaign/contact metrics."""
    if svix_id:
        existing = await db.execute(select(EmailEvent).where(EmailEvent.svix_id == svix_id))
        found = existing.scalar_one_or_none()
        if found:
            return found, True  # Duplicate

    event_type = payload.get("type", "unknown")
    data = payload.get("data") or {}
    resend_email_id = data.get("email_id")
    to_list = data.get("to") or []
    recipient_email = to_list[0].lower() if isinstance(to_list, list) and to_list else None

    recipient: Optional[CampaignRecipient] = None
    if resend_email_id:
        rec_res = await db.execute(
            select(CampaignRecipient).where(CampaignRecipient.resend_email_id == resend_email_id)
        )
        recipient = rec_res.scalar_one_or_none()

    campaign: Optional[Campaign] = None
    if recipient:
        camp_res = await db.execute(select(Campaign).where(Campaign.id == recipient.campaign_id))
        campaign = camp_res.scalar_one_or_none()

    contact: Optional[Contact] = None
    if recipient and recipient.contact_id:
        c_res = await db.execute(select(Contact).where(Contact.id == recipient.contact_id))
        contact = c_res.scalar_one_or_none()
    elif recipient_email:
        c_res = await db.execute(select(Contact).where(Contact.email == recipient_email))
        contact = c_res.scalar_one_or_none()

    now = datetime.now(timezone.utc)
    if event_type == "email.delivered":
        if recipient and recipient.status != "delivered":
            recipient.status = "delivered"
            recipient.delivered_at = now
            if campaign:
                campaign.delivered_count += 1
    elif event_type == "email.delivery_delayed":
        if recipient:
            recipient.status = "delayed"
    elif event_type == "email.bounced":
        if recipient and recipient.status != "bounced":
            recipient.status = "bounced"
            if campaign:
                campaign.bounced_count += 1
        if contact:
            contact.status = "bounced"
            contact.bounced_at = now
    elif event_type == "email.complained":
        if recipient and recipient.status != "complained":
            recipient.status = "complained"
            if campaign:
                campaign.complained_count += 1
        if contact:
            contact.status = "complained"
            contact.complained_at = now
    elif event_type == "email.opened":
        if recipient and not recipient.opened_at:
            recipient.opened_at = now
            if campaign:
                campaign.opened_count += 1
    elif event_type == "email.clicked":
        if recipient and not recipient.clicked_at:
            recipient.clicked_at = now
            if campaign:
                campaign.clicked_count += 1

    ev = EmailEvent(
        svix_id=svix_id,
        event_type=event_type,
        resend_email_id=resend_email_id,
        campaign_id=campaign.id if campaign else None,
        contact_id=contact.id if contact else None,
        recipient_email=recipient_email,
        payload=payload,
        occurred_at=now,
        processed_at=now,
    )
    db.add(ev)
    await db.commit()
    await db.refresh(ev)
    return ev, False
