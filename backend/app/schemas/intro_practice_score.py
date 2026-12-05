"""Intro-practice P5/P5.3 100-point scoring schemas (separate from P4 report_json)."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field


DIM_KEYS = (
    "content",
    "structure",
    "fluency",
    "naturalness",
    "camera",
    "time",
)

DIM_MAX: dict[str, int] = {
    "content": 20,
    "structure": 15,
    "fluency": 20,
    "naturalness": 20,
    "camera": 15,
    "time": 10,
}

DIM_LABELS: dict[str, str] = {
    "content": "内容完整度",
    "structure": "逻辑与结构",
    "fluency": "口语化表达",
    "naturalness": "自然表达能力",
    "camera": "镜头与肢体表现",
    "time": "时间控制",
}

# P6 / Phase C: structured bonuses + oral/limb口径; retain P5.3.4 reliability gates.
SCORING_RULES_VERSION = "1.4"
DEFAULT_TARGET_DURATION_MS = 90_000

ScoreMode = Literal["full", "pro_rata", "invalid", "insufficient"]
ValidityStatus = Literal["valid", "invalid", "insufficient_data"]
EvidenceKind = Literal["presence", "absence", "metric"]


class IntroScoreDeduction(BaseModel):
    code: str = Field(..., max_length=64)
    title: str = Field(..., max_length=200)
    points: float = Field(..., ge=0)
    evidence: str = Field("", max_length=2000)
    evidence_id: str | None = Field(default=None, max_length=128)
    evidence_kind: EvidenceKind = "presence"
    checked_for: str | None = Field(default=None, max_length=200)
    start_ms: int | None = None
    end_ms: int | None = None
    suggestion: str = Field("", max_length=1000)
    source: Literal["rule", "llm"] = "rule"


class IntroScoreBonus(BaseModel):
    code: str = Field(..., max_length=64)
    title: str = Field(..., max_length=200)
    points: float = Field(..., ge=0)
    evidence: str = Field("", max_length=2000)
    evidence_id: str | None = Field(default=None, max_length=128)
    evidence_kind: EvidenceKind = "presence"
    checked_for: str | None = Field(default=None, max_length=200)
    start_ms: int | None = None
    end_ms: int | None = None
    suggestion: str = Field("", max_length=1000)
    source: Literal["rule", "llm"] = "rule"


class IntroScoreDimension(BaseModel):
    score: float = Field(..., ge=0)
    max_score: float = Field(..., gt=0)
    assessable: bool = True
    unavailable_reason: str | None = None
    deductions: list[IntroScoreDeduction] = Field(default_factory=list)
    bonuses: list[IntroScoreBonus] = Field(default_factory=list)
    # P5.3: distinguish data-present vs evidence-sufficient vs score-valid.
    evidence_sufficient: bool = True
    scoring_basis: str | None = None
    positive_notes: list[str] = Field(default_factory=list)


class IntroScoreCoverage(BaseModel):
    assessable_dimensions: int
    total_dimensions: int = 6
    ratio: float = Field(..., ge=0, le=1)


class IntroPracticeScore(BaseModel):
    version: str = "1.4"
    rules_version: str = SCORING_RULES_VERSION
    # Display score: full-sum when all dims assessable; else pro-rata / invalid / insufficient.
    overall_score: float = Field(..., ge=0, le=100)
    total_score: float = Field(..., ge=0, le=100)
    max_score: float = 100
    raw_score: float = Field(..., ge=0)
    raw_max: float = Field(..., ge=0)
    score_mode: ScoreMode = "full"
    dimensions: dict[str, IntroScoreDimension]
    coverage: IntroScoreCoverage
    meta: dict[str, Any] = Field(default_factory=dict)


class IntroPracticeScoreRequest(BaseModel):
    """Optional target duration for time dimension (ms)."""

    target_duration_ms: int | None = Field(
        default=None,
        ge=15_000,
        le=600_000,
        description="Target self-intro length in ms; default 90000 when omitted.",
    )


class IntroScoreHistoryItem(BaseModel):
    id: int
    title: str
    created_at: datetime
    overall_score: float | None = None
    score_mode: str | None = None
    rules_version: str | None = None
    coverage_ratio: float | None = None
    assessable_dimensions: int | None = None
    raw_score: float | None = None
    raw_max: float | None = None
    dimensions: dict[str, float] | None = None
    comparable: bool = False
    validity_status: str | None = None


class IntroScoreHistoryResponse(BaseModel):
    items: list[IntroScoreHistoryItem]
    total: int


class IntroScoreCompareResponse(BaseModel):
    current_id: int
    previous_id: int | None = None
    comparable: bool = False
    reason: str | None = None
    current_score: float | None = None
    previous_score: float | None = None
    score_delta: float | None = None
    score_mode_current: str | None = None
    score_mode_previous: str | None = None
    rules_version: str | None = None
    dimension_deltas: dict[str, float | None] = Field(default_factory=dict)
    repeated_codes: list[str] = Field(default_factory=list)
    improved_codes: list[str] = Field(default_factory=list)
    new_codes: list[str] = Field(default_factory=list)
    history: list[IntroScoreHistoryItem] = Field(default_factory=list)
