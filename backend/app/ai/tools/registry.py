"""Controlled business tools for the career advisor agent.

Rules:
- Tools NEVER accept user_id from the caller; they use authenticated user.id.
- Tools NEVER execute raw SQL.
- Tools only call existing repositories/services with ownership checks.
"""

from __future__ import annotations

from typing import Any, Callable

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.models.user import User


ToolFn = Callable[[Session, User, dict[str, Any]], Any]


def _get_user_profile(db: Session, user: User, _params: dict[str, Any]) -> dict:
    _ = db
    profile = user.profile
    return {
        "id": user.id,
        "email": user.email,
        "nickname": user.nickname,
        "profile": None
        if not profile
        else {
            "real_name": profile.real_name,
            "city": profile.city,
            "education": profile.education,
            "years_of_experience": profile.years_of_experience,
            "target_position": profile.target_position,
            "target_city": profile.target_city,
            "expected_salary": profile.expected_salary,
        },
    }


def _list_user_resumes(db: Session, user: User, _params: dict[str, Any]) -> list:
    from app.services.resume_service import ResumeService

    return [
        {
            "id": r.id,
            "title": r.title,
            "parse_status": r.parse_status,
            "current_version": r.current_version,
        }
        for r in ResumeService(db).list_resumes(user)
    ]


def _get_resume_detail(db: Session, user: User, params: dict[str, Any]) -> dict:
    from app.services.resume_service import ResumeService

    resume_id = int(params.get("resume_id") or 0)
    if not resume_id:
        raise HTTPException(status_code=400, detail="resume_id 必填")
    detail = ResumeService(db).get_detail(user, resume_id)
    return detail.model_dump(mode="json")


def _list_user_jobs(db: Session, user: User, params: dict[str, Any]) -> dict:
    from app.services.job_service import JobService

    page = int(params.get("page") or 1)
    page_size = min(int(params.get("page_size") or 20), 50)
    data = JobService(db).list(user, page=page, page_size=page_size)
    return data.model_dump(mode="json")


def _get_job_match_history(db: Session, user: User, params: dict[str, Any]) -> dict:
    from app.services.matching_service import MatchingService

    page = int(params.get("page") or 1)
    page_size = min(int(params.get("page_size") or 20), 50)
    data = MatchingService(db).list(user, page=page, page_size=page_size)
    return data.model_dump(mode="json")


def _get_skill_gaps(db: Session, user: User, params: dict[str, Any]) -> dict:
    from app.services.matching_service import MatchingService

    match_id = int(params.get("match_id") or 0)
    if not match_id:
        raise HTTPException(status_code=400, detail="match_id 必填")
    gaps = MatchingService(db).skill_gaps(user, match_id)
    return gaps.model_dump(mode="json")


def _list_job_applications(db: Session, user: User, _params: dict[str, Any]) -> list:
    from app.repositories.application_repository import ApplicationRepository
    from app.services.application_service import to_out as app_to_out

    rows = ApplicationRepository(db).list_all_active(user.id)
    return [app_to_out(r).model_dump(mode="json") for r in rows]


def _get_application_statistics(db: Session, user: User, _params: dict[str, Any]) -> dict:
    from app.repositories.application_repository import ApplicationRepository

    rows = ApplicationRepository(db).list_all_active(user.id)
    by_status: dict[str, int] = {}
    for r in rows:
        by_status[r.status] = by_status.get(r.status, 0) + 1
    return {"total": len(rows), "by_status": by_status}


def _list_mock_interviews(db: Session, user: User, params: dict[str, Any]) -> dict:
    from app.repositories.interview_repository import InterviewRepository

    page = int(params.get("page") or 1)
    page_size = min(int(params.get("page_size") or 20), 50)
    rows, total = InterviewRepository(db).list_owned(user.id, page, page_size)
    return {
        "total": total,
        "items": [
            {
                "id": r.id,
                "title": r.title,
                "interview_type": r.interview_type,
                "status": r.status,
                "evaluation_status": r.evaluation_status,
            }
            for r in rows
        ],
    }


TOOL_REGISTRY: dict[str, ToolFn] = {
    "get_user_profile": _get_user_profile,
    "list_user_resumes": _list_user_resumes,
    "get_resume_detail": _get_resume_detail,
    "list_user_jobs": _list_user_jobs,
    "get_job_match_history": _get_job_match_history,
    "get_skill_gaps": _get_skill_gaps,
    "list_job_applications": _list_job_applications,
    "get_application_statistics": _get_application_statistics,
    "list_mock_interviews": _list_mock_interviews,
}


def list_tool_names() -> list[str]:
    return sorted(TOOL_REGISTRY.keys())


def invoke_tool(db: Session, user: User, name: str, params: dict[str, Any] | None = None) -> Any:
    if name not in TOOL_REGISTRY:
        raise HTTPException(status_code=400, detail=f"未知工具: {name}")
    clean = dict(params or {})
    clean.pop("user_id", None)
    return TOOL_REGISTRY[name](db, user, clean)
