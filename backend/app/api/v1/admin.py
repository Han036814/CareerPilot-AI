from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import get_current_admin
from app.models.user import User
from app.schemas.admin import (
    AdminOverviewOut,
    AdminUserListOut,
    AdminUserOut,
    AdminUserPatch,
    AiCostsOut,
    AiLimitsOut,
    AiLimitsPatch,
    AiUsageListOut,
    AuditLogListOut,
    FeedbackListOut,
    FeedbackOut,
    FeedbackPatch,
    PlanCreate,
    PlanOut,
    PlanPatch,
)
from app.schemas.common import ApiResponse
from app.services.admin_service import AdminService

router = APIRouter()


@router.get("/overview", response_model=ApiResponse[AdminOverviewOut])
def admin_overview(
    db: Session = Depends(get_db),
    _: User = Depends(get_current_admin),
):
    return ApiResponse(data=AdminService(db).overview())


@router.get("/users", response_model=ApiResponse[AdminUserListOut])
def admin_list_users(
    q: str | None = None,
    plan: str | None = None,
    status: str | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=50),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_admin),
):
    return ApiResponse(
        data=AdminService(db).list_users(q=q, plan=plan, status=status, page=page, page_size=page_size)
    )


@router.get("/users/{user_id}", response_model=ApiResponse[AdminUserOut])
def admin_get_user(
    user_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_admin),
):
    return ApiResponse(data=AdminService(db).get_user(user_id))


@router.patch("/users/{user_id}", response_model=ApiResponse[AdminUserOut])
def admin_patch_user(
    user_id: int,
    payload: AdminUserPatch,
    db: Session = Depends(get_db),
    admin: User = Depends(get_current_admin),
):
    return ApiResponse(data=AdminService(db).patch_user(admin, user_id, payload), message="已更新")


@router.get("/plans", response_model=ApiResponse[list[PlanOut]])
def admin_list_plans(
    db: Session = Depends(get_db),
    _: User = Depends(get_current_admin),
):
    return ApiResponse(data=AdminService(db).list_plans())


@router.post("/plans", response_model=ApiResponse[PlanOut])
def admin_create_plan(
    payload: PlanCreate,
    db: Session = Depends(get_db),
    admin: User = Depends(get_current_admin),
):
    return ApiResponse(data=AdminService(db).create_plan(admin, payload), message="套餐已创建")


@router.patch("/plans/{plan_id}", response_model=ApiResponse[PlanOut])
def admin_patch_plan(
    plan_id: int,
    payload: PlanPatch,
    db: Session = Depends(get_db),
    admin: User = Depends(get_current_admin),
):
    return ApiResponse(data=AdminService(db).patch_plan(admin, plan_id, payload), message="套餐已更新")


@router.get("/ai-usage", response_model=ApiResponse[AiUsageListOut])
def admin_ai_usage(
    feature: str | None = None,
    status: str | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=50),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_admin),
):
    return ApiResponse(
        data=AdminService(db).list_ai_usage(
            feature=feature, status=status, page=page, page_size=page_size
        )
    )


@router.get("/ai-usage/costs", response_model=ApiResponse[AiCostsOut])
def admin_ai_costs(
    db: Session = Depends(get_db),
    _: User = Depends(get_current_admin),
):
    return ApiResponse(data=AdminService(db).ai_costs())


@router.get("/ai-limits", response_model=ApiResponse[AiLimitsOut])
def admin_get_ai_limits(
    db: Session = Depends(get_db),
    _: User = Depends(get_current_admin),
):
    return ApiResponse(data=AdminService(db).get_ai_limits())


@router.patch("/ai-limits", response_model=ApiResponse[AiLimitsOut])
def admin_patch_ai_limits(
    payload: AiLimitsPatch,
    db: Session = Depends(get_db),
    admin: User = Depends(get_current_admin),
):
    return ApiResponse(data=AdminService(db).patch_ai_limits(admin, payload), message="限流已更新")


@router.get("/logs", response_model=ApiResponse[AuditLogListOut])
def admin_logs(
    category: str = Query("login"),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=50),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_admin),
):
    return ApiResponse(
        data=AdminService(db).list_logs(category=category, page=page, page_size=page_size)
    )


@router.get("/feedback", response_model=ApiResponse[FeedbackListOut])
def admin_feedback_list(
    status: str | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=50),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_admin),
):
    return ApiResponse(
        data=AdminService(db).list_feedback(status=status, page=page, page_size=page_size)
    )


@router.patch("/feedback/{feedback_id}", response_model=ApiResponse[FeedbackOut])
def admin_feedback_patch(
    feedback_id: int,
    payload: FeedbackPatch,
    db: Session = Depends(get_db),
    admin: User = Depends(get_current_admin),
):
    return ApiResponse(
        data=AdminService(db).patch_feedback(admin, feedback_id, payload), message="反馈已更新"
    )
