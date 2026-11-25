from sqlalchemy.orm import Session

from app.models.job import JobMatchRecord, JobPosition, ResumeOptimizationRecord


class JobRepository:
    def __init__(self, db: Session):
        self.db = db

    def get_owned(self, job_id: int, user_id: int) -> JobPosition | None:
        return (
            self.db.query(JobPosition)
            .filter(
                JobPosition.id == job_id,
                JobPosition.user_id == user_id,
                JobPosition.is_deleted == 0,
            )
            .first()
        )

    def add(self, job: JobPosition) -> JobPosition:
        self.db.add(job)
        self.db.commit()
        self.db.refresh(job)
        return job

    def save(self, job: JobPosition) -> JobPosition:
        self.db.add(job)
        self.db.commit()
        self.db.refresh(job)
        return job

    def soft_delete(self, job: JobPosition) -> None:
        job.is_deleted = 1
        self.db.add(job)
        self.db.commit()

    def query_list(
        self,
        user_id: int,
        *,
        q: str | None,
        location: str | None,
        education: str | None,
        years_min: int | None,
        favorite_only: bool,
        page: int,
        page_size: int,
    ) -> tuple[list[JobPosition], int]:
        query = self.db.query(JobPosition).filter(
            JobPosition.user_id == user_id,
            JobPosition.is_deleted == 0,
        )
        if q:
            like = f"%{q}%"
            query = query.filter(
                (JobPosition.title.like(like)) | (JobPosition.company_name.like(like))
            )
        if location:
            query = query.filter(JobPosition.location.like(f"%{location}%"))
        if education:
            query = query.filter(JobPosition.education_requirement.like(f"%{education}%"))
        if years_min is not None:
            query = query.filter(
                (JobPosition.years_min.is_(None)) | (JobPosition.years_min <= years_min)
                # show jobs whose min requirement <= user's years filter intent
            )
        if favorite_only:
            query = query.filter(JobPosition.is_favorite.is_(True))
        total = query.count()
        items = (
            query.order_by(JobPosition.updated_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
            .all()
        )
        return items, total


class MatchRepository:
    def __init__(self, db: Session):
        self.db = db

    def add(self, row: JobMatchRecord) -> JobMatchRecord:
        self.db.add(row)
        self.db.commit()
        self.db.refresh(row)
        return row

    def get_owned(self, match_id: int, user_id: int) -> JobMatchRecord | None:
        return (
            self.db.query(JobMatchRecord)
            .filter(
                JobMatchRecord.id == match_id,
                JobMatchRecord.user_id == user_id,
                JobMatchRecord.is_deleted == 0,
            )
            .first()
        )

    def list_owned(self, user_id: int, page: int, page_size: int) -> tuple[list[JobMatchRecord], int]:
        q = self.db.query(JobMatchRecord).filter(
            JobMatchRecord.user_id == user_id,
            JobMatchRecord.is_deleted == 0,
        )
        total = q.count()
        items = (
            q.order_by(JobMatchRecord.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
            .all()
        )
        return items, total

    def soft_delete(self, row: JobMatchRecord) -> None:
        row.is_deleted = 1
        self.db.add(row)
        self.db.commit()


class OptimizationRepository:
    def __init__(self, db: Session):
        self.db = db

    def add(self, row: ResumeOptimizationRecord) -> ResumeOptimizationRecord:
        self.db.add(row)
        self.db.commit()
        self.db.refresh(row)
        return row

    def get_owned(
        self, resume_id: int, opt_id: int, user_id: int
    ) -> ResumeOptimizationRecord | None:
        return (
            self.db.query(ResumeOptimizationRecord)
            .filter(
                ResumeOptimizationRecord.id == opt_id,
                ResumeOptimizationRecord.resume_id == resume_id,
                ResumeOptimizationRecord.user_id == user_id,
                ResumeOptimizationRecord.is_deleted == 0,
            )
            .first()
        )

    def list_for_resume(self, resume_id: int, user_id: int) -> list[ResumeOptimizationRecord]:
        return (
            self.db.query(ResumeOptimizationRecord)
            .filter(
                ResumeOptimizationRecord.resume_id == resume_id,
                ResumeOptimizationRecord.user_id == user_id,
                ResumeOptimizationRecord.is_deleted == 0,
            )
            .order_by(ResumeOptimizationRecord.created_at.desc())
            .all()
        )

    def save(self, row: ResumeOptimizationRecord) -> ResumeOptimizationRecord:
        self.db.add(row)
        self.db.commit()
        self.db.refresh(row)
        return row
