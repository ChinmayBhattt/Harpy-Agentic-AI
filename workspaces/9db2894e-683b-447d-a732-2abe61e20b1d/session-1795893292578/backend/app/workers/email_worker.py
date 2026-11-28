import asyncio
import logging
import uuid
from datetime import datetime, timezone
from sqlalchemy import select
from app.database.connection import AsyncSessionLocal
from app.database.models import AutomationExecution, AutomationWorkflow, Campaign, Contact
from app.services.automation_service import advance_execution
from app.services.campaign_service import process_campaign_dispatch
from app.workers.celery_app import celery_app

logger = logging.getLogger(__name__)


async def _dispatch_campaign(campaign_id_str: str) -> None:
    async with AsyncSessionLocal() as db:
        await process_campaign_dispatch(db, uuid.UUID(campaign_id_str))


async def _check_scheduled() -> None:
    now = datetime.now(timezone.utc)
    async with AsyncSessionLocal() as db:
        stmt = select(Campaign).where(
            Campaign.status == "scheduled",
            Campaign.scheduled_at <= now,
        )
        due_campaigns = (await db.execute(stmt)).scalars().all()
        for camp in due_campaigns:
            logger.info("Dispatching scheduled campaign %s", camp.id)
            await process_campaign_dispatch(db, camp.id)


async def _process_delayed_automations() -> None:
    now = datetime.now(timezone.utc)
    async with AsyncSessionLocal() as db:
        stmt = select(AutomationExecution).where(
            AutomationExecution.status == "waiting",
            AutomationExecution.next_run_at <= now,
        )
        due = (await db.execute(stmt)).scalars().all()
        for execution in due:
            wf = (
                await db.execute(
                    select(AutomationWorkflow).where(AutomationWorkflow.id == execution.workflow_id)
                )
            ).scalar_one_or_none()
            contact = (
                await db.execute(select(Contact).where(Contact.id == execution.contact_id))
            ).scalar_one_or_none()
            if not wf or not contact or wf.status != "active":
                execution.status = "cancelled"
                continue
            execution.status = "running"
            execution.next_run_at = None
            await advance_execution(db, wf, execution, contact)
        await db.commit()


@celery_app.task(bind=True, max_retries=3, default_retry_delay=30)
def dispatch_campaign_task(self, campaign_id: str) -> str:
    try:
        asyncio.run(_dispatch_campaign(campaign_id))
        return f"Dispatched {campaign_id}"
    except Exception as exc:
        logger.exception("Error dispatching campaign %s", campaign_id)
        raise self.retry(exc=exc)


@celery_app.task
def check_scheduled_campaigns() -> str:
    asyncio.run(_check_scheduled())
    return "Checked scheduled campaigns"


@celery_app.task
def process_delayed_automations() -> str:
    asyncio.run(_process_delayed_automations())
    return "Processed delayed automations"
