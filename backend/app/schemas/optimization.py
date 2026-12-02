from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field

from app.schemas.resume import ResumeStructuredContent


class OptimizationCreateRequest(BaseModel):
    job_id: int
    match_id: int | None = None
    focus: str | None = None


class SectionSuggestion(BaseModel):
    section: str
    title: str
    original: str
    suggestion: str
    candidate: str
    rules_applied: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


class OptimizationOut(BaseModel):
    id: int
    resume_id: int
    job_id: int
    match_id: int | None = None
    status: str
    method: str
    focus: str | None = None
    original_content: ResumeStructuredContent
    suggestions: list[SectionSuggestion]
    optimized_content: ResumeStructuredContent
    applied_version_number: int | None = None
    disclaimer: str
    created_at: datetime
    updated_at: datetime


class OptimizationUpdateRequest(BaseModel):
    optimized_content: ResumeStructuredContent
    suggestions: list[SectionSuggestion] | None = None


class OptimizationApplyRequest(BaseModel):
    change_note: str | None = Field(default="应用规则化简历优化", max_length=255)
