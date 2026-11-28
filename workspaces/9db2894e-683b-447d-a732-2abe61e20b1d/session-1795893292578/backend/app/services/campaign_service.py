import logging
import uuid
from datetime import datetime, timezone
from typing import Any, Optional
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.config import get_settings
from app.database.models import (
    Campaign,
    CampaignRecipient,
    Contact,
    ContactListMember,
    WorkspaceSettings,
)
from app.services.resend_service import ResendError, resend_service
from app.utils.template_renderer import (
    append_unsubscribe_footer,
    build_contact_variables,
    render_template_string,
)

logger = logging.getLogger(__name__)


async def get_workspace_settings(db: AsyncSession) -> WorkspaceSettings:
    res = await db.execute(select(WorkspaceSettings).limit(1))
    ws = res.scalar_one_or_none()
    if not ws:
        app_settings = get_settings()
        ws = WorkspaceSettings(
            workspace_name="PulseMail Workspace",
            from_name="PulseMail",
            from_email=app_settings.RESEND_FROM_EMAIL,
            daily_send_quota=app_settings.RESEND_DAILY_QUOTA,
            rate_limit_per_sec=app_settings.RESEND_RATE_LIMIT_PER_SEC,
            webhook_url=f"{app_settings.resolved_public_api_url}/api/webhooks/resend",
        )
        db.add(ws)
        await db.commit()
        await db.refresh(ws)
    return ws


async def build_campaign_recipients(
    db: AsyncSession,
    campaign: Campaign,
    manual_recipients: Optional[list[dict[str, Any]]] = None,
) -> int:
    """Populate CampaignRecipient rows from contact list + manual recipients, enforcing suppression."""
    added = 0
    seen_emails: set[str] = set()

    existing_res = await db.execute(
        select(CampaignRecipient.email).where(CampaignRecipient.campaign_id == campaign.id)
    )
    for (em,) in existing_res.all():
        seen_emails.add(em.lower())

    # 1. From contact list
    if campaign.list_id:
        stmt = (
            select(Contact)
            .join(ContactListMember, ContactListMember.contact_id == Contact.id)
            .where(ContactListMember.list_id == campaign.list_id)
        )
        contacts = (await db.execute(stmt)).scalars().all()
        for contact in contacts:
            email_lower = contact.email.lower()
            if email_lower in seen_emails:
                continue
            seen_emails.add(email_lower)

            is_suppressed = contact.status in ("unsubscribed", "bounced", "complained")
            vars_dict = build_contact_variables(
                email=email_lower,
                first_name=contact.first_name,
                last_name=contact.last_name,
                company=contact.company,
                custom_fields=contact.custom_fields,
            )
            db.add(
                CampaignRecipient(
                    campaign_id=campaign.id,
                    contact_id=contact.id,
                    email=email_lower,
                    variables=vars_dict,
                    status="skipped" if is_suppressed else "pending",
                    idempotency_key=f"camp-{campaign.id}-{email_lower}",
                    error_message=f"Suppressed ({contact.status})" if is_suppressed else None,
                )
            )
            if not is_suppressed:
                added += 1

    # 2. Manual recipients
    if manual_recipients:
        for item in manual_recipients:
            email_lower = item["email"].strip().lower()
            if email_lower in seen_emails:
                continue
            seen_emails.add(email_lower)

            contact_res = await db.execute(select(Contact).where(Contact.email == email_lower))
            contact = contact_res.scalar_one_or_none()
            is_suppressed = bool(contact and contact.status in ("unsubscribed", "bounced", "complained"))

            vars_dict = build_contact_variables(
                email=email_lower,
                first_name=contact.first_name if contact else None,
                last_name=contact.last_name if contact else None,
                company=contact.company if contact else None,
                custom_fields=contact.custom_fields if contact else None,
                extra=item.get("variables"),
            )
            db.add(
                CampaignRecipient(
                    campaign_id=campaign.id,
                    contact_id=contact.id if contact else None,
                    email=email_lower,
                    variables=vars_dict,
                    status="skipped" if is_suppressed else "pending",
                    idempotency_key=f"camp-{campaign.id}-{email_lower}",
                    error_message=f"Suppressed ({contact.status})" if is_suppressed else None,
                )
            )
            if not is_suppressed:
                added += 1

    await db.flush()
    pending_count_res = await db.execute(
        select(CampaignRecipient).where(
            CampaignRecipient.campaign_id == campaign.id,
            CampaignRecipient.status != "skipped",
        )
    )
    campaign.total_recipients = len(pending_count_res.scalars().all())
    await db.commit()
    return added


async def process_campaign_dispatch(db: AsyncSession, campaign_id: uuid.UUID) -> Campaign:
    """Send all pending recipients for a campaign using Resend batch/single APIs with rate-limiting."""
    app_settings = get_settings()
    ws = await get_workspace_settings(db)

    res = await db.execute(select(Campaign).where(Campaign.id == campaign_id))
    campaign = res.scalar_one_or_none()
    if not campaign:
        raise ValueError("Campaign not found")

    if campaign.status in ("sent", "cancelled"):
        return campaign

    campaign.status = "sending"
    if not campaign.started_at:
        campaign.started_at = datetime.now(timezone.utc)
    await db.commit()

    rec_res = await db.execute(
        select(CampaignRecipient).where(
            CampaignRecipient.campaign_id == campaign.id,
            CampaignRecipient.status == "pending",
        )
    )
    recipients = list(rec_res.scalars().all())

    from_addr = campaign.from_email or ws.from_email or app_settings.RESEND_FROM_EMAIL
    batch_size = 50

    for i in range(0, len(recipients), batch_size):
        chunk = recipients[i : i + batch_size]
        batch_payload: list[dict[str, Any]] = []
        valid_chunk: list[CampaignRecipient] = []

        for rec in chunk:
            # Double-check live suppression status right before sending
            if rec.contact_id:
                c_res = await db.execute(select(Contact).where(Contact.id == rec.contact_id))
                c_obj = c_res.scalar_one_or_none()
                if c_obj and c_obj.status in ("unsubscribed", "bounced", "complained"):
                    rec.status = "skipped"
                    rec.error_message = f"Suppressed ({c_obj.status})"
                    continue

            unsub_url = f"{app_settings.resolved_public_api_url}/api/contacts/unsubscribe?email={rec.email}"
            merged_vars = {**(rec.variables or {}), "unsubscribe_url": unsub_url}
            rendered_subject = render_template_string(campaign.subject, merged_vars)
            rendered_html = render_template_string(campaign.html_body, merged_vars)
            rendered_html = append_unsubscribe_footer(rendered_html, unsub_url)
            rendered_text = (
                render_template_string(campaign.text_body, merged_vars)
                if campaign.text_body
                else None
            )

            email_obj: dict[str, Any] = {
                "from": from_addr,
                "to": [rec.email],
                "subject": rendered_subject,
                "html": rendered_html,
                "tags": [{"name": "campaign_id", "value": str(campaign.id)}],
            }
            if rendered_text:
                email_obj["text"] = rendered_text
            if campaign.reply_to:
                email_obj["reply_to"] = campaign.reply_to

            batch_payload.append(email_obj)
            valid_chunk.append(rec)

        if not batch_payload:
            await db.commit()
            continue

        batch_idem_key = f"camp-{campaign.id}-batch-{i}"
        try:
            resp = await resend_service.send_batch(
                emails=batch_payload,
                idempotency_key=batch_idem_key,
                rate_limit_per_sec=ws.rate_limit_per_sec,
            )
            results = resp.get("data", [])
            now = datetime.now(timezone.utc)
            for idx, rec in enumerate(valid_chunk):
                rec_id = results[idx].get("id") if idx < len(results) else None
                rec.status = "sent"
                rec.resend_email_id = rec_id
                rec.sent_at = now
                campaign.sent_count += 1
        except ResendError as exc:
            logger.error("Batch send failed for campaign %s: %s", campaign.id, exc)
            for rec in valid_chunk:
                rec.status = "failed"
                rec.error_message = str(exc)
                rec.retry_count += 1
                campaign.failed_count += 1

        await db.commit()

    campaign.status = "sent" if campaign.failed_count < max(campaign.total_recipients, 1) else "failed"
    campaign.completed_at = datetime.now(timezone.utc)
    await db.commit()
    await db.refresh(campaign)
    return campaign
