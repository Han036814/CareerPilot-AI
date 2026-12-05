"""Pydantic models for intro-practice AI report (P4, no 100-point scoring)."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field, field_validator, model_validator


class IntroReportIssue(BaseModel):
    title: str = Field(..., min_length=1, max_length=200)
    description: str = Field("", max_length=2000)
    evidence: str = Field("", max_length=2000)
    start_ms: int | None = None
    end_ms: int | None = None
    severity: str = Field("medium", max_length=16)
    suggestion: str = Field("", max_length=1000)

    @field_validator("severity")
    @classmethod
    def _sev(cls, v: str) -> str:
        s = (v or "medium").strip().lower()
        if s not in {"low", "medium", "high"}:
            return "medium"
        return s

    @model_validator(mode="after")
    def _times(self) -> IntroReportIssue:
        if self.start_ms is not None and self.start_ms < 0:
            self.start_ms = None
        if self.end_ms is not None and self.end_ms < 0:
            self.end_ms = None
        if self.start_ms is not None and self.end_ms is not None and self.end_ms < self.start_ms:
            self.end_ms = None
            self.start_ms = None
        return self


class IntroReportContentAnalysis(BaseModel):
    strengths: list[str] = Field(default_factory=list)
    problems: list[IntroReportIssue] = Field(default_factory=list)
    missing_points: list[str] = Field(default_factory=list)
    suggestions: list[str] = Field(default_factory=list)


class IntroReportExpressionAnalysis(BaseModel):
    summary: str = ""
    problems: list[IntroReportIssue] = Field(default_factory=list)
    suggestions: list[str] = Field(default_factory=list)
    metrics_ref: dict[str, Any] | None = None


class IntroReportBehaviorEvent(BaseModel):
    type: str
    start_ms: int | None = None
    end_ms: int | None = None
    duration_ms: int | None = None
    count: int | None = None
    severity: str | None = None
    suggestion: str | None = None
    evidence_level: str | None = "observed"


class IntroReportBehaviorAnalysis(BaseModel):
    available: bool = False
    summary: str = ""
    events: list[IntroReportBehaviorEvent] = Field(default_factory=list)
    suggestions: list[str] = Field(default_factory=list)
    unavailable_reason: str | None = None


class IntroReportMatchBlock(BaseModel):
    available: bool = False
    strengths: list[str] = Field(default_factory=list)
    gaps: list[str] = Field(default_factory=list)
    suggestions: list[str] = Field(default_factory=list)
    unavailable_reason: str | None = None


class IntroPracticeReport(BaseModel):
    version: str = "1.0"
    overall_summary: str = ""
    content_analysis: IntroReportContentAnalysis = Field(default_factory=IntroReportContentAnalysis)
    expression_analysis: IntroReportExpressionAnalysis = Field(
        default_factory=IntroReportExpressionAnalysis
    )
    behavior_analysis: IntroReportBehaviorAnalysis = Field(
        default_factory=IntroReportBehaviorAnalysis
    )
    resume_match: IntroReportMatchBlock = Field(default_factory=IntroReportMatchBlock)
    job_match: IntroReportMatchBlock = Field(default_factory=IntroReportMatchBlock)
    action_plan: list[str] = Field(default_factory=list)
    meta: dict[str, Any] = Field(default_factory=dict)
