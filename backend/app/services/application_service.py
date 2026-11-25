from __future__ import annotations

from datetime import date

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.models.application import ApplicationStatusHistory, JobApplication
from app.models.user import User
from app.repositories.application_repository import ApplicationRepository
from app.repositories.job_repository import JobRepository
from app.repositories.resume_repository import ResumeRepository
from app.schemas.application import (
    APPLICATION_STATUSES,
    ApplicationCreate,
    ApplicationListResponse,
    ApplicationOut,
    ApplicationStatusUpdate,
    ApplicationUpdate,
    BoardColumn,
    StatusHistoryOut,
)


STATUS_LABELS = {
    "pending": "待投递",
    "applied": "已投递",
    "screening": "简历筛选中",
    "written_test": "笔试中",
    "interviewing": "面试中",
    "offered": "已录用",
    "rejected": "已拒绝",
    "withdrawn": "已撤回",
}


def to_out(row: JobApplication) -> ApplicationOut:
    return ApplicationOut(
        id=row.id,
        job_id=row.job_id,
        resume_id=row.resume_id,
        company_name=row.company_name,
        job_title=row.job_title,
        location=row.location,
        salary_text=row.salary_text,
        channel=row.channel,
        apply_date=row.apply_date,
        status=row.status,
        notes=row.notes,
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


class ApplicationService:
    def __init__(self, db: Session):
        self.repo = ApplicationRepository(db)
        self.jobs = JobRepository(db)
        self.resumes = ResumeRepository(db)

    def create(self, user: User, payload: ApplicationCreate) -> ApplicationOut:
        if payload.status not in APPLICATION_STATUSES:
            raise HTTPException(status_code=400, detail="无效的投递状态")
        self._validate_refs(user.id, payload.job_id, payload.resume_id)

        company = payload.company_name.strip()
        title = payload.job_title.strip()
        location = payload.location
        salary = payload.salary_text

        if payload.job_id:
            job = self.jobs.get_owned(payload.job_id, user.id)
            if not job:
                raise HTTPException(status_code=404, detail="岗位不存在或无权访问")
            company = company or job.company_name
            title = title or job.title
            location = location or job.location
            salary = salary or job.salary_text

        row = JobApplication(
            user_id=user.id,
            job_id=payload.job_id,
            resume_id=payload.resume_id,
            company_name=company,
            job_title=title,
            location=location,
            salary_text=salary,
            channel=payload.channel,
            apply_date=payload.apply_date or date.today(),
            status=payload.status,
            notes=payload.notes,
        )
        row = self.repo.add(row)
        self.repo.add_history(
            ApplicationStatusHistory(
                application_id=row.id,
                user_id=user.id,
                from_status=None,
                to_status=row.status,
                note="创建投递记录",
            )
        )
        return to_out(row)

    def list(
        self,
        user: User,
        *,
        company: str | None = None,
        job_title: str | None = None,
        status: str | None = None,
        date_from: date | None = None,
        date_to: date | None = None,
        page: int = 1,
        page_size: int = 10,
    ) -> ApplicationListResponse:
        page = max(page, 1)
        page_size = min(max(page_size, 1), 50)
        items, total = self.repo.query_list(
            user.id,
            company=company,
            job_title=job_title,
            status=status,
            date_from=date_from,
            date_to=date_to,
            page=page,
            page_size=page_size,
        )
        return ApplicationListResponse(
            items=[to_out(i) for i in items],
            total=total,
            page=page,
            page_size=page_size,
        )

    def get(self, user: User, app_id: int) -> ApplicationOut:
        return to_out(self._owned(user, app_id))

    def update(self, user: User, app_id: int, payload: ApplicationUpdate) -> ApplicationOut:
        row = self._owned(user, app_id)
        data = payload.model_dump(exclude_unset=True)
        if "job_id" in data or "resume_id" in data:
            self._validate_refs(
                user.id,
                data.get("job_id", row.job_id),
                data.get("resume_id", row.resume_id),
            )
        for k, v in data.items():
            setattr(row, k, v)
        return to_out(self.repo.save(row))

    def delete(self, user: User, app_id: int) -> None:
        self.repo.soft_delete(self._owned(user, app_id))

    def update_status(
        self, user: User, app_id: int, payload: ApplicationStatusUpdate
    ) -> ApplicationOut:
        if payload.status not in APPLICATION_STATUSES:
            raise HTTPException(status_code=400, detail="无效的投递状态")
        row = self._owned(user, app_id)
        old = row.status
        if old == payload.status:
            return to_out(row)
        row.status = payload.status
        self.repo.save(row)
        self.repo.add_history(
            ApplicationStatusHistory(
                application_id=row.id,
                user_id=user.id,
                from_status=old,
                to_status=payload.status,
                note=payload.note,
            )
        )
        return to_out(row)

    def history(self, user: User, app_id: int) -> list[StatusHistoryOut]:
        self._owned(user, app_id)
        rows = self.repo.list_history(app_id, user.id)
        return [
            StatusHistoryOut(
                id=r.id,
                application_id=r.application_id,
                from_status=r.from_status,
                to_status=r.to_status,
                note=r.note,
                created_at=r.created_at,
            )
            for r in rows
        ]

    def board(self, user: User) -> list[BoardColumn]:
        items = self.repo.list_all_active(user.id)
        by_status: dict[str, list[ApplicationOut]] = {s: [] for s in APPLICATION_STATUSES}
        for row in items:
            by_status.setdefault(row.status, []).append(to_out(row))
        return [
            BoardColumn(status=s, label=STATUS_LABELS.get(s, s), items=by_status.get(s, []))
            for s in APPLICATION_STATUSES
        ]

    def _owned(self, user: User, app_id: int) -> JobApplication:
        row = self.repo.get_owned(app_id, user.id)
        if not row:
            raise HTTPException(status_code=404, detail="投递记录不存在或无权访问")
        return row

    def _validate_refs(self, user_id: int, job_id: int | None, resume_id: int | None) -> None:
        if job_id is not None and not self.jobs.get_owned(job_id, user_id):
            raise HTTPException(status_code=404, detail="岗位不存在或无权访问")
        if resume_id is not None and not self.resumes.get_owned(resume_id, user_id):
            raise HTTPException(status_code=404, detail="简历不存在或无权访问")
