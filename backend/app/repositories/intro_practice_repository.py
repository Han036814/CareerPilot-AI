from sqlalchemy.orm import Session

from app.models.intro_practice import IntroPracticeSession


class IntroPracticeRepository:
    def __init__(self, db: Session):
        self.db = db

    def get_owned(self, session_id: int, user_id: int) -> IntroPracticeSession | None:
        return (
            self.db.query(IntroPracticeSession)
            .filter(
                IntroPracticeSession.id == session_id,
                IntroPracticeSession.user_id == user_id,
                IntroPracticeSession.is_deleted == 0,
            )
            .first()
        )

    def list_owned(
        self, user_id: int, page: int, page_size: int
    ) -> tuple[list[IntroPracticeSession], int]:
        q = (
            self.db.query(IntroPracticeSession)
            .filter(
                IntroPracticeSession.user_id == user_id,
                IntroPracticeSession.is_deleted == 0,
            )
            .order_by(IntroPracticeSession.created_at.desc())
        )
        total = q.count()
        rows = q.offset((page - 1) * page_size).limit(page_size).all()
        return rows, total

    def list_scored_owned(
        self, user_id: int, *, limit: int = 30
    ) -> list[IntroPracticeSession]:
        """Sessions with non-empty score_json, newest first."""
        limit = min(max(int(limit), 1), 100)
        return (
            self.db.query(IntroPracticeSession)
            .filter(
                IntroPracticeSession.user_id == user_id,
                IntroPracticeSession.is_deleted == 0,
                IntroPracticeSession.score_json.isnot(None),
                IntroPracticeSession.score_json != "",
            )
            .order_by(IntroPracticeSession.created_at.desc())
            .limit(limit)
            .all()
        )

    def add(self, row: IntroPracticeSession) -> IntroPracticeSession:
        self.db.add(row)
        self.db.commit()
        self.db.refresh(row)
        return row

    def save(self, row: IntroPracticeSession) -> IntroPracticeSession:
        self.db.add(row)
        self.db.commit()
        self.db.refresh(row)
        return row
