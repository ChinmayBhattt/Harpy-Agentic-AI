from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.api.deps import get_current_user, require_roles
from app.database.connection import get_db
from app.database.models import AutomationWorkflow, Contact, User
from app.schemas.schemas import AutomationCreate, AutomationOut, AutomationUpdate
from app.services.audit_service import record_audit_log
from app.services.automation_service import trigger_workflows_for_event

router = APIRouter(prefix="/api/automations", tags=["Automations"])


@router.get("", response_model=list[AutomationOut])
async def list_automations(
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_user),
):
    res = await db.execute(select(AutomationWorkflow).order_by(AutomationWorkflow.created_at.desc()))
    return list(res.scalars().all())


@router.post("", response_model=AutomationOut, status_code=status.HTTP_201_CREATED)
async def create_automation(
    payload: AutomationCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_roles("admin", "editor")),
):
    wf = AutomationWorkflow(
        name=payload.name.strip(),
        description=payload.description,
        trigger_type=payload.trigger_type,
        trigger_config=payload.trigger_config,
        status=payload.status,
        nodes=[n.model_dump() for n in payload.nodes],
        edges=[e.model_dump() for e in payload.edges],
        created_by=current_user.id,
    )
    db.add(wf)
    await db.flush()
    await record_audit_log(
        db,
        action="automation.created",
        resource_type="automation",
        resource_id=str(wf.id),
        actor_id=current_user.id,
        actor_email=current_user.email,
        details={"name": wf.name, "trigger_type": wf.trigger_type},
    )
    await db.commit()
    await db.refresh(wf)
    return wf


@router.put("/{automation_id}", response_model=AutomationOut)
async def update_automation(
    automation_id: UUID,
    payload: AutomationUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_roles("admin", "editor")),
):
    wf = (
        await db.execute(select(AutomationWorkflow).where(AutomationWorkflow.id == automation_id))
    ).scalar_one_or_none()
    if not wf:
        raise HTTPException(status_code=404, detail="Automation workflow not found")

    if payload.name is not None:
        wf.name = payload.name.strip()
    if payload.description is not None:
        wf.description = payload.description
    if payload.trigger_type is not None:
        wf.trigger_type = payload.trigger_type
    if payload.trigger_config is not None:
        wf.trigger_config = payload.trigger_config
    if payload.status is not None:
        wf.status = payload.status
    if payload.nodes is not None:
        wf.nodes = [n.model_dump() for n in payload.nodes]
    if payload.edges is not None:
        wf.edges = [e.model_dump() for e in payload.edges]

    await record_audit_log(
        db,
        action="automation.updated",
        resource_type="automation",
        resource_id=str(wf.id),
        actor_id=current_user.id,
        actor_email=current_user.email,
    )
    await db.commit()
    await db.refresh(wf)
    return wf


@router.delete("/{automation_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_automation(
    automation_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_roles("admin", "editor")),
):
    wf = (
        await db.execute(select(AutomationWorkflow).where(AutomationWorkflow.id == automation_id))
    ).scalar_one_or_none()
    if not wf:
        raise HTTPException(status_code=404, detail="Automation workflow not found")
    await db.delete(wf)
    await record_audit_log(
        db,
        action="automation.deleted",
        resource_type="automation",
        resource_id=str(automation_id),
        actor_id=current_user.id,
        actor_email=current_user.email,
    )
    await db.commit()


@router.post("/{automation_id}/trigger/{contact_id}")
async def trigger_manual_automation(
    automation_id: UUID,
    contact_id: UUID,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_roles("admin", "editor")),
):
    wf = (
        await db.execute(select(AutomationWorkflow).where(AutomationWorkflow.id == automation_id))
    ).scalar_one_or_none()
    contact = (await db.execute(select(Contact).where(Contact.id == contact_id))).scalar_one_or_none()
    if not wf or not contact:
        raise HTTPException(status_code=404, detail="Workflow or contact not found")
    executions = await trigger_workflows_for_event(db, trigger_type=wf.trigger_type, contact=contact)
    return {"triggered": len(executions)}
