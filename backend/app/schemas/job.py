from datetime import datetime

from pydantic import BaseModel, Field


class JobCreate(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    company_name: str = Field(min_length=1, max_length=200)
    industry: str | None = Field(default=None, max_length=100)
    location: str | None = Field(default=None, max_length=100)
    salary_min: int | None = Field(default=None, ge=0)
    salary_max: int | None = Field(default=None, ge=0)
    salary_negotiable: bool = False
    salary_text: str | None = Field(default=None, max_length=100)
    education_requirement: str | None = Field(default=None, max_length=64)
    years_min: int | None = Field(default=None, ge=0, le=50)
    years_max: int | None = Field(default=None, ge=0, le=50)
    years_text: str | None = Field(default=None, max_length=64)
    job_type: str = Field(default="全职", max_length=32)
    description: str | None = None
    responsibilities: str | None = None
    requirements: str | None = None
    required_skills: list[str] = Field(default_factory=list)
    nice_to_have_skills: list[str] = Field(default_factory=list)
    source: str | None = Field(default=None, max_length=100)
    raw_jd_text: str | None = None
    status: str = Field(default="active", max_length=32)


class JobUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    company_name: str | None = Field(default=None, min_length=1, max_length=200)
    industry: str | None = None
    location: str | None = None
    salary_min: int | None = Field(default=None, ge=0)
    salary_max: int | None = Field(default=None, ge=0)
    salary_negotiable: bool | None = None
    salary_text: str | None = None
    education_requirement: str | None = None
    years_min: int | None = Field(default=None, ge=0, le=50)
    years_max: int | None = Field(default=None, ge=0, le=50)
    years_text: str | None = None
    job_type: str | None = None
    description: str | None = None
    responsibilities: str | None = None
    requirements: str | None = None
    required_skills: list[str] | None = None
    nice_to_have_skills: list[str] | None = None
    source: str | None = None
    raw_jd_text: str | None = None
    status: str | None = None


class JobOut(BaseModel):
    id: int
    title: str
    company_name: str
    industry: str | None = None
    location: str | None = None
    salary_min: int | None = None
    salary_max: int | None = None
    salary_negotiable: bool
    salary_text: str | None = None
    education_requirement: str | None = None
    years_min: int | None = None
    years_max: int | None = None
    years_text: str | None = None
    job_type: str
    description: str | None = None
    responsibilities: str | None = None
    requirements: str | None = None
    required_skills: list[str] = Field(default_factory=list)
    nice_to_have_skills: list[str] = Field(default_factory=list)
    source: str | None = None
    raw_jd_text: str | None = None
    status: str
    is_favorite: bool
    created_at: datetime
    updated_at: datetime


class JobListResponse(BaseModel):
    items: list[JobOut]
    total: int
    page: int
    page_size: int


class JdExtractRequest(BaseModel):
    raw_jd_text: str = Field(min_length=1)


class JdExtractResult(BaseModel):
    """Rule-based JD field hints. User must confirm; uncertain fields stay empty."""

    title: str = ""
    company_name: str = ""
    location: str = ""
    education_requirement: str = ""
    years_text: str = ""
    required_skills: list[str] = Field(default_factory=list)
    nice_to_have_skills: list[str] = Field(default_factory=list)
    notes: list[str] = Field(default_factory=list)
    method: str = "rule-jd-extract-v1"
