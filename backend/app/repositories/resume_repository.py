from sqlalchemy.orm import Session

from app.models.resume import Resume, ResumeVersion


class ResumeRepository:
    def __init__(self, db: Session):
        self.db = db

    def list_by_user(self, user_id: int) -> list[Resume]:
        return (
            self.db.query(Resume)
            .filter(Resume.user_id == user_id, Resume.is_deleted == 0)
            .order_by(Resume.updated_at.desc())
            .all()
        )

    def get_owned(self, resume_id: int, user_id: int) -> Resume | None:
        return (
            self.db.query(Resume)
            .filter(
                Resume.id == resume_id,
                Resume.user_id == user_id,
                Resume.is_deleted == 0,
            )
            .first()
        )

    def add(self, resume: Resume) -> Resume:
        self.db.add(resume)
        self.db.commit()
        self.db.refresh(resume)
        return resume

    def save(self, resume: Resume) -> Resume:
        self.db.add(resume)
        self.db.commit()
        self.db.refresh(resume)
        return resume

    def soft_delete(self, resume: Resume) -> None:
        resume.is_deleted = 1
        self.db.add(resume)
        self.db.commit()

    def list_versions(self, resume_id: int, user_id: int) -> list[ResumeVersion]:
        return (
            self.db.query(ResumeVersion)
            .filter(
                ResumeVersion.resume_id == resume_id,
                ResumeVersion.user_id == user_id,
            )
            .order_by(ResumeVersion.version_number.desc())
            .all()
        )

    def get_version_owned(
        self, resume_id: int, version_number: int, user_id: int
    ) -> ResumeVersion | None:
        return (
            self.db.query(ResumeVersion)
            .filter(
                ResumeVersion.resume_id == resume_id,
                ResumeVersion.version_number == version_number,
                ResumeVersion.user_id == user_id,
            )
            .first()
        )

    def add_version(self, version: ResumeVersion) -> ResumeVersion:
        self.db.add(version)
        self.db.commit()
        self.db.refresh(version)
        return version
