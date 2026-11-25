from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class MatchCreateRequest(BaseModel):
    resume_id: int
    job_id: int


class DimensionScore(BaseModel):
    key: str
    label: str
    score: float
    max_score: float = 100.0
    weight: float
    weighted_score: float
    summary: str
    evidence: list[str] = Field(default_factory=list)
    gaps: list[str] = Field(default_factory=list)
    status: str = "ok"  # ok | insufficient_info | partial


class SkillEvidence(BaseModel):
    skill: str
    canonical: str
    matched: bool
    sources: list[str] = Field(default_factory=list)
    note: str = ""


class SkillGapReport(BaseModel):
    required_total: int
    evidenced_count: int
    missing_count: int
    coverage_rate: float
    possessed: list[SkillEvidence] = Field(default_factory=list)
    missing_required: list[SkillEvidence] = Field(default_factory=list)
    nice_to_have_covered: list[SkillEvidence] = Field(default_factory=list)
    nice_to_have_missing: list[SkillEvidence] = Field(default_factory=list)
    needs_manual_confirm: list[SkillEvidence] = Field(default_factory=list)
    learning_suggestions: list[str] = Field(default_factory=list)
    disclaimer: str


class MatchReport(BaseModel):
    total_score: float
    match_level: str
    dimensions: list[DimensionScore]
    matched_skills: list[str]
    missing_skills: list[str]
    advantages: list[str]
    disadvantages: list[str]
    suggestions: list[str]
    skill_gap: SkillGapReport
    algorithm_version: str
    weights: dict[str, float]
    disclaimer: str


class MatchRecordOut(BaseModel):
    id: int
    resume_id: int
    job_id: int
    resume_title: str = ""
    job_title: str = ""
    company_name: str = ""
    total_score: float
    match_level: str
    algorithm_version: str
    created_at: datetime


class MatchDetailOut(BaseModel):
    id: int
    resume_id: int
    job_id: int
    resume_title: str = ""
    job_title: str = ""
    company_name: str = ""
    total_score: float
    match_level: str
    report: MatchReport
    algorithm_version: str
    weights: dict[str, float]
    created_at: datetime
    # snapshots available for audit (optional expose)
    resume_snapshot: dict[str, Any] | None = None
    job_snapshot: dict[str, Any] | None = None


class MatchListResponse(BaseModel):
    items: list[MatchRecordOut]
    total: int
    page: int
    page_size: int
