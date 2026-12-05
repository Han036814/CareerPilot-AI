from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field, model_validator


class IntroPracticeCreate(BaseModel):
    resume_id: int | None = None
    job_id: int | None = None
    title: str | None = Field(default=None, max_length=200)


# Client PUT whitelist (session meta / local flags). Server-owned JSON is forbidden.
# score_json → POST /{id}/score only; report_json → POST /{id}/analyze only.
# expression_json → POST /{id}/analyze-audio only (P5.3.4).
INTRO_PRACTICE_PUT_FORBIDDEN_FIELDS = frozenset(
    {"score_json", "report_json", "expression_json"}
)


class IntroPracticeUpdate(BaseModel):
    title: str | None = Field(default=None, max_length=200)
    status: str | None = Field(default=None, max_length=32)
    duration_ms: int | None = None
    transcript_text: str | None = None
    behavior_events_json: str | None = None
    local_video_kept: bool | None = None

    @model_validator(mode="before")
    @classmethod
    def reject_server_owned_json_fields(cls, data: Any) -> Any:
        """Reject client writes to server-owned JSON fields via PUT."""
        if isinstance(data, dict):
            present = sorted(k for k in INTRO_PRACTICE_PUT_FORBIDDEN_FIELDS if k in data)
            if present:
                joined = "、".join(present)
                raise ValueError(
                    f"不允许通过 PUT 修改 {joined}，请使用评分、综合报告或语音分析专用接口"
                )
        return data


class IntroPracticeOut(BaseModel):
    id: int
    resume_id: int | None = None
    job_id: int | None = None
    title: str
    status: str
    duration_ms: int | None = None
    transcript_text: str | None = None
    expression_json: str | None = None
    behavior_events_json: str | None = None
    score_json: str | None = None
    report_json: str | None = None
    local_video_kept: bool = False
    resume_title: str = ""
    job_title: str = ""
    company_name: str = ""
    overall_score: float | None = None
    analysis_ready: bool = Field(
        default=False,
        description="True when score_json / report_json present (full AI report).",
    )
    expression_ready: bool = Field(
        default=False,
        description="True when ASR expression_json / transcript is present.",
    )
    expression: dict[str, Any] | None = None
    asr: dict[str, Any] | None = None
    behavior: dict[str, Any] | None = None
    report: dict[str, Any] | None = None
    score: dict[str, Any] | None = None
    created_at: datetime
    updated_at: datetime


class IntroPracticeListResponse(BaseModel):
    items: list[IntroPracticeOut]
    total: int
    page: int
    page_size: int


class IntroBehaviorEventIn(BaseModel):
    type: str = Field(..., min_length=1, max_length=64)
    start_ms: int = Field(..., ge=0)
    end_ms: int = Field(..., ge=0)
    duration_ms: int = Field(..., ge=0)
    count: int = Field(1, ge=1)
    severity: str = Field("medium", max_length=16)
    signals: dict[str, Any] = Field(default_factory=dict)
    evidence_level: str = Field("observed", max_length=32)
    suggestion: str | None = Field(default=None, max_length=500)


class IntroBehaviorCoverageIn(BaseModel):
    frames_total: int = Field(0, ge=0)
    valid_face_frames: int = Field(0, ge=0)
    coverage_ratio: float = Field(0, ge=0, le=1)
    gaze: dict[str, Any] | None = None
    hands: dict[str, Any] | None = None
    head_motion: dict[str, Any] | None = None


class IntroBehaviorEventsPayload(BaseModel):
    version: int = 1
    coverage: IntroBehaviorCoverageIn | None = None
    events: list[IntroBehaviorEventIn] = Field(default_factory=list)
    replace: bool = True
