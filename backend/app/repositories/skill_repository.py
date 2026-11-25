from sqlalchemy.orm import Session

from app.models.skill import SkillHistory, UserSkill


class SkillRepository:
    def __init__(self, db: Session):
        self.db = db

    def get_owned(self, skill_id: int, user_id: int) -> UserSkill | None:
        return (
            self.db.query(UserSkill)
            .filter(
                UserSkill.id == skill_id,
                UserSkill.user_id == user_id,
                UserSkill.is_deleted == 0,
            )
            .first()
        )

    def get_by_canonical(self, user_id: int, skill_canonical: str) -> UserSkill | None:
        return (
            self.db.query(UserSkill)
            .filter(
                UserSkill.user_id == user_id,
                UserSkill.skill_canonical == skill_canonical,
                UserSkill.is_deleted == 0,
            )
            .first()
        )

    def list_owned(
        self,
        user_id: int,
        *,
        category: str | None = None,
        status: str | None = None,
        source: str | None = None,
    ) -> list[UserSkill]:
        q = self.db.query(UserSkill).filter(UserSkill.user_id == user_id, UserSkill.is_deleted == 0)
        if category:
            q = q.filter(UserSkill.category == category)
        if status:
            q = q.filter(UserSkill.status == status)
        if source:
            q = q.filter(UserSkill.source == source)
        return q.order_by(UserSkill.updated_at.desc(), UserSkill.id.desc()).all()

    def add(self, row: UserSkill) -> UserSkill:
        self.db.add(row)
        self.db.commit()
        self.db.refresh(row)
        return row

    def save(self, row: UserSkill) -> UserSkill:
        self.db.add(row)
        self.db.commit()
        self.db.refresh(row)
        return row

    def soft_delete(self, row: UserSkill) -> None:
        row.is_deleted = 1
        self.db.add(row)
        self.db.commit()

    def add_history(self, row: SkillHistory) -> SkillHistory:
        self.db.add(row)
        self.db.commit()
        self.db.refresh(row)
        return row

    def list_history(
        self,
        user_id: int,
        *,
        skill_id: int | None = None,
        limit: int = 100,
    ) -> list[SkillHistory]:
        q = self.db.query(SkillHistory).filter(SkillHistory.user_id == user_id)
        if skill_id is not None:
            q = q.filter(SkillHistory.user_skill_id == skill_id)
        return q.order_by(SkillHistory.created_at.desc(), SkillHistory.id.desc()).limit(limit).all()
