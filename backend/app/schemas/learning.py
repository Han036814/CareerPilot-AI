from datetime import date, datetime
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, Field, field_validator


class LearningPathCreate(BaseModel):
    name: str | None = Field(default=None, max_length=200)
    resume_id: int
    job_id: int
    gap_analysis_id: int | None = None
    start_date: date | None = None
    end_date: date | None = None
    daily_minutes: int = Field(default=60, ge=15, le=480)
    intensity: str = Field(default="medium")  # light | medium | intense
    learning_goal: str | None = Field(default=None, max_length=500)


class LearningPathUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    daily_minutes: int | None = Field(default=None, ge=15, le=480)
    intensity: str | None = None
    start_date: date | None = None
    end_date: date | None = None


class LearningTaskUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = None
    learning_goal: str | None = None
    estimated_minutes: int | None = Field(default=None, ge=15, le=600)
    notes: str | None = None
    sort_order: int | None = Field(default=None, ge=1)


class LearningRecordCreate(BaseModel):
    study_date: date | None = None
    duration_minutes: int = Field(default=30, ge=1, le=720)
    notes: str | None = None
    outcome: str | None = None
    self_rating: int | None = Field(default=None, ge=1, le=5)
    practice_url: str | None = None

    @field_validator("practice_url")
    @classmethod
    def validate_url(cls, v: str | None) -> str | None:
        if v is None or v.strip() == "":
            return None
        v = v.strip()
        if not (v.startswith("http://") or v.startswith("https://")):
            raise ValueError("实践链接必须是 http/https URL")
        if len(v) > 512:
            raise ValueError("URL 过长")
        return v


class LearningResourceCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    resource_type: str = Field(default="link", max_length=64)
    category: str | None = None
    url: str | None = None
    description: str | None = None
    task_id: int | None = None
    is_favorite: bool = False

    @field_validator("url")
    @classmethod
    def validate_url(cls, v: str | None) -> str | None:
        if v is None or v.strip() == "":
            return None
        v = v.strip()
        if not (v.startswith("http://") or v.startswith("https://")):
            raise ValueError("资源链接必须是 http/https URL")
        return v


class LearningResourceUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    resource_type: str | None = None
    category: str | None = None
    url: str | None = None
    description: str | None = None
    is_favorite: bool | None = None

    @field_validator("url")
    @classmethod
    def validate_url(cls, v: str | None) -> str | None:
        if v is None or v.strip() == "":
            return None
        v = v.strip()
        if not (v.startswith("http://") or v.startswith("https://")):
            raise ValueError("资源链接必须是 http/https URL")
        return v


class LearningTaskOut(BaseModel):
    id: int
    path_id: int
    title: str
    skill_name: str
    skill_canonical: str
    description: str | None
    learning_goal: str | None
    sort_order: int
    priority: str
    estimated_minutes: int
    actual_minutes: int
    completion_criteria: str | None
    resources: list[dict[str, Any]] = Field(default_factory=list)
    status: str
    notes: str | None
    started_at: datetime | None
    completed_at: datetime | None
    depends_on_task_ids: list[int] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime


class LearningPathOut(BaseModel):
    id: int
    name: str
    job_id: int | None
    resume_id: int | None
    gap_analysis_id: int | None
    start_date: date | None
    end_date: date | None
    daily_minutes: int
    intensity: str
    total_tasks: int
    completed_tasks: int
    progress_percent: float
    status: str
    plan_source: str
    disclaimer: str
    created_at: datetime
    updated_at: datetime


class LearningPathDetail(LearningPathOut):
    tasks: list[LearningTaskOut] = Field(default_factory=list)
    dependency_warnings: list[str] = Field(default_factory=list)


class LearningRecordOut(BaseModel):
    id: int
    task_id: int
    path_id: int
    study_date: date
    duration_minutes: int
    notes: str | None
    outcome: str | None
    self_rating: int | None
    practice_url: str | None
    created_at: datetime


class LearningResourceOut(BaseModel):
    id: int
    task_id: int | None
    name: str
    resource_type: str
    category: str | None
    url: str | None
    description: str | None
    source: str
    is_favorite: bool
    created_at: datetime
    updated_at: datetime


class TaskCompleteResult(BaseModel):
    task: LearningTaskOut
    path: LearningPathOut
    confirm_skill_hint: str = (
        "任务已完成。系统不会自动将技能标记为「已掌握」。"
        "如需确认掌握，请前往技能画像主动确认。"
    )


class LearningAnalyticsOverview(BaseModel):
    total_minutes: int
    completed_tasks: int
    learning_tasks: int
    pending_tasks: int
    skipped_tasks: int
    active_paths: int
    completed_paths: int
    metric_notes: dict[str, str] = Field(default_factory=dict)


class LearningTrends(BaseModel):
    weekly_minutes: list[dict[str, Any]] = Field(default_factory=list)
    task_completion_trend: list[dict[str, Any]] = Field(default_factory=list)
    path_progress: list[dict[str, Any]] = Field(default_factory=list)


class LearningSkillGrowth(BaseModel):
    category_growth: list[dict[str, Any]] = Field(default_factory=list)
    confirmed_skills: int
    learning_skills: int


class LearningProgressBundle(BaseModel):
    overview: LearningAnalyticsOverview
    trends: LearningTrends
    skills: LearningSkillGrowth
