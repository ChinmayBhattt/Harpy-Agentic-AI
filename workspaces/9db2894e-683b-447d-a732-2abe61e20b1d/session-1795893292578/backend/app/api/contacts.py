from datetime import datetime, timezone
from typing import Optional
from uuid import UUID
from fastapi import APIRouter, Depends, File, HTTPException, Query, Response, UploadFile, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.api.deps import get_current_user, require_roles
from app.database.connection import get_db
from app.database.models import Contact, User
from app.schemas.schemas import ContactCreate, ContactOut, ContactUpdate
from app.services.audit_service import record_audit_log
from app.services.automation_service import trigger_workflows_for_event
from app.services.contact_service import (
    create_contact,
    export_contacts_csv,
    import_contacts_csv,
    list_contacts,
    update_contact,
)

router = APIRouter(prefix="/api/contacts", tags=["Contacts"])


@router.get("")
async def get_contacts(
    search: Optional[str] = None,
    status_filter: Optional[str] = Query(default=None, alias="status"),
    tag: Optional[str] = None,
    list_id: Optional[UUID] = None,
    limit: int = Query(default=50, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_user),
):
    items, total = await list_contacts(
        db,
        search=search,
        status=status_filter,
        tag=tag,
        list_id=list_id,
        limit=limit,
        offset=offset,
    )
    return {"items": [ContactOut.model_validate(c) for c in items], "total": total}


@router.post("", response_model=ContactOut, status_code=status.HTTP_201_CREATED)
async def add_contact(
    payload: ContactCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_roles("admin", "editor")),
):
    try:
        contact = await create_contact(db, payload)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    await record_audit_log(
        db,
        action="contact.created",
        resource_type="contact",
        resource_id=str(contact.id),
        actor_id=current_user.id,
        actor_email=current_user.email,
        details={"email": contact.email},
    )
    await trigger_workflows_for_event(db, trigger_type="contact_added", contact=contact)
    if contact.tags:
        await trigger_workflows_for_event(
            db, trigger_type="tag_added", contact=contact, trigger_meta={"tags": contact.tags}
        )
    return contact


@router.put("/{contact_id}", response_model=ContactOut)
async def edit_contact(
    contact_id: UUID,
    payload: ContactUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_roles("admin", "editor")),
):
    res = await db.execute(select(Contact).where(Contact.id == contact_id))
    contact = res.scalar_one_or_none()
    if not contact:
        raise HTTPException(status_code=404, detail="Contact not found")

    old_tags = set(contact.tags or [])
    updated = await update_contact(db, contact, payload)
    new_tags = list(set(updated.tags or []) - old_tags)

    await record_audit_log(
        db,
        action="contact.updated",
        resource_type="contact",
        resource_id=str(contact.id),
        actor_id=current_user.id,
        actor_email=current_user.email,
    )
    await db.commit()

    if new_tags:
        await trigger_workflows_for_event(
            db, trigger_type="tag_added", contact=updated, trigger_meta={"tags": new_tags}
        )
    return updated


@router.delete("/{contact_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_contact(
    contact_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_roles("admin", "editor")),
):
    res = await db.execute(select(Contact).where(Contact.id == contact_id))
    contact = res.scalar_one_or_none()
    if not contact:
        raise HTTPException(status_code=404, detail="Contact not found")
    await db.delete(contact)
    await record_audit_log(
        db,
        action="contact.deleted",
        resource_type="contact",
        resource_id=str(contact_id),
        actor_id=current_user.id,
        actor_email=current_user.email,
    )
    await db.commit()


@router.post("/import")
async def import_csv(
    file: UploadFile = File(...),
    list_id: Optional[UUID] = Query(default=None),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_roles("admin", "editor")),
):
    raw_bytes = await file.read()
    try:
        result = await import_contacts_csv(db, raw_bytes, list_id=list_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    for contact in result["created_contacts"]:
        await trigger_workflows_for_event(db, trigger_type="contact_added", contact=contact)

    await record_audit_log(
        db,
        action="contacts.csv_imported",
        resource_type="contact",
        actor_id=current_user.id,
        actor_email=current_user.email,
        details={"imported": result["imported"], "updated": result["updated"]},
    )
    await db.commit()

    return {
        "imported": result["imported"],
        "updated": result["updated"],
        "invalid_count": result["invalid_count"],
        "invalid_rows": result["invalid_rows"],
    }


@router.get("/export")
async def export_csv(
    list_id: Optional[UUID] = Query(default=None),
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_user),
):
    csv_text = await export_contacts_csv(db, list_id=list_id)
    return Response(
        content=csv_text,
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="contacts.csv"'},
    )


@router.get("/unsubscribe")
async def public_unsubscribe(
    email: str = Query(...),
    db: AsyncSession = Depends(get_db),
):
    normalized = email.strip().lower()
    res = await db.execute(select(Contact).where(Contact.email == normalized))
    contact = res.scalar_one_or_none()
    if contact:
        contact.status = "unsubscribed"
        contact.unsubscribed_at = datetime.now(timezone.utc)
        await db.commit()
    return {"status": "unsubscribed", "email": normalized}
