from datetime import datetime

from pydantic import BaseModel, Field


# 「自我介绍」已迁至独立 intro-practice 模块；正式模拟面试禁止新建该类型（历史记录仍保留）。
INTERVIEW_TYPES = ["技术面试", "项目经验面试", "行为面试", "综合面试"]
DIFFICULTIES = ["初级", "中级", "高级"]


class InterviewCreate(BaseModel):
    resume_id: int
    job_id: int
    interview_type: str = Field(default="综合面试")
    difficulty: str = Field(default="中级")
    question_count: int = Field(default=5, ge=1, le=12)
    title: str | None = Field(default=None, max_length=200)


class FacialMetricPayload(BaseModel):
    """Phase 3.2 Face Blendshapes stats (optional nested under behavior)."""

    available: bool = False
    sample_count: int | None = None
    sample_ratio: float | None = None
    smile_mean: float | None = None
    smile_range: float | None = None
    brow_activity_mean: float | None = None
    brow_activity_range: float | None = None
    mouth_activity_mean: float | None = None
    mouth_activity_range: float | None = None
    blendshape_keys: list[str] | None = None


class QuestionBehaviorPayload(BaseModel):
    """Phase 3.0/3.2 per-question behavior contract (MediaPipe outputs only)."""

    status: str = Field(default="unavailable", description="ok | camera_off | unavailable")
    camera_on: bool = False
    frames: int | None = None
    look_down_ratio: float | None = None
    head_shake_count: int | None = None
    hand_ratio: float | None = None
    gesture_change_count: int | None = None
    facial: FacialMetricPayload | None = None


class AnswerSubmit(BaseModel):
    question_id: int
    answer_text: str = Field(min_length=0, max_length=10000)
    behavior: QuestionBehaviorPayload | None = None


class BehaviorQuestionMetric(BaseModel):
    """Session/report aggregate row. Nullable metrics = no valid detection for that question."""

    index: int
    status: str | None = None
    camera_on: bool | None = None
    look_down_ratio: float | None = None
    head_shake_count: int | None = None
    hand_ratio: float | None = None
    gesture_change_count: int | None = None
    frames: int | None = None
    question_id: int | None = None
    facial: FacialMetricPayload | None = None


class FacialSummaryPayload(BaseModel):
    available: bool = False
    question_count: int = 0
    sample_count_total: int | None = None
    sample_ratio_mean: float | None = None
    smile_mean: float | None = None
    smile_range_mean: float | None = None
    brow_activity_mean: float | None = None
    brow_activity_range_mean: float | None = None
    mouth_activity_mean: float | None = None
    mouth_activity_range_mean: float | None = None


class BehaviorReport(BaseModel):
    camera_on: bool = False
    has_behavior_metrics: bool | None = None
    has_facial_metrics: bool | None = None
    facial_summary: FacialSummaryPayload | None = None
    questions: list[BehaviorQuestionMetric] = Field(default_factory=list)


class BehaviorSaveRequest(BaseModel):
    question_id: int
    behavior: QuestionBehaviorPayload


class InterviewSubmitRequest(BaseModel):
    behavior: BehaviorReport | None = None


class QuestionOut(BaseModel):
    id: int
    sort_order: int
    question_type: str
    difficulty: str
    question_source: str
    content: str
    basis: str | None = None
    answer_text: str | None = None
    answered_at: datetime | None = None
    expression: dict | None = None
    behavior: dict | None = None


class InterviewOut(BaseModel):
    id: int
    resume_id: int | None = None
    job_id: int | None = None
    title: str
    interview_type: str
    difficulty: str
    question_count: int
    status: str
    evaluation_status: str
    question_source: str
    started_at: datetime | None = None
    submitted_at: datetime | None = None
    created_at: datetime
    updated_at: datetime
    resume_title: str = ""
    job_title: str = ""
    company_name: str = ""
    answered_count: int = 0


class InterviewDetail(InterviewOut):
    questions: list[QuestionOut] = Field(default_factory=list)
    disclaimer: str = "当前面试题与评价由规则引擎生成；结果会标注来源，不会伪称大模型输出。"
    evaluation: dict | None = None
    evaluation_message: str = ""


class InterviewListResponse(BaseModel):
    items: list[InterviewOut]
    total: int
    page: int
    page_size: int


class InterviewReport(BaseModel):
    interview: InterviewDetail
    completed_questions: int
    unanswered_questions: int
    evaluation_status: str
    evaluation_message: str
    suggestions: list[str] = Field(default_factory=list)
