from datetime import date, datetime

from pydantic import BaseModel, Field


APPLICATION_STATUSES = [
    "pending",
    "applied",
    "screening",
    "written_test",
    "interviewing",
    "offered",
    "rejected",
    "withdrawn",
]


class ApplicationCreate(BaseModel):
    job_id: int | None = None
    resume_id: int | None = None
    company_name: str = Field(min_length=1, max_length=200)
    job_title: str = Field(min_length=1, max_length=200)
    location: str | None = Field(default=None, max_length=100)
    salary_text: str | None = Field(default=None, max_length=100)
    channel: str | None = Field(default=None, max_length=100)
    apply_date: date | None = None
    status: str = Field(default="pending")
    notes: str | None = None


class ApplicationUpdate(BaseModel):
    job_id: int | None = None
    resume_id: int | None = None
    company_name: str | None = Field(default=None, min_length=1, max_length=200)
    job_title: str | None = Field(default=None, min_length=1, max_length=200)
    location: str | None = None
    salary_text: str | None = None
    channel: str | None = None
    apply_date: date | None = None
    notes: str | None = None


class ApplicationStatusUpdate(BaseModel):
    status: str
    note: str | None = Field(default=None, max_length=255)


class ApplicationOut(BaseModel):
    id: int
    job_id: int | None = None
    resume_id: int | None = None
    company_name: str
    job_title: str
    location: str | None = None
    salary_text: str | None = None
    channel: str | None = None
    apply_date: date | None = None
    status: str
    notes: str | None = None
    created_at: datetime
    updated_at: datetime


class ApplicationListResponse(BaseModel):
    items: list[ApplicationOut]
    total: int
    page: int
    page_size: int


class StatusHistoryOut(BaseModel):
    id: int
    application_id: int
    from_status: str | None = None
    to_status: str
    note: str | None = None
    created_at: datetime


class BoardColumn(BaseModel):
    status: str
    label: str
    items: list[ApplicationOut]
