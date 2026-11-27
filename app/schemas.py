from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict


class LeadOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    business_slug: str
    name: str | None
    phone: str
    email: str | None
    interest: str | None
    budget: str | None
    timeline: str | None
    location: str | None
    notes: str | None
    status: str
    crm_status: str
    crm_external_id: str | None
    crm_error: str | None
    created_at: datetime
    qualified_at: datetime | None


class LeadStatusUpdate(BaseModel):
    status: str  # collecting | qualified | contacted | won | lost


class HandoffOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    phone: str
    profile_name: str | None
    last_seen_at: datetime


class StatsOut(BaseModel):
    customers: int
    messages: int
    leads_by_status: dict[str, int]


# ------------------------------------------------------------------ accounts & tenant API
from decimal import Decimal  # noqa: E402

from pydantic import Field, field_validator  # noqa: E402

from .services.lead_logic import LEAD_FIELDS  # noqa: E402
from .services.templates import CATEGORIES  # noqa: E402


class SignupIn(BaseModel):
    email: str = Field(max_length=254)
    password: str = Field(min_length=8, max_length=200)


class TokenOut(BaseModel):
    token: str
    email: str


class BusinessIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    category: str = "other"
    persona: str = Field(default="", max_length=6000)
    greeting: str = Field(default="", max_length=600)
    currency: str = Field(default="INR", max_length=8)
    required_lead_fields: list[str] | None = None  # None -> defaults for the category
    lead_hints: dict[str, str] | None = None
    staff_whatsapp: str | None = Field(default=None, max_length=40)
    crm_webhook_url: str | None = Field(default=None, max_length=500)

    @field_validator("category")
    @classmethod
    def _category(cls, v: str) -> str:
        if v not in CATEGORIES:
            raise ValueError(f"category must be one of {list(CATEGORIES)}")
        return v

    @field_validator("required_lead_fields")
    @classmethod
    def _fields(cls, v):
        if v is None:
            return v
        bad = [f for f in v if f not in LEAD_FIELDS]
        if bad or not v:
            raise ValueError(f"choose from {list(LEAD_FIELDS)}")
        return list(dict.fromkeys(v))

    @field_validator("lead_hints")
    @classmethod
    def _hints(cls, v):
        if v is None:
            return v
        return {k: s[:200] for k, s in v.items() if k in LEAD_FIELDS}

    @field_validator("crm_webhook_url")
    @classmethod
    def _url(cls, v):
        if v and not v.startswith("https://"):
            raise ValueError("CRM webhook must be an https:// URL")
        return v or None


class BusinessOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    slug: str
    name: str
    category: str
    persona: str
    greeting: str
    currency: str
    required_lead_fields: list[str]
    lead_hints: dict[str, str]
    whatsapp_number: str | None
    staff_whatsapp: str | None
    crm_webhook_url: str | None
    has_twilio: bool
    created_at: datetime


class TwilioIn(BaseModel):
    account_sid: str = Field(max_length=64)
    auth_token: str = Field(max_length=128)
    whatsapp_number: str = Field(max_length=40)


class FaqIn(BaseModel):
    question: str = Field(min_length=2, max_length=500)
    answer: str = Field(min_length=1, max_length=2000)
    keywords: str = Field(default="", max_length=255)


class FaqOut(FaqIn):
    model_config = ConfigDict(from_attributes=True)

    id: int


class ProductIn(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    description: str = Field(default="", max_length=1500)
    category: str = Field(default="", max_length=60)
    tags: str = Field(default="", max_length=255)
    price: Decimal | None = Field(default=None, ge=0, max_digits=14, decimal_places=2)
    url: str | None = Field(default=None, max_length=500)
    available: bool = True


class ProductOut(ProductIn):
    model_config = ConfigDict(from_attributes=True)

    id: int


class ChatIn(BaseModel):
    message: str = Field(min_length=1, max_length=1000)
    session: str | None = Field(default=None, max_length=40)


class ChatOut(BaseModel):
    session: str
    replies: list[str]
    handoff: bool
    lead: dict | None


class ConversationOut(BaseModel):
    id: int
    phone: str
    profile_name: str | None
    handoff: bool
    last_seen_at: datetime
    last_message: str
    last_role: str | None


class MessageOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    role: str
    content: str
    created_at: datetime
