import logging
from datetime import datetime, timedelta, timezone
from typing import Any
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.config import get_settings
from app.database.models import AutomationExecution, AutomationWorkflow, Contact
from app.services.resend_service import ResendError, resend_service
from app.utils.template_renderer import (
    append_unsubscribe_footer,
    build_contact_variables,
    render_template_string,
)

logger = logging.getLogger(__name__)


async def trigger_workflows_for_event(
    db: AsyncSession,
    *,
    trigger_type: str,
    contact: Contact,
    trigger_meta: dict[str, Any] | None = None,
) -> list[AutomationExecution]:
    """Enroll a contact into all active workflows matching trigger_type."""
    if contact.status in ("unsubscribed", "bounced", "complained"):
        return []

    stmt = select(AutomationWorkflow).where(
        AutomationWorkflow.status == "active",
        AutomationWorkflow.trigger_type == trigger_type,
    )
    workflows = (await db.execute(stmt)).scalars().all()
    executions: list[AutomationExecution] = []

    for wf in workflows:
        if trigger_type == "tag_added":
            required_tag = (wf.trigger_config or {}).get("tag")
            added_tags = (trigger_meta or {}).get("tags", [])
            if required_tag and required_tag not in added_tags:
                continue

        nodes = wf.nodes or []
        trigger_node = next((n for n in nodes if n.get("type") == "trigger"), nodes[0] if nodes else None)
        if not trigger_node:
            continue

        execution = AutomationExecution(
            workflow_id=wf.id,
            contact_id=contact.id,
            current_node_id=trigger_node["id"],
            status="running",
            context={"trigger_meta": trigger_meta or {}},
        )
        db.add(execution)
        wf.enrolled_count += 1
        await db.flush()

        await advance_execution(db, wf, execution, contact)
        executions.append(execution)

    await db.commit()
    return executions


def _find_next_node(
    workflow: AutomationWorkflow,
    current_node_id: str,
    branch_label: str | None = None,
) -> dict[str, Any] | None:
    edges = workflow.edges or []
    nodes_by_id = {n["id"]: n for n in (workflow.nodes or [])}
    outgoing = [e for e in edges if e.get("source") == current_node_id]
    if not outgoing:
        return None
    if branch_label:
        for e in outgoing:
            if (e.get("label") or "").lower() == branch_label.lower():
                return nodes_by_id.get(e.get("target"))
    return nodes_by_id.get(outgoing[0].get("target"))


async def advance_execution(
    db: AsyncSession,
    workflow: AutomationWorkflow,
    execution: AutomationExecution,
    contact: Contact,
) -> None:
    """Execute workflow nodes sequentially until a delay, end, or failure."""
    app_settings = get_settings()
    nodes_by_id = {n["id"]: n for n in (workflow.nodes or [])}
    steps_guard = 0

    while execution.current_node_id and steps_guard < 30:
        steps_guard += 1
        node = nodes_by_id.get(execution.current_node_id)
        if not node:
            execution.status = "completed"
            execution.completed_at = datetime.now(timezone.utc)
            workflow.completed_count += 1
            return

        node_type = node.get("type")
        config = node.get("config") or {}

        if node_type == "trigger":
            nxt = _find_next_node(workflow, node["id"])
            if not nxt:
                execution.status = "completed"
                execution.completed_at = datetime.now(timezone.utc)
                workflow.completed_count += 1
                return
            execution.current_node_id = nxt["id"]

        elif node_type == "delay":
            minutes = int(config.get("delay_minutes") or config.get("minutes") or 60)
            execution.status = "waiting"
            execution.next_run_at = datetime.now(timezone.utc) + timedelta(minutes=minutes)
            nxt = _find_next_node(workflow, node["id"])
            execution.current_node_id = nxt["id"] if nxt else None
            return

        elif node_type == "email":
            if contact.status in ("unsubscribed", "bounced", "complained"):
                execution.status = "cancelled"
                execution.completed_at = datetime.now(timezone.utc)
                return

            unsub_url = f"{app_settings.resolved_public_api_url}/api/contacts/unsubscribe?email={contact.email}"
            vars_dict = build_contact_variables(
                email=contact.email,
                first_name=contact.first_name,
                last_name=contact.last_name,
                company=contact.company,
                custom_fields=contact.custom_fields,
                extra={"unsubscribe_url": unsub_url},
            )
            subject = render_template_string(config.get("subject", "Hello from PulseMail"), vars_dict)
            html_body = render_template_string(config.get("html_body", "<p>Hello {{name}}</p>"), vars_dict)
            html_body = append_unsubscribe_footer(html_body, unsub_url)

            if resend_service.is_configured:
                try:
                    await resend_service.send_email(
                        to=contact.email,
                        subject=subject,
                        html=html_body,
                        idempotency_key=f"auto-{execution.id}-{node['id']}",
                    )
                except ResendError as exc:
                    execution.status = "failed"
                    execution.error_message = str(exc)
                    return
            else:
                logger.info("Resend not configured; workflow email step %s recorded in dry-run", node["id"])

            nxt = _find_next_node(workflow, node["id"])
            if not nxt:
                execution.status = "completed"
                execution.completed_at = datetime.now(timezone.utc)
                workflow.completed_count += 1
                return
            execution.current_node_id = nxt["id"]

        elif node_type == "condition":
            field = config.get("field", "tag")
            expected = str(config.get("value", "")).lower()
            matched = False
            if field == "tag":
                matched = any(t.lower() == expected for t in (contact.tags or []))
            elif field == "company":
                matched = (contact.company or "").lower() == expected
            elif field == "status":
                matched = contact.status.lower() == expected

            nxt = _find_next_node(workflow, node["id"], branch_label="yes" if matched else "no")
            if not nxt:
                execution.status = "completed"
                execution.completed_at = datetime.now(timezone.utc)
                workflow.completed_count += 1
                return
            execution.current_node_id = nxt["id"]

        elif node_type == "end":
            execution.status = "completed"
            execution.completed_at = datetime.now(timezone.utc)
            workflow.completed_count += 1
            return
        else:
            execution.status = "completed"
            execution.completed_at = datetime.now(timezone.utc)
            return
