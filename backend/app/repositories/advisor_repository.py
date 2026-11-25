from sqlalchemy.orm import Session

from app.models.advisor import AdvisorConversation, AdvisorMessage


class AdvisorRepository:
    def __init__(self, db: Session):
        self.db = db

    def get_conversation(self, conv_id: int, user_id: int) -> AdvisorConversation | None:
        return (
            self.db.query(AdvisorConversation)
            .filter(
                AdvisorConversation.id == conv_id,
                AdvisorConversation.user_id == user_id,
                AdvisorConversation.is_deleted == 0,
            )
            .first()
        )

    def list_conversations(self, user_id: int) -> list[AdvisorConversation]:
        return (
            self.db.query(AdvisorConversation)
            .filter(
                AdvisorConversation.user_id == user_id,
                AdvisorConversation.is_deleted == 0,
            )
            .order_by(AdvisorConversation.updated_at.desc())
            .all()
        )

    def add_conversation(self, row: AdvisorConversation) -> AdvisorConversation:
        self.db.add(row)
        self.db.commit()
        self.db.refresh(row)
        return row

    def save_conversation(self, row: AdvisorConversation) -> AdvisorConversation:
        self.db.add(row)
        self.db.commit()
        self.db.refresh(row)
        return row

    def soft_delete_conversation(self, row: AdvisorConversation) -> None:
        row.is_deleted = 1
        self.db.add(row)
        self.db.commit()

    def list_messages(self, conv_id: int, user_id: int) -> list[AdvisorMessage]:
        return (
            self.db.query(AdvisorMessage)
            .filter(
                AdvisorMessage.conversation_id == conv_id,
                AdvisorMessage.user_id == user_id,
            )
            .order_by(AdvisorMessage.created_at.asc())
            .all()
        )

    def count_messages(self, conv_id: int, user_id: int) -> int:
        return (
            self.db.query(AdvisorMessage)
            .filter(
                AdvisorMessage.conversation_id == conv_id,
                AdvisorMessage.user_id == user_id,
            )
            .count()
        )

    def add_message(self, row: AdvisorMessage) -> AdvisorMessage:
        self.db.add(row)
        self.db.commit()
        self.db.refresh(row)
        return row
