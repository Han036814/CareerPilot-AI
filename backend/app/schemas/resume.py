from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class EducationItem(BaseModel):
    school: str = ""
    degree: str = ""
    major: str = ""
    start_date: str = ""
    end_date: str = ""
    description: str = ""


class WorkItem(BaseModel):
    company: str = ""
    title: str = ""
    start_date: str = ""
    end_date: str = ""
    description: str = ""


class ProjectItem(BaseModel):
    name: str = ""
    role: str = ""
    start_date: str = ""
    end_date: str = ""
    description: str = ""


class SkillItem(BaseModel):
    name: str = ""
    level: str = ""


class CertificateItem(BaseModel):
    name: str = ""
    issuer: str = ""
    date: str = ""


class ResumeBasicInfo(BaseModel):
    name: str = ""
    phone: str = ""
    email: str = ""
    city: str = ""
    target_position: str = ""
    photo_url: str = ""  # 证件照，演示可用本地占位图
    photo_url: str = ""  # 证件照，演示可用本地占位图


class ResumeStructuredContent(BaseModel):
    basic: ResumeBasicInfo = Field(default_factory=ResumeBasicInfo)
    education: list[EducationItem] = Field(default_factory=list)
    work_experience: list[WorkItem] = Field(default_factory=list)
    projects: list[ProjectItem] = Field(default_factory=list)
    skills: list[SkillItem] = Field(default_factory=list)
    certificates: list[CertificateItem] = Field(default_factory=list)
    self_evaluation: str = ""
    extraction_notes: list[str] = Field(default_factory=list)


class ResumeCreateManual(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    content: ResumeStructuredContent | None = None


class ResumeUpdateRequest(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    content: ResumeStructuredContent
    change_note: str | None = Field(default=None, max_length=255)


class ResumeListItem(BaseModel):
    id: int
    title: str
    source: str
    parse_status: str
    parse_error: str | None = None
    original_filename: str | None = None
    file_ext: str | None = None
    file_size: int | None = None
    current_version: int
    basic_name: str = ""
    basic_email: str = ""
    target_position: str = ""
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class ResumeDetail(BaseModel):
    id: int
    title: str
    source: str
    parse_status: str
    parse_error: str | None = None
    original_filename: str | None = None
    stored_filename: str | None = None
    file_ext: str | None = None
    file_size: int | None = None
    mime_type: str | None = None
    raw_text: str | None = None
    content: ResumeStructuredContent
    current_version: int
    created_at: datetime
    updated_at: datetime


class ResumeVersionItem(BaseModel):
    id: int
    resume_id: int
    version_number: int
    title: str
    change_note: str | None = None
    created_at: datetime
    is_current: bool = False

    model_config = {"from_attributes": True}


class ResumeVersionDetail(BaseModel):
    id: int
    resume_id: int
    version_number: int
    title: str
    change_note: str | None = None
    content: ResumeStructuredContent
    raw_text: str | None = None
    created_at: datetime
    is_current: bool = False


class VersionCompareResult(BaseModel):
    resume_id: int
    left_version: int
    right_version: int
    title_changed: bool
    left_title: str
    right_title: str
    left_content: ResumeStructuredContent
    right_content: ResumeStructuredContent
    changed_sections: list[str]
    diff_summary: list[dict[str, Any]]


class RestoreVersionRequest(BaseModel):
    change_note: str | None = Field(default="从历史版本恢复", max_length=255)


class AIAnalyzeStatus(BaseModel):
    configured: bool
    message: str
    provider: str | None = None
    model: str | None = None
    disclaimer: str | None = None
    llm_key_present: bool | None = None
    llm_provider: str | None = None
    llm_model: str | None = None
