from pydantic import BaseModel, Field


class ResumeAnalysisRequest(BaseModel):
    resume_id: int
    raw_text: str = ""
    structured_json: str = ""


class ResumeAnalysisResult(BaseModel):
    """Reserved schema for future real LLM analysis. Not used to invent scores."""

    completeness_score: float | None = None
    skill_feedback: list[str] = Field(default_factory=list)
    work_feedback: list[str] = Field(default_factory=list)
    project_feedback: list[str] = Field(default_factory=list)
    expression_feedback: list[str] = Field(default_factory=list)
    issues: list[str] = Field(default_factory=list)
    suggestions: list[str] = Field(default_factory=list)
    provider: str | None = None
    model: str | None = None
