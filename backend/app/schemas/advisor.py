from datetime import datetime

from pydantic import BaseModel, Field


class AdvisorStatus(BaseModel):
    configured: bool
    message: str
    provider: str | None = None
    model: str | None = None
    disclaimer: str | None = None
    tools_available: list[str] = Field(default_factory=list)
    llm_key_present: bool | None = None
    llm_provider: str | None = None
    llm_model: str | None = None


class ConversationCreate(BaseModel):
    title: str = Field(default="新会话", min_length=1, max_length=200)


class ConversationUpdate(BaseModel):
    title: str = Field(min_length=1, max_length=200)


class ConversationOut(BaseModel):
    id: int
    title: str
    created_at: datetime
    updated_at: datetime
    message_count: int = 0


class MessageCreate(BaseModel):
    content: str = Field(min_length=1, max_length=8000)


class MessageOut(BaseModel):
    id: int
    conversation_id: int
    role: str
    content: str
    status: str
    error_message: str | None = None
    model_name: str | None = None
    token_usage: int | None = None
    created_at: datetime


class ConversationDetail(ConversationOut):
    messages: list[MessageOut] = Field(default_factory=list)
