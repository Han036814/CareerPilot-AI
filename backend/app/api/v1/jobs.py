from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import get_current_user
from app.models.user import User
from app.schemas.common import ApiResponse, MessageResponse
from app.schemas.job import (
    JobCreate,
    JobListResponse,
    JobOut,
    JobUpdate,
    JdExtractRequest,
    JdExtractResult,
)
from app.services.job_service import JobService


router = APIRouter()


@router.get("", response_model=ApiResponse[JobListResponse])
def list_jobs(
    q: str | None = None,
    location: str | None = None,
    education: str | None = None,
    years_min: int | None = Query(default=None, ge=0),
    favorite_only: bool = False,
    page: int = Query(1, ge=1),
    page_size: int = Query(10, ge=1, le=50),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    data = JobService(db).list(
        current_user,
        q=q,
        location=location,
        education=education,
        years_min=years_min,
        favorite_only=favorite_only,
        page=page,
        page_size=page_size,
    )
    return ApiResponse(data=data)


@router.post("", response_model=ApiResponse[JobOut])
def create_job(
    payload: JobCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return ApiResponse(data=JobService(db).create(current_user, payload), message="岗位已创建")


@router.post("/extract-jd", response_model=ApiResponse[JdExtractResult])
def extract_jd(
    payload: JdExtractRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    _ = current_user
    return ApiResponse(
        data=JobService(db).extract_jd(payload),
        message="规则提取完成，请人工核对",
    )


@router.get("/{job_id}", response_model=ApiResponse[JobOut])
def get_job(
    job_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return ApiResponse(data=JobService(db).get(current_user, job_id))


@router.put("/{job_id}", response_model=ApiResponse[JobOut])
def update_job(
    job_id: int,
    payload: JobUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return ApiResponse(data=JobService(db).update(current_user, job_id, payload), message="岗位已更新")


@router.delete("/{job_id}", response_model=ApiResponse[MessageResponse])
def delete_job(
    job_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    JobService(db).delete(current_user, job_id)
    return ApiResponse(data=MessageResponse(message="岗位已删除"), message="岗位已删除")


@router.post("/{job_id}/favorite", response_model=ApiResponse[JobOut])
def favorite_job(
    job_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return ApiResponse(data=JobService(db).set_favorite(current_user, job_id, True), message="已收藏")


@router.delete("/{job_id}/favorite", response_model=ApiResponse[JobOut])
def unfavorite_job(
    job_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return ApiResponse(data=JobService(db).set_favorite(current_user, job_id, False), message="已取消收藏")
