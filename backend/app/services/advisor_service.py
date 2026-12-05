from __future__ import annotations

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.ai.career_advisor import CareerAdvisor
from app.models.advisor import AdvisorConversation, AdvisorMessage
from app.models.user import User
from app.repositories.advisor_repository import AdvisorRepository
from app.schemas.advisor import (
    AdvisorStatus,
    ConversationCreate,
    ConversationDetail,
    ConversationOut,
    ConversationUpdate,
    MessageCreate,
    MessageOut,
)


class AdvisorService:
    def __init__(self, db: Session):
        self.db = db
        self.repo = AdvisorRepository(db)
        self.advisor = CareerAdvisor()

    def status(self) -> AdvisorStatus:
        return AdvisorStatus(**self.advisor.status())

    def create_conversation(self, user: User, payload: ConversationCreate) -> ConversationOut:
        row = self.repo.add_conversation(
            AdvisorConversation(user_id=user.id, title=payload.title.strip() or "新会话")
        )
        return self._conv_out(row, 0)

    def list_conversations(self, user: User) -> list[ConversationOut]:
        return [
            self._conv_out(r, self.repo.count_messages(r.id, user.id))
            for r in self.repo.list_conversations(user.id)
        ]

    def get_conversation(self, user: User, conv_id: int) -> ConversationDetail:
        row = self._owned(user, conv_id)
        messages = [self._msg_out(m) for m in self.repo.list_messages(row.id, user.id)]
        return ConversationDetail(
            **self._conv_out(row, len(messages)).model_dump(),
            messages=messages,
        )

    def rename(self, user: User, conv_id: int, payload: ConversationUpdate) -> ConversationOut:
        row = self._owned(user, conv_id)
        row.title = payload.title.strip()
        row = self.repo.save_conversation(row)
        return self._conv_out(row, self.repo.count_messages(row.id, user.id))

    def delete(self, user: User, conv_id: int) -> None:
        self.repo.soft_delete_conversation(self._owned(user, conv_id))

    def send_message(self, user: User, conv_id: int, payload: MessageCreate) -> MessageOut:
        row = self._owned(user, conv_id)
        content = payload.content.strip()
        if not content:
            raise HTTPException(status_code=400, detail="消息不能为空")

        user_msg = AdvisorMessage(
            conversation_id=row.id,
            user_id=user.id,
            role="user",
            content=content,
            status="received",
        )
        self.repo.add_message(user_msg)

        history_rows = self.repo.list_messages(row.id, user.id)
        history = [
            {"role": m.role, "content": m.content}
            for m in history_rows
            if m.role in ("user", "assistant") and m.id != user_msg.id
        ][-12:]

        profile = getattr(user, "profile", None)
        context = {
            "nickname": user.nickname,
            "target_position": getattr(profile, "target_position", None) if profile else None,
            "city": getattr(profile, "city", None) if profile else None,
            "years_of_experience": getattr(profile, "years_of_experience", None) if profile else None,
        }

        try:
            reply = self.advisor.chat(
                content,
                context=context,
                history=history,
                usage_meta={"user_id": user.id, "feature": "advisor_chat"},
            )
            assistant = AdvisorMessage(
                conversation_id=row.id,
                user_id=user.id,
                role="assistant",
                content=reply["content"],
                status=reply.get("status") or "llm_generated",
                model_name=reply.get("model_name"),
                token_usage=reply.get("token_usage"),
            )
        except Exception as exc:  # noqa: BLE001
            assistant = AdvisorMessage(
                conversation_id=row.id,
                user_id=user.id,
                role="assistant",
                content="顾问暂时无法回复，请稍后重试。",
                status="error",
                error_message=str(exc)[:500],
                model_name=None,
            )
        assistant = self.repo.add_message(assistant)
        self.repo.save_conversation(row)
        return self._msg_out(assistant)

    def _owned(self, user: User, conv_id: int) -> AdvisorConversation:
        row = self.repo.get_conversation(conv_id, user.id)
        if not row:
            raise HTTPException(status_code=404, detail="会话不存在或无权访问")
        return row

    @staticmethod
    def _conv_out(row: AdvisorConversation, message_count: int) -> ConversationOut:
        return ConversationOut(
            id=row.id,
            title=row.title,
            created_at=row.created_at,
            updated_at=row.updated_at,
            message_count=message_count,
        )

    @staticmethod
    def _msg_out(m: AdvisorMessage) -> MessageOut:
        return MessageOut(
            id=m.id,
            conversation_id=m.conversation_id,
            role=m.role,
            content=m.content,
            status=m.status,
            error_message=m.error_message,
            model_name=m.model_name,
            token_usage=m.token_usage,
            created_at=m.created_at,
        )
