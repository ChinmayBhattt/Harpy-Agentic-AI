import csv
import io
from datetime import datetime, timezone
from typing import Any, Optional
from uuid import UUID
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from app.database.models import Contact, ContactList, ContactListMember
from app.schemas.schemas import ContactCreate, ContactUpdate
from app.utils.csv_validator import parse_contacts_csv, sanitize_cell


async def list_contacts(
    db: AsyncSession,
    *,
    search: Optional[str] = None,
    status: Optional[str] = None,
    tag: Optional[str] = None,
    list_id: Optional[UUID] = None,
    limit: int = 50,
    offset: int = 0,
) -> tuple[list[Contact], int]:
    stmt = select(Contact)
    if list_id:
        stmt = stmt.join(ContactListMember, ContactListMember.contact_id == Contact.id).where(
            ContactListMember.list_id == list_id
        )
    if status:
        stmt = stmt.where(Contact.status == status)
    if search:
        pattern = f"%{search.strip().lower()}%"
        stmt = stmt.where(
            func.lower(Contact.email).like(pattern)
            | func.lower(func.coalesce(Contact.first_name, "")).like(pattern)
            | func.lower(func.coalesce(Contact.last_name, "")).like(pattern)
            | func.lower(func.coalesce(Contact.company, "")).like(pattern)
        )

    stmt = stmt.order_by(Contact.created_at.desc())
    result = await db.execute(stmt)
    contacts = list(result.scalars().all())

    if tag:
        tag_lower = tag.strip().lower()
        contacts = [c for c in contacts if any(t.lower() == tag_lower for t in (c.tags or []))]

    total = len(contacts)
    return contacts[offset : offset + limit], total


async def create_contact(db: AsyncSession, payload: ContactCreate) -> Contact:
    normalized_email = payload.email.strip().lower()
    existing = await db.execute(select(Contact).where(Contact.email == normalized_email))
    if existing.scalar_one_or_none():
        raise ValueError(f"Contact with email {normalized_email} already exists")

    contact = Contact(
        email=normalized_email,
        first_name=payload.first_name,
        last_name=payload.last_name,
        company=payload.company,
        status=payload.status,
        tags=list(dict.fromkeys(t.strip() for t in payload.tags if t.strip())),
        custom_fields=payload.custom_fields,
    )
    db.add(contact)
    await db.flush()

    for lid in payload.list_ids:
        db.add(ContactListMember(list_id=lid, contact_id=contact.id))

    await db.commit()
    await db.refresh(contact)
    return contact


async def update_contact(db: AsyncSession, contact: Contact, payload: ContactUpdate) -> Contact:
    if payload.first_name is not None:
        contact.first_name = payload.first_name
    if payload.last_name is not None:
        contact.last_name = payload.last_name
    if payload.company is not None:
        contact.company = payload.company
    if payload.status is not None:
        contact.status = payload.status
        if payload.status == "unsubscribed" and not contact.unsubscribed_at:
            contact.unsubscribed_at = datetime.now(timezone.utc)
        elif payload.status == "subscribed":
            contact.unsubscribed_at = None
    if payload.tags is not None:
        contact.tags = list(dict.fromkeys(t.strip() for t in payload.tags if t.strip()))
    if payload.custom_fields is not None:
        contact.custom_fields = payload.custom_fields
    if payload.list_ids is not None:
        existing_links = await db.execute(
            select(ContactListMember).where(ContactListMember.contact_id == contact.id)
        )
        for link in existing_links.scalars().all():
            await db.delete(link)
        await db.flush()
        for lid in payload.list_ids:
            db.add(ContactListMember(list_id=lid, contact_id=contact.id))

    await db.commit()
    await db.refresh(contact)
    return contact


async def import_contacts_csv(
    db: AsyncSession,
    raw_bytes: bytes,
    *,
    list_id: Optional[UUID] = None,
) -> dict[str, Any]:
    parsed = parse_contacts_csv(raw_bytes)
    created_contacts: list[Contact] = []
    updated_count = 0

    for row in parsed["valid"]:
        existing_res = await db.execute(select(Contact).where(Contact.email == row["email"]))
        contact = existing_res.scalar_one_or_none()
        if contact:
            contact.first_name = row["first_name"] or contact.first_name
            contact.last_name = row["last_name"] or contact.last_name
            contact.company = row["company"] or contact.company
            merged_tags = list(dict.fromkeys((contact.tags or []) + row["tags"]))
            contact.tags = merged_tags
            contact.custom_fields = {**(contact.custom_fields or {}), **row["custom_fields"]}
            updated_count += 1
        else:
            contact = Contact(
                email=row["email"],
                first_name=row["first_name"],
                last_name=row["last_name"],
                company=row["company"],
                tags=row["tags"],
                custom_fields=row["custom_fields"],
                status="subscribed",
            )
            db.add(contact)
            await db.flush()
            created_contacts.append(contact)

        if list_id:
            link_res = await db.execute(
                select(ContactListMember).where(
                    ContactListMember.list_id == list_id,
                    ContactListMember.contact_id == contact.id,
                )
            )
            if not link_res.scalar_one_or_none():
                db.add(ContactListMember(list_id=list_id, contact_id=contact.id))

    await db.commit()
    return {
        "imported": len(created_contacts),
        "updated": updated_count,
        "invalid_count": len(parsed["invalid"]),
        "invalid_rows": parsed["invalid"][:25],
        "created_contacts": created_contacts,
    }


async def export_contacts_csv(db: AsyncSession, list_id: Optional[UUID] = None) -> str:
    contacts, _ = await list_contacts(db, list_id=list_id, limit=10000, offset=0)
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["email", "first_name", "last_name", "company", "status", "tags", "created_at"])
    for c in contacts:
        writer.writerow([
            sanitize_cell(c.email),
            sanitize_cell(c.first_name or ""),
            sanitize_cell(c.last_name or ""),
            sanitize_cell(c.company or ""),
            sanitize_cell(c.status),
            sanitize_cell(",".join(c.tags or [])),
            c.created_at.isoformat(),
        ])
    return buf.getvalue()
