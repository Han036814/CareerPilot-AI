from __future__ import annotations

import json

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.models.job import JobMatchRecord
from app.models.user import User
from app.repositories.job_repository import MatchRepository
from app.repositories.resume_repository import ResumeRepository
from app.schemas.matching import (
    MatchCreateRequest,
    MatchDetailOut,
    MatchListResponse,
    MatchRecordOut,
    MatchReport,
    SkillGapReport,
)
from app.schemas.resume import ResumeStructuredContent
from app.services.job_service import JobService, to_job_out
from app.services.matching_engine import (
    job_to_snapshot,
    resume_to_snapshot,
    run_match,
)
from app.services.resume_service import _loads_content


class MatchingService:
    def __init__(self, db: Session):
        self.db = db
        self.matches = MatchRepository(db)
        self.resumes = ResumeRepository(db)
        self.jobs = JobService(db)

    def create(self, user: User, payload: MatchCreateRequest) -> MatchDetailOut:
        resume = self.resumes.get_owned(payload.resume_id, user.id)
        if not resume:
            raise HTTPException(status_code=404, detail="简历不存在或无权访问")
        job_out = self.jobs.get(user, payload.job_id)
        content = _loads_content(resume.structured_json)
        report = run_match(content, job_out)

        row = JobMatchRecord(
            user_id=user.id,
            resume_id=resume.id,
            job_id=job_out.id,
            total_score=report.total_score,
            match_level=report.match_level,
            dimension_scores_json=json.dumps(
                [d.model_dump() for d in report.dimensions], ensure_ascii=False
            ),
            matched_skills_json=json.dumps(report.matched_skills, ensure_ascii=False),
            missing_skills_json=json.dumps(report.missing_skills, ensure_ascii=False),
            report_json=report.model_dump_json(),
            algorithm_version=report.algorithm_version,
            weights_json=json.dumps(report.weights, ensure_ascii=False),
            resume_snapshot_json=json.dumps(
                resume_to_snapshot(content, resume.title, resume.id), ensure_ascii=False
            ),
            job_snapshot_json=json.dumps(job_to_snapshot(job_out), ensure_ascii=False),
        )
        row = self.matches.add(row)
        return self._to_detail(row, resume_title=resume.title, job_title=job_out.title, company=job_out.company_name)

    def list(self, user: User, page: int = 1, page_size: int = 10) -> MatchListResponse:
        page = max(page, 1)
        page_size = min(max(page_size, 1), 50)
        rows, total = self.matches.list_owned(user.id, page, page_size)
        items: list[MatchRecordOut] = []
        for r in rows:
            resume = self.resumes.get_owned(r.resume_id, user.id)
            job = self.jobs.repo.get_owned(r.job_id, user.id)
            items.append(
                MatchRecordOut(
                    id=r.id,
                    resume_id=r.resume_id,
                    job_id=r.job_id,
                    resume_title=resume.title if resume else "",
                    job_title=job.title if job else self._snap_job_title(r),
                    company_name=job.company_name if job else self._snap_company(r),
                    total_score=r.total_score,
                    match_level=r.match_level,
                    algorithm_version=r.algorithm_version,
                    created_at=r.created_at,
                )
            )
        return MatchListResponse(items=items, total=total, page=page, page_size=page_size)

    def get(self, user: User, match_id: int) -> MatchDetailOut:
        row = self.matches.get_owned(match_id, user.id)
        if not row:
            raise HTTPException(status_code=404, detail="匹配记录不存在或无权访问")
        resume = self.resumes.get_owned(row.resume_id, user.id)
        job = self.jobs.repo.get_owned(row.job_id, user.id)
        return self._to_detail(
            row,
            resume_title=resume.title if resume else self._snap_resume_title(row),
            job_title=job.title if job else self._snap_job_title(row),
            company=job.company_name if job else self._snap_company(row),
            include_snapshots=True,
        )

    def delete(self, user: User, match_id: int) -> None:
        row = self.matches.get_owned(match_id, user.id)
        if not row:
            raise HTTPException(status_code=404, detail="匹配记录不存在或无权访问")
        self.matches.soft_delete(row)

    def skill_gaps(self, user: User, match_id: int) -> SkillGapReport:
        detail = self.get(user, match_id)
        return detail.report.skill_gap

    def _to_detail(
        self,
        row: JobMatchRecord,
        *,
        resume_title: str,
        job_title: str,
        company: str,
        include_snapshots: bool = False,
    ) -> MatchDetailOut:
        report = MatchReport.model_validate_json(row.report_json)
        weights = json.loads(row.weights_json)
        return MatchDetailOut(
            id=row.id,
            resume_id=row.resume_id,
            job_id=row.job_id,
            resume_title=resume_title,
            job_title=job_title,
            company_name=company,
            total_score=row.total_score,
            match_level=row.match_level,
            report=report,
            algorithm_version=row.algorithm_version,
            weights=weights,
            created_at=row.created_at,
            resume_snapshot=json.loads(row.resume_snapshot_json) if include_snapshots else None,
            job_snapshot=json.loads(row.job_snapshot_json) if include_snapshots else None,
        )

    def _snap_job_title(self, row: JobMatchRecord) -> str:
        try:
            return json.loads(row.job_snapshot_json).get("title", "")
        except Exception:  # noqa: BLE001
            return ""

    def _snap_company(self, row: JobMatchRecord) -> str:
        try:
            return json.loads(row.job_snapshot_json).get("company_name", "")
        except Exception:  # noqa: BLE001
            return ""

    def _snap_resume_title(self, row: JobMatchRecord) -> str:
        try:
            return json.loads(row.resume_snapshot_json).get("title", "")
        except Exception:  # noqa: BLE001
            return ""
