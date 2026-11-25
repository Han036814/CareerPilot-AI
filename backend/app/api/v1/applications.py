from datetime import date

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import get_current_user
from app.models.user import User
from app.schemas.application import (
    ApplicationCreate,
    ApplicationListResponse,
    ApplicationOut,
    ApplicationStatusUpdate,
    ApplicationUpdate,
    BoardColumn,
    StatusHistoryOut,
)
from app.schemas.common import ApiResponse, MessageResponse
from app.services.application_service import ApplicationService


router = APIRouter()


@router.get("", response_model=ApiResponse[ApplicationListResponse])
def list_applications(
    company: str | None = None,
    job_title: str | None = None,
    status: str | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(10, ge=1, le=50),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    data = ApplicationService(db).list(
        current_user,
        company=company,
        job_title=job_title,
        status=status,
        date_from=date_from,
        date_to=date_to,
        page=page,
        page_size=page_size,
    )
    return ApiResponse(data=data)


@router.get("/board", response_model=ApiResponse[list[BoardColumn]])
def application_board(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return ApiResponse(data=ApplicationService(db).board(current_user))


@router.post("", response_model=ApiResponse[ApplicationOut])
def create_application(
    payload: ApplicationCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return ApiResponse(data=ApplicationService(db).create(current_user, payload), message="投递记录已创建")


@router.get("/{app_id}", response_model=ApiResponse[ApplicationOut])
def get_application(
    app_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return ApiResponse(data=ApplicationService(db).get(current_user, app_id))


@router.put("/{app_id}", response_model=ApiResponse[ApplicationOut])
def update_application(
    app_id: int,
    payload: ApplicationUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return ApiResponse(
        data=ApplicationService(db).update(current_user, app_id, payload),
        message="投递记录已更新",
    )


@router.delete("/{app_id}", response_model=ApiResponse[MessageResponse])
def delete_application(
    app_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    ApplicationService(db).delete(current_user, app_id)
    return ApiResponse(data=MessageResponse(message="投递记录已删除"), message="投递记录已删除")


@router.patch("/{app_id}/status", response_model=ApiResponse[ApplicationOut])
def patch_status(
    app_id: int,
    payload: ApplicationStatusUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return ApiResponse(
        data=ApplicationService(db).update_status(current_user, app_id, payload),
        message="状态已更新",
    )


@router.get("/{app_id}/history", response_model=ApiResponse[list[StatusHistoryOut]])
def status_history(
    app_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return ApiResponse(data=ApplicationService(db).history(current_user, app_id))
