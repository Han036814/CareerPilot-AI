from __future__ import annotations

import json

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.models.job import JobPosition
from app.models.user import User
from app.repositories.job_repository import JobRepository
from app.schemas.job import (
    JobCreate,
    JobListResponse,
    JobOut,
    JobUpdate,
    JdExtractRequest,
    JdExtractResult,
)
from app.services.jd_extractor import extract_jd_fields


def _skills_loads(raw: str | None) -> list[str]:
    try:
        data = json.loads(raw or "[]")
        return [str(x).strip() for x in data if str(x).strip()]
    except Exception:  # noqa: BLE001
        return []


def _skills_dumps(items: list[str]) -> str:
    cleaned = []
    seen = set()
    for x in items:
        s = (x or "").strip()
        if not s:
            continue
        key = s.lower()
        if key in seen:
            continue
        seen.add(key)
        cleaned.append(s)
    return json.dumps(cleaned, ensure_ascii=False)


def to_job_out(job: JobPosition) -> JobOut:
    return JobOut(
        id=job.id,
        title=job.title,
        company_name=job.company_name,
        industry=job.industry,
        location=job.location,
        salary_min=job.salary_min,
        salary_max=job.salary_max,
        salary_negotiable=bool(job.salary_negotiable),
        salary_text=job.salary_text,
        education_requirement=job.education_requirement,
        years_min=job.years_min,
        years_max=job.years_max,
        years_text=job.years_text,
        job_type=job.job_type,
        description=job.description,
        responsibilities=job.responsibilities,
        requirements=job.requirements,
        required_skills=_skills_loads(job.required_skills_json),
        nice_to_have_skills=_skills_loads(job.nice_to_have_skills_json),
        source=job.source,
        raw_jd_text=job.raw_jd_text,
        status=job.status,
        is_favorite=bool(job.is_favorite),
        created_at=job.created_at,
        updated_at=job.updated_at,
    )


class JobService:
    def __init__(self, db: Session):
        self.repo = JobRepository(db)

    def create(self, user: User, payload: JobCreate) -> JobOut:
        if payload.salary_min is not None and payload.salary_max is not None:
            if payload.salary_min > payload.salary_max:
                raise HTTPException(status_code=400, detail="薪资下限不能大于上限")
        job = JobPosition(
            user_id=user.id,
            title=payload.title.strip(),
            company_name=payload.company_name.strip(),
            industry=payload.industry,
            location=payload.location,
            salary_min=payload.salary_min,
            salary_max=payload.salary_max,
            salary_negotiable=payload.salary_negotiable,
            salary_text=payload.salary_text,
            education_requirement=payload.education_requirement,
            years_min=payload.years_min,
            years_max=payload.years_max,
            years_text=payload.years_text,
            job_type=payload.job_type or "全职",
            description=payload.description,
            responsibilities=payload.responsibilities,
            requirements=payload.requirements,
            required_skills_json=_skills_dumps(payload.required_skills),
            nice_to_have_skills_json=_skills_dumps(payload.nice_to_have_skills),
            source=payload.source,
            raw_jd_text=payload.raw_jd_text,
            status=payload.status or "active",
        )
        return to_job_out(self.repo.add(job))

    def list(
        self,
        user: User,
        *,
        q: str | None = None,
        location: str | None = None,
        education: str | None = None,
        years_min: int | None = None,
        favorite_only: bool = False,
        page: int = 1,
        page_size: int = 10,
    ) -> JobListResponse:
        page = max(page, 1)
        page_size = min(max(page_size, 1), 50)
        items, total = self.repo.query_list(
            user.id,
            q=q,
            location=location,
            education=education,
            years_min=years_min,
            favorite_only=favorite_only,
            page=page,
            page_size=page_size,
        )
        return JobListResponse(
            items=[to_job_out(i) for i in items],
            total=total,
            page=page,
            page_size=page_size,
        )

    def get(self, user: User, job_id: int) -> JobOut:
        return to_job_out(self._owned(user, job_id))

    def update(self, user: User, job_id: int, payload: JobUpdate) -> JobOut:
        job = self._owned(user, job_id)
        data = payload.model_dump(exclude_unset=True)
        if "required_skills" in data:
            job.required_skills_json = _skills_dumps(data.pop("required_skills") or [])
        if "nice_to_have_skills" in data:
            job.nice_to_have_skills_json = _skills_dumps(data.pop("nice_to_have_skills") or [])
        for k, v in data.items():
            setattr(job, k, v)
        if job.salary_min is not None and job.salary_max is not None and job.salary_min > job.salary_max:
            raise HTTPException(status_code=400, detail="薪资下限不能大于上限")
        return to_job_out(self.repo.save(job))

    def delete(self, user: User, job_id: int) -> None:
        self.repo.soft_delete(self._owned(user, job_id))

    def set_favorite(self, user: User, job_id: int, favorite: bool) -> JobOut:
        job = self._owned(user, job_id)
        job.is_favorite = favorite
        return to_job_out(self.repo.save(job))

    def extract_jd(self, payload: JdExtractRequest) -> JdExtractResult:
        return extract_jd_fields(payload.raw_jd_text)

    def _owned(self, user: User, job_id: int) -> JobPosition:
        job = self.repo.get_owned(job_id, user.id)
        if not job:
            raise HTTPException(status_code=404, detail="岗位不存在或无权访问")
        return job
