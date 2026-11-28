from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.api.deps import get_current_user, require_roles
from app.database.connection import get_db
from app.database.models import EmailTemplate, User
from app.schemas.schemas import EmailTemplateCreate, EmailTemplateOut, EmailTemplateUpdate
from app.utils.template_renderer import extract_variables

router = APIRouter(prefix="/api/templates", tags=["Templates"])


@router.get("", response_model=list[EmailTemplateOut])
async def list_templates(
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_user),
):
    res = await db.execute(select(EmailTemplate).order_by(EmailTemplate.created_at.desc()))
    return list(res.scalars().all())


@router.post("", response_model=EmailTemplateOut, status_code=status.HTTP_201_CREATED)
async def create_template(
    payload: EmailTemplateCreate,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_roles("admin", "editor")),
):
    variables = sorted(
        set(extract_variables(payload.subject) + extract_variables(payload.html_body))
    )
    tpl = EmailTemplate(
        name=payload.name.strip(),
        subject=payload.subject.strip(),
        html_body=payload.html_body,
        text_body=payload.text_body,
        category=payload.category,
        variables=variables,
    )
    db.add(tpl)
    await db.commit()
    await db.refresh(tpl)
    return tpl


@router.put("/{template_id}", response_model=EmailTemplateOut)
async def update_template(
    template_id: UUID,
    payload: EmailTemplateUpdate,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_roles("admin", "editor")),
):
    tpl = (await db.execute(select(EmailTemplate).where(EmailTemplate.id == template_id))).scalar_one_or_none()
    if not tpl:
        raise HTTPException(status_code=404, detail="Template not found")
    for field in ("name", "subject", "html_body", "text_body", "category"):
        val = getattr(payload, field)
        if val is not None:
            setattr(tpl, field, val)
    tpl.variables = sorted(set(extract_variables(tpl.subject) + extract_variables(tpl.html_body)))
    await db.commit()
    await db.refresh(tpl)
    return tpl


@router.delete("/{template_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_template(
    template_id: UUID,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_roles("admin", "editor")),
):
    tpl = (await db.execute(select(EmailTemplate).where(EmailTemplate.id == template_id))).scalar_one_or_none()
    if not tpl:
        raise HTTPException(status_code=404, detail="Template not found")
    await db.delete(tpl)
    await db.commit()
