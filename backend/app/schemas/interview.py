from datetime import datetime

from pydantic import BaseModel, Field


INTERVIEW_TYPES = ["自我介绍", "技术面试", "项目经验面试", "行为面试", "综合面试"]
DIFFICULTIES = ["初级", "中级", "高级"]


class InterviewCreate(BaseModel):
    resume_id: int
    job_id: int
    interview_type: str = Field(default="综合面试")
    difficulty: str = Field(default="中级")
    question_count: int = Field(default=5, ge=1, le=12)
    title: str | None = Field(default=None, max_length=200)


class AnswerSubmit(BaseModel):
    question_id: int
    answer_text: str = Field(min_length=0, max_length=10000)


class BehaviorQuestionMetric(BaseModel):
    index: int
    look_down_ratio: float = 0
    head_shake_count: int = 0
    hand_ratio: float = 0
    gesture_change_count: int = 0
    frames: int = 0


class BehaviorReport(BaseModel):
    camera_on: bool = False
    questions: list[BehaviorQuestionMetric] = Field(default_factory=list)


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
