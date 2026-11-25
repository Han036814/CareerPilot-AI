from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field, field_validator


SKILL_CATEGORIES = [
    "programming_language",
    "backend",
    "frontend",
    "database",
    "devtools",
    "devops",
    "testing",
    "project_mgmt",
    "soft_skill",
    "other",
]

SKILL_STATUSES = ["evidenced", "confirmed", "learning", "to_learn", "insufficient"]
# Statuses allowed when creating a skill (confirmed only via /confirm)
SKILL_CREATE_STATUSES = ["evidenced", "learning", "to_learn", "insufficient"]
SKILL_SOURCES = [
    "resume_extracted",
    "job_match",
    "user_confirmed",
    "learning_completed",
    "user_manual",
]

CATEGORY_LABELS = {
    "programming_language": "编程语言",
    "backend": "后端开发",
    "frontend": "前端开发",
    "database": "数据库",
    "devtools": "开发工具",
    "devops": "运维与部署",
    "testing": "测试技术",
    "project_mgmt": "项目管理",
    "soft_skill": "软技能",
    "other": "其他",
}

STATUS_LABELS = {
    "evidenced": "简历已体现",
    "confirmed": "用户已确认",
    "learning": "学习中",
    "to_learn": "待学习",
    "insufficient": "信息不足",
}


class SkillCreate(BaseModel):
    skill_name: str = Field(min_length=1, max_length=100)
    category: str = Field(default="other")
    status: str = Field(default="to_learn")
    note: str | None = Field(default=None, max_length=500)
    resume_id: int | None = None
    job_id: int | None = None

    @field_validator("status")
    @classmethod
    def reject_confirmed_on_create(cls, v: str) -> str:
        if v == "confirmed":
            raise ValueError("不能通过创建直接设为已确认掌握，请先创建后再调用确认掌握接口")
        if v not in SKILL_CREATE_STATUSES:
            raise ValueError(f"无效技能状态，创建仅允许: {', '.join(SKILL_CREATE_STATUSES)}")
        return v


class SkillUpdate(BaseModel):
    skill_name: str | None = Field(default=None, min_length=1, max_length=100)
    category: str | None = None
    status: str | None = None
    note: str | None = Field(default=None, max_length=500)
    # confirmed elevation is rejected in SkillService.update (HTTP 400)


class SkillConfirmRequest(BaseModel):
    note: str | None = Field(default=None, max_length=500)


class SkillOut(BaseModel):
    id: int
    skill_name: str
    skill_canonical: str
    category: str
    category_label: str = ""
    status: str
    status_label: str = ""
    source: str
    resume_id: int | None = None
    job_id: int | None = None
    note: str | None = None
    created_at: datetime
    updated_at: datetime


class SkillHistoryOut(BaseModel):
    id: int
    user_skill_id: int | None
    skill_canonical: str
    from_status: str | None
    to_status: str
    from_source: str | None
    to_source: str | None
    note: str | None
    created_at: datetime


class SkillOverview(BaseModel):
    total: int
    evidenced_count: int
    confirmed_count: int
    learning_count: int
    to_learn_count: int
    insufficient_count: int
    category_distribution: list[dict[str, Any]] = Field(default_factory=list)
    recent_learning: list[SkillOut] = Field(default_factory=list)
    metric_notes: dict[str, str] = Field(default_factory=dict)


class SyncFromResumeRequest(BaseModel):
    resume_id: int


class SyncFromResumeResult(BaseModel):
    resume_id: int
    created: int
    updated: int
    skipped: int
    skills: list[SkillOut] = Field(default_factory=list)
    message: str = "仅将简历中出现的技能标记为「简历已体现」，不会自动认定为已掌握。"


class GapAnalysisCreate(BaseModel):
    resume_id: int
    job_id: int
    match_id: int | None = None  # if omitted, creates a NEW Phase3 match record


class PrioritizedSkill(BaseModel):
    skill: str
    canonical: str
    category_bucket: str  # A | B | C | D
    status: str
    priority: str  # high | medium | low
    priority_reason: str
    why_learn: str
    source_jobs: list[str] = Field(default_factory=list)
    note: str = ""
    matched: bool = False
    sources: list[str] = Field(default_factory=list)


class GapAnalysisResult(BaseModel):
    evidenced: list[PrioritizedSkill] = Field(default_factory=list)  # A
    to_improve: list[PrioritizedSkill] = Field(default_factory=list)  # B
    insufficient: list[PrioritizedSkill] = Field(default_factory=list)  # C
    user_confirmed: list[PrioritizedSkill] = Field(default_factory=list)  # D
    learning_suggestions: list[str] = Field(default_factory=list)
    phase3_skill_gap: dict[str, Any] = Field(default_factory=dict)
    match_id: int | None = None
    match_total_score: float | None = None
    match_algorithm_version: str | None = None
    disclaimer: str = (
        "技能差距基于 Phase 3 rule-match-v1 结果；优先级与分类由 Phase 5 规则计算，非大模型生成。"
    )


class GapAnalysisOut(BaseModel):
    id: int
    resume_id: int
    job_id: int
    match_id: int | None
    algorithm_note: str
    result: GapAnalysisResult
    created_at: datetime
