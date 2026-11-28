from datetime import datetime
from typing import Any, Optional
from uuid import UUID
from pydantic import BaseModel, ConfigDict, EmailStr, Field


# --- Auth ---
class UserCreate(BaseModel):
    email: EmailStr
    full_name: str = Field(min_length=1, max_length=255)
    password: str = Field(min_length=8, max_length=128)
    role: str = Field(default="admin", pattern="^(admin|editor|viewer)$")


class UserLogin(BaseModel):
    email: EmailStr
    password: str


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    email: EmailStr
    full_name: str
    role: str
    is_active: bool
    created_at: datetime


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


# --- Workspace Settings ---
class WorkspaceSettingsOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    workspace_name: str
    from_name: str
    from_email: str
    reply_to_email: Optional[str] = None
    daily_send_quota: int
    rate_limit_per_sec: int
    track_opens: bool
    track_clicks: bool
    webhook_url: Optional[str] = None
    resend_configured: bool = False
    webhook_secret_configured: bool = False
    updated_at: datetime


class WorkspaceSettingsUpdate(BaseModel):
    workspace_name: Optional[str] = Field(default=None, min_length=1, max_length=255)
    from_name: Optional[str] = Field(default=None, min_length=1, max_length=255)
    from_email: Optional[EmailStr] = None
    reply_to_email: Optional[EmailStr] = None
    daily_send_quota: Optional[int] = Field(default=None, ge=1, le=1000000)
    rate_limit_per_sec: Optional[int] = Field(default=None, ge=1, le=100)
    track_opens: Optional[bool] = None
    track_clicks: Optional[bool] = None
    webhook_url: Optional[str] = None


# --- Contacts & Lists ---
class ContactBase(BaseModel):
    email: EmailStr
    first_name: Optional[str] = Field(default=None, max_length=150)
    last_name: Optional[str] = Field(default=None, max_length=150)
    company: Optional[str] = Field(default=None, max_length=255)
    status: str = Field(default="subscribed", pattern="^(subscribed|unsubscribed|bounced|complained)$")
    tags: list[str] = Field(default_factory=list)
    custom_fields: dict[str, Any] = Field(default_factory=dict)


class ContactCreate(ContactBase):
    list_ids: list[UUID] = Field(default_factory=list)


class ContactUpdate(BaseModel):
    first_name: Optional[str] = Field(default=None, max_length=150)
    last_name: Optional[str] = Field(default=None, max_length=150)
    company: Optional[str] = Field(default=None, max_length=255)
    status: Optional[str] = Field(default=None, pattern="^(subscribed|unsubscribed|bounced|complained)$")
    tags: Optional[list[str]] = None
    custom_fields: Optional[dict[str, Any]] = None
    list_ids: Optional[list[UUID]] = None


class ContactOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    email: EmailStr
    first_name: Optional[str] = None
    last_name: Optional[str] = None
    company: Optional[str] = None
    status: str
    tags: list[str]
    custom_fields: dict[str, Any]
    unsubscribed_at: Optional[datetime] = None
    bounced_at: Optional[datetime] = None
    complained_at: Optional[datetime] = None
    created_at: datetime
    updated_at: datetime


class ContactListCreate(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    description: Optional[str] = None


class ContactListUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=255)
    description: Optional[str] = None


class ContactListOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    name: str
    description: Optional[str] = None
    member_count: int = 0
    created_at: datetime
    updated_at: datetime


# --- Templates ---
class EmailTemplateCreate(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    subject: str = Field(min_length=1, max_length=500)
    html_body: str = Field(min_length=1)
    text_body: Optional[str] = None
    category: str = Field(default="general", max_length=100)


class EmailTemplateUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=255)
    subject: Optional[str] = Field(default=None, min_length=1, max_length=500)
    html_body: Optional[str] = None
    text_body: Optional[str] = None
    category: Optional[str] = None


class EmailTemplateOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    name: str
    subject: str
    html_body: str
    text_body: Optional[str] = None
    category: str
    variables: list[str]
    created_at: datetime
    updated_at: datetime


# --- Campaigns ---
class ManualRecipientInput(BaseModel):
    email: EmailStr
    variables: dict[str, Any] = Field(default_factory=dict)


class CampaignCreate(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    subject: str = Field(min_length=1, max_length=500)
    from_email: Optional[str] = Field(default=None, max_length=255)
    reply_to: Optional[EmailStr] = None
    html_body: str = Field(min_length=1)
    text_body: Optional[str] = None
    template_id: Optional[UUID] = None
    list_id: Optional[UUID] = None
    scheduled_at: Optional[datetime] = None
    manual_recipients: list[ManualRecipientInput] = Field(default_factory=list)


class CampaignUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=255)
    subject: Optional[str] = Field(default=None, min_length=1, max_length=500)
    from_email: Optional[str] = Field(default=None, max_length=255)
    reply_to: Optional[EmailStr] = None
    html_body: Optional[str] = None
    text_body: Optional[str] = None
    template_id: Optional[UUID] = None
    list_id: Optional[UUID] = None
    scheduled_at: Optional[datetime] = None
    status: Optional[str] = None


class CampaignSendRequest(BaseModel):
    confirm: bool = Field(default=False, description="Explicit confirmation required to send")
    scheduled_at: Optional[datetime] = None


class CampaignTestRequest(BaseModel):
    to_email: EmailStr
    variables: dict[str, Any] = Field(default_factory=dict)


class CampaignRecipientOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    email: EmailStr
    status: str
    resend_email_id: Optional[str] = None
    error_message: Optional[str] = None
    retry_count: int
    sent_at: Optional[datetime] = None
    delivered_at: Optional[datetime] = None
    opened_at: Optional[datetime] = None
    clicked_at: Optional[datetime] = None


class CampaignOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    name: str
    subject: str
    from_email: Optional[str] = None
    reply_to: Optional[str] = None
    html_body: str
    text_body: Optional[str] = None
    template_id: Optional[UUID] = None
    list_id: Optional[UUID] = None
    status: str
    scheduled_at: Optional[datetime] = None
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    total_recipients: int
    sent_count: int
    delivered_count: int
    failed_count: int
    bounced_count: int
    complained_count: int
    opened_count: int
    clicked_count: int
    unsubscribed_count: int
    created_at: datetime
    updated_at: datetime


# --- Automations ---
class WorkflowNode(BaseModel):
    id: str
    type: str = Field(pattern="^(trigger|delay|email|condition|end)$")
    label: str
    position: dict[str, float] = Field(default_factory=lambda: {"x": 100, "y": 100})
    config: dict[str, Any] = Field(default_factory=dict)


class WorkflowEdge(BaseModel):
    id: str
    source: str
    target: str
    label: Optional[str] = None


class AutomationCreate(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    description: Optional[str] = None
    trigger_type: str = Field(pattern="^(contact_added|tag_added|scheduled_date|manual)$")
    trigger_config: dict[str, Any] = Field(default_factory=dict)
    status: str = Field(default="draft", pattern="^(draft|active|paused)$")
    nodes: list[WorkflowNode] = Field(default_factory=list)
    edges: list[WorkflowEdge] = Field(default_factory=list)


class AutomationUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=255)
    description: Optional[str] = None
    trigger_type: Optional[str] = Field(default=None, pattern="^(contact_added|tag_added|scheduled_date|manual)$")
    trigger_config: Optional[dict[str, Any]] = None
    status: Optional[str] = Field(default=None, pattern="^(draft|active|paused)$")
    nodes: Optional[list[WorkflowNode]] = None
    edges: Optional[list[WorkflowEdge]] = None


class AutomationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    name: str
    description: Optional[str] = None
    trigger_type: str
    trigger_config: dict[str, Any]
    status: str
    nodes: list[dict[str, Any]]
    edges: list[dict[str, Any]]
    enrolled_count: int
    completed_count: int
    created_at: datetime
    updated_at: datetime


# --- Events & Audit Logs ---
class EmailEventOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    svix_id: Optional[str] = None
    event_type: str
    resend_email_id: Optional[str] = None
    campaign_id: Optional[UUID] = None
    contact_id: Optional[UUID] = None
    recipient_email: Optional[str] = None
    payload: dict[str, Any]
    occurred_at: datetime
    processed_at: datetime


class AuditLogOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    actor_email: Optional[str] = None
    action: str
    resource_type: str
    resource_id: Optional[str] = None
    details: dict[str, Any]
    ip_address: Optional[str] = None
    created_at: datetime
