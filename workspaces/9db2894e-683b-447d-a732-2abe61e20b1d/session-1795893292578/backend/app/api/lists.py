from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from app.api.deps import get_current_user, require_roles
from app.database.connection import get_db
from app.database.models import ContactList, ContactListMember, User
from app.schemas.schemas import ContactListCreate, ContactListOut, ContactListUpdate

router = APIRouter(prefix="/api/lists", tags=["Contact Lists"])


@router.get("", response_model=list[ContactListOut])
async def list_contact_lists(
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_user),
):
    lists = (await db.execute(select(ContactList).order_by(ContactList.created_at.desc()))).scalars().all()
    out: list[ContactListOut] = []
    for cl in lists:
        count = (
            await db.execute(
                select(func.count(ContactListMember.id)).where(ContactListMember.list_id == cl.id)
            )
        ).scalar() or 0
        out.append(
            ContactListOut(
                id=cl.id,
                name=cl.name,
                description=cl.description,
                member_count=count,
                created_at=cl.created_at,
                updated_at=cl.updated_at,
            )
        )
    return out


@router.post("", response_model=ContactListOut, status_code=status.HTTP_201_CREATED)
async def create_contact_list(
    payload: ContactListCreate,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_roles("admin", "editor")),
):
    existing = await db.execute(select(ContactList).where(ContactList.name == payload.name.strip()))
    if existing.scalar_one_or_none():
        raise HTTPException(status_code=400, detail="A contact list with this name already exists")
    cl = ContactList(name=payload.name.strip(), description=payload.description)
    db.add(cl)
    await db.commit()
    await db.refresh(cl)
    return ContactListOut(
        id=cl.id,
        name=cl.name,
        description=cl.description,
        member_count=0,
        created_at=cl.created_at,
        updated_at=cl.updated_at,
    )


@router.put("/{list_id}", response_model=ContactListOut)
async def update_contact_list(
    list_id: UUID,
    payload: ContactListUpdate,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_roles("admin", "editor")),
):
    cl = (await db.execute(select(ContactList).where(ContactList.id == list_id))).scalar_one_or_none()
    if not cl:
        raise HTTPException(status_code=404, detail="Contact list not found")
    if payload.name is not None:
        cl.name = payload.name.strip()
    if payload.description is not None:
        cl.description = payload.description
    await db.commit()
    await db.refresh(cl)
    count = (
        await db.execute(select(func.count(ContactListMember.id)).where(ContactListMember.list_id == cl.id))
    ).scalar() or 0
    return ContactListOut(
        id=cl.id,
        name=cl.name,
        description=cl.description,
        member_count=count,
        created_at=cl.created_at,
        updated_at=cl.updated_at,
    )


@router.delete("/{list_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_contact_list(
    list_id: UUID,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_roles("admin", "editor")),
):
    cl = (await db.execute(select(ContactList).where(ContactList.id == list_id))).scalar_one_or_none()
    if not cl:
        raise HTTPException(status_code=404, detail="Contact list not found")
    await db.delete(cl)
    await db.commit()
