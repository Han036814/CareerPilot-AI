from datetime import datetime
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, Field


class AdminOverviewOut(BaseModel):
    kpis: dict[str, Any]
    trend: dict[str, Any]
    plan_mix: list[dict[str, Any]]
    models: list[dict[str, Any]]
    health: dict[str, Any]
    activity: list[dict[str, Any]] = Field(default_factory=list)


class AdminUserOut(BaseModel):
    id: int
    nickname: str
    email: str
    plan_code: str
    plan_name: str
    status: str
    is_active: bool
    role: str
    resume_count: int = 0
    call_count: int = 0
    registered_at: datetime | None = None
    last_active_at: datetime | None = None


class AdminUserListOut(BaseModel):
    items: list[AdminUserOut]
    total: int
    page: int
    page_size: int


class AdminUserPatch(BaseModel):
    is_active: bool | None = None
    plan_code: str | None = None
    subscription_status: str | None = None
    reset_password: str | None = Field(default=None, min_length=6, max_length=72)


class PlanOut(BaseModel):
    id: int
    code: str
    name: str
    price_month: int
    price_year: int
    price_label: str
    period_label: str
    quota: int
    resume_limit: int
    features: list[str] = Field(default_factory=list)
    status: str
    sort_order: int
    user_count: int = 0
    updated_at: datetime | None = None


class PlanCreate(BaseModel):
    code: str = Field(min_length=1, max_length=64)
    name: str = Field(min_length=1, max_length=100)
    price_month: int = 0
    price_year: int = 0
    price_label: str = "¥0"
    period_label: str = "—"
    quota: int = 60
    resume_limit: int = 3
    features: list[str] = Field(default_factory=list)
    status: str = "启用"
    sort_order: int = 0


class PlanPatch(BaseModel):
    name: str | None = None
    price_month: int | None = None
    price_year: int | None = None
    price_label: str | None = None
    period_label: str | None = None
    quota: int | None = None
    resume_limit: int | None = None
    features: list[str] | None = None
    status: str | None = None
    sort_order: int | None = None


class AiUsageOut(BaseModel):
    id: int
    request_id: str | None = None
    user_label: str
    feature: str
    model: str
    tokens: int
    latency_ms: int
    cost: float
    status: str
    created_at: datetime


class AiUsageListOut(BaseModel):
    items: list[AiUsageOut]
    total: int
    page: int
    page_size: int
    kpis: dict[str, Any] = Field(default_factory=dict)


class AiCostsOut(BaseModel):
    by_model: list[dict[str, Any]]
    total_cost: float
    total_calls: int


class AiLimitsOut(BaseModel):
    free_rpm: int = 20
    pro_rpm: int = 60
    max_rpm: int = 120
    free_concurrency: int = 1
    pro_concurrency: int = 3
    max_concurrency: int = 5


class AiLimitsPatch(BaseModel):
    free_rpm: int | None = None
    pro_rpm: int | None = None
    max_rpm: int | None = None
    free_concurrency: int | None = None
    pro_concurrency: int | None = None
    max_concurrency: int | None = None


class AuditLogOut(BaseModel):
    id: int
    category: str
    actor: str
    action: str
    target: str | None = None
    ip: str | None = None
    device: str | None = None
    status: str
    created_at: datetime


class AuditLogListOut(BaseModel):
    items: list[AuditLogOut]
    total: int
    page: int
    page_size: int
    risk_stats: dict[str, int] = Field(default_factory=dict)


class FeedbackOut(BaseModel):
    id: int
    user_label: str
    feedback_type: str
    content: str
    rating: int | None = None
    status: str
    reply: str | None = None
    handled_by: str | None = None
    handled_at: datetime | None = None
    created_at: datetime


class FeedbackListOut(BaseModel):
    items: list[FeedbackOut]
    total: int
    page: int
    page_size: int


class FeedbackPatch(BaseModel):
    status: str | None = None
    reply: str | None = None
