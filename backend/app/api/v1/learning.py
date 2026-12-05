from datetime import date

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import get_current_user, require_ai_quota
from app.models.user import User
from app.schemas.common import ApiResponse, MessageResponse
from app.schemas.learning import (
    LearningAnalyticsOverview,
    LearningPathCreate,
    LearningPathDetail,
    LearningPathOut,
    LearningPathUpdate,
    LearningProgressBundle,
    LearningRecordCreate,
    LearningRecordOut,
    LearningResourceCreate,
    LearningResourceOut,
    LearningResourceUpdate,
    LearningSkillGrowth,
    LearningTaskOut,
    LearningTaskUpdate,
    LearningTrends,
    TaskCompleteResult,
)
from app.services.learning_analytics_service import LearningAnalyticsService
from app.services.learning_service import LearningService


router = APIRouter()


# ---- analytics (static paths first) ----

@router.get("/analytics/overview", response_model=ApiResponse[LearningAnalyticsOverview])
def analytics_overview(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return ApiResponse(data=LearningAnalyticsService(db).overview(current_user))


@router.get("/analytics/trends", response_model=ApiResponse[LearningTrends])
def analytics_trends(
    date_from: date | None = None,
    date_to: date | None = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return ApiResponse(
        data=LearningAnalyticsService(db).trends(current_user, date_from, date_to)
    )


@router.get("/analytics/skills", response_model=ApiResponse[LearningSkillGrowth])
def analytics_skills(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return ApiResponse(data=LearningAnalyticsService(db).skills_growth(current_user))


@router.get("/analytics/progress", response_model=ApiResponse[LearningProgressBundle])
def analytics_progress(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return ApiResponse(data=LearningAnalyticsService(db).progress_bundle(current_user))


# ---- resources ----

@router.get("/resources", response_model=ApiResponse[list[LearningResourceOut]])
def list_resources(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return ApiResponse(data=LearningService(db).list_resources(current_user))


@router.post("/resources", response_model=ApiResponse[LearningResourceOut])
def create_resource(
    payload: LearningResourceCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return ApiResponse(
        data=LearningService(db).create_resource(current_user, payload),
        message="资源已添加",
    )


@router.put("/resources/{resource_id}", response_model=ApiResponse[LearningResourceOut])
def update_resource(
    resource_id: int,
    payload: LearningResourceUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return ApiResponse(
        data=LearningService(db).update_resource(current_user, resource_id, payload),
        message="资源已更新",
    )


@router.delete("/resources/{resource_id}", response_model=ApiResponse[MessageResponse])
def delete_resource(
    resource_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    LearningService(db).delete_resource(current_user, resource_id)
    return ApiResponse(data=MessageResponse(message="资源已删除"), message="资源已删除")


# ---- tasks ----

@router.get("/tasks", response_model=ApiResponse[list[LearningTaskOut]])
def list_tasks(
    path_id: int | None = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return ApiResponse(data=LearningService(db).list_tasks(current_user, path_id=path_id))


@router.get("/tasks/{task_id}", response_model=ApiResponse[LearningTaskOut])
def get_task(
    task_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return ApiResponse(data=LearningService(db).get_task(current_user, task_id))


@router.put("/tasks/{task_id}", response_model=ApiResponse[LearningTaskOut])
def update_task(
    task_id: int,
    payload: LearningTaskUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return ApiResponse(data=LearningService(db).update_task(current_user, task_id, payload))


@router.post("/tasks/{task_id}/start", response_model=ApiResponse[LearningTaskOut])
def start_task(
    task_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return ApiResponse(
        data=LearningService(db).start_task(current_user, task_id),
        message="已开始学习",
    )


@router.post("/tasks/{task_id}/complete", response_model=ApiResponse[TaskCompleteResult])
def complete_task(
    task_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    data = LearningService(db).complete_task(current_user, task_id)
    return ApiResponse(data=data, message=data.confirm_skill_hint)


@router.post("/tasks/{task_id}/skip", response_model=ApiResponse[TaskCompleteResult])
def skip_task(
    task_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    data = LearningService(db).skip_task(current_user, task_id)
    return ApiResponse(data=data, message=data.confirm_skill_hint)


@router.post("/tasks/{task_id}/records", response_model=ApiResponse[LearningRecordOut])
def add_record(
    task_id: int,
    payload: LearningRecordCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return ApiResponse(
        data=LearningService(db).add_record(current_user, task_id, payload),
        message="学习记录已保存",
    )


# ---- paths ----

@router.get("/paths", response_model=ApiResponse[list[LearningPathOut]])
def list_paths(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return ApiResponse(data=LearningService(db).list_paths(current_user))


@router.post("/paths", response_model=ApiResponse[LearningPathDetail])
def create_path(
    payload: LearningPathCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_ai_quota),
):
    data = LearningService(db).create_path(current_user, payload)
    return ApiResponse(data=data, message=data.disclaimer)


@router.get("/paths/{path_id}", response_model=ApiResponse[LearningPathDetail])
def get_path(
    path_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return ApiResponse(data=LearningService(db).get_path(current_user, path_id))


@router.put("/paths/{path_id}", response_model=ApiResponse[LearningPathOut])
def update_path(
    path_id: int,
    payload: LearningPathUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return ApiResponse(data=LearningService(db).update_path(current_user, path_id, payload))


@router.delete("/paths/{path_id}", response_model=ApiResponse[MessageResponse])
def delete_path(
    path_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    LearningService(db).delete_path(current_user, path_id)
    return ApiResponse(data=MessageResponse(message="学习路线已删除"), message="学习路线已删除")


@router.post("/paths/{path_id}/pause", response_model=ApiResponse[LearningPathOut])
def pause_path(
    path_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return ApiResponse(data=LearningService(db).pause_path(current_user, path_id), message="已暂停")


@router.post("/paths/{path_id}/resume", response_model=ApiResponse[LearningPathOut])
def resume_path(
    path_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return ApiResponse(data=LearningService(db).resume_path(current_user, path_id), message="已继续")


@router.post("/paths/{path_id}/complete", response_model=ApiResponse[LearningPathOut])
def complete_path(
    path_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return ApiResponse(
        data=LearningService(db).complete_path(current_user, path_id),
        message="路线已标记完成",
    )


@router.post("/paths/{path_id}/replan", response_model=ApiResponse[LearningPathDetail])
def replan_path(
    path_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_ai_quota),
):
    data = LearningService(db).replan_path(current_user, path_id)
    return ApiResponse(data=data, message="已按规则重新规划（进度已重算）")
