from datetime import date
from typing import Any

from pydantic import BaseModel, Field


class OverviewStats(BaseModel):
    resume_count: int
    job_count: int
    match_count: int
    average_match_score: float | None
    application_count: int
    interview_count: int
    offered_count: int
    rejected_count: int
    metric_notes: dict[str, str] = Field(default_factory=dict)


class NamedCount(BaseModel):
    name: str
    value: int


class TrendPoint(BaseModel):
    date: str
    value: int


class ApplicationAnalytics(BaseModel):
    total: int
    status_distribution: list[NamedCount]
    daily_trend: list[TrendPoint]
    company_distribution: list[NamedCount]
    channel_distribution: list[NamedCount]
    interviewing_count: int
    offered_count: int
    rejected_count: int
    offer_conversion_rate: float | None
    interview_conversion_rate: float | None
    denominator_notes: dict[str, str] = Field(default_factory=dict)


class MatchingAnalytics(BaseModel):
    match_count: int
    average_score: float | None
    high_match_count: int
    level_distribution: list[NamedCount]
    recent_trend: list[TrendPoint]
    top_matched_skills: list[NamedCount]
    metric_notes: dict[str, str] = Field(default_factory=dict)


class InterviewAnalytics(BaseModel):
    interview_count: int
    submitted_count: int
    type_distribution: list[NamedCount]
    answer_count: int
    evaluated_count: int
    daily_trend: list[TrendPoint]
    metric_notes: dict[str, str] = Field(default_factory=dict)


class TrendsBundle(BaseModel):
    application_trend: list[TrendPoint]
    match_trend: list[TrendPoint]
    interview_trend: list[TrendPoint]
    funnel: list[NamedCount]
    status_pie: list[NamedCount]
    match_level_pie: list[NamedCount]
    range_start: date | None = None
    range_end: date | None = None
    extra: dict[str, Any] = Field(default_factory=dict)
