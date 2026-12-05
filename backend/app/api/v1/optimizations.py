from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import get_current_user, require_ai_quota
from app.models.user import User
from app.schemas.common import ApiResponse
from app.schemas.optimization import (
    OptimizationApplyRequest,
    OptimizationCreateRequest,
    OptimizationOut,
    OptimizationUpdateRequest,
)
from app.services.optimization_service import OptimizationService


router = APIRouter()


@router.post("/{resume_id}/optimization", response_model=ApiResponse[OptimizationOut])
def create_optimization(
    resume_id: int,
    payload: OptimizationCreateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_ai_quota),
):
    data = OptimizationService(db).create(current_user, resume_id, payload)
    return ApiResponse(data=data, message="已生成规则化优化草案")


@router.get("/{resume_id}/optimizations", response_model=ApiResponse[list[OptimizationOut]])
def list_optimizations(
    resume_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return ApiResponse(data=OptimizationService(db).list(current_user, resume_id))


@router.get(
    "/{resume_id}/optimizations/{optimization_id}",
    response_model=ApiResponse[OptimizationOut],
)
def get_optimization(
    resume_id: int,
    optimization_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return ApiResponse(data=OptimizationService(db).get(current_user, resume_id, optimization_id))


@router.put(
    "/{resume_id}/optimizations/{optimization_id}",
    response_model=ApiResponse[OptimizationOut],
)
def update_optimization(
    resume_id: int,
    optimization_id: int,
    payload: OptimizationUpdateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    data = OptimizationService(db).update(current_user, resume_id, optimization_id, payload)
    return ApiResponse(data=data, message="优化草案已更新")


@router.post(
    "/{resume_id}/optimizations/{optimization_id}/apply",
    response_model=ApiResponse[OptimizationOut],
)
def apply_optimization(
    resume_id: int,
    optimization_id: int,
    payload: OptimizationApplyRequest | None = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    data = OptimizationService(db).apply(
        current_user,
        resume_id,
        optimization_id,
        payload or OptimizationApplyRequest(),
    )
    return ApiResponse(data=data, message="已应用并生成新简历版本")


@router.post(
    "/{resume_id}/optimizations/{optimization_id}/discard",
    response_model=ApiResponse[OptimizationOut],
)
def discard_optimization(
    resume_id: int,
    optimization_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    data = OptimizationService(db).discard(current_user, resume_id, optimization_id)
    return ApiResponse(data=data, message="已放弃本次优化")
