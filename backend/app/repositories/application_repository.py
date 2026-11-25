from datetime import date

from sqlalchemy.orm import Session

from app.models.application import ApplicationStatusHistory, JobApplication


class ApplicationRepository:
    def __init__(self, db: Session):
        self.db = db

    def get_owned(self, app_id: int, user_id: int) -> JobApplication | None:
        return (
            self.db.query(JobApplication)
            .filter(
                JobApplication.id == app_id,
                JobApplication.user_id == user_id,
                JobApplication.is_deleted == 0,
            )
            .first()
        )

    def add(self, row: JobApplication) -> JobApplication:
        self.db.add(row)
        self.db.commit()
        self.db.refresh(row)
        return row

    def save(self, row: JobApplication) -> JobApplication:
        self.db.add(row)
        self.db.commit()
        self.db.refresh(row)
        return row

    def soft_delete(self, row: JobApplication) -> None:
        row.is_deleted = 1
        self.db.add(row)
        self.db.commit()

    def add_history(self, row: ApplicationStatusHistory) -> ApplicationStatusHistory:
        self.db.add(row)
        self.db.commit()
        self.db.refresh(row)
        return row

    def list_history(self, app_id: int, user_id: int) -> list[ApplicationStatusHistory]:
        return (
            self.db.query(ApplicationStatusHistory)
            .filter(
                ApplicationStatusHistory.application_id == app_id,
                ApplicationStatusHistory.user_id == user_id,
            )
            .order_by(ApplicationStatusHistory.created_at.asc())
            .all()
        )

    def query_list(
        self,
        user_id: int,
        *,
        company: str | None,
        job_title: str | None,
        status: str | None,
        date_from: date | None,
        date_to: date | None,
        page: int,
        page_size: int,
    ) -> tuple[list[JobApplication], int]:
        q = self.db.query(JobApplication).filter(
            JobApplication.user_id == user_id,
            JobApplication.is_deleted == 0,
        )
        if company:
            q = q.filter(JobApplication.company_name.like(f"%{company}%"))
        if job_title:
            q = q.filter(JobApplication.job_title.like(f"%{job_title}%"))
        if status:
            q = q.filter(JobApplication.status == status)
        if date_from:
            q = q.filter(JobApplication.apply_date >= date_from)
        if date_to:
            q = q.filter(JobApplication.apply_date <= date_to)
        total = q.count()
        items = (
            q.order_by(JobApplication.updated_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
            .all()
        )
        return items, total

    def list_all_active(self, user_id: int) -> list[JobApplication]:
        return (
            self.db.query(JobApplication)
            .filter(JobApplication.user_id == user_id, JobApplication.is_deleted == 0)
            .order_by(JobApplication.updated_at.desc())
            .all()
        )
