from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import get_current_user, require_ai_quota
from app.models.user import User
from app.schemas.common import ApiResponse, MessageResponse
from app.schemas.skill import (
    GapAnalysisCreate,
    GapAnalysisOut,
    SkillConfirmRequest,
    SkillCreate,
    SkillHistoryOut,
    SkillOut,
    SkillOverview,
    SkillUpdate,
    SyncFromResumeRequest,
    SyncFromResumeResult,
)
from app.services.skill_gap_service import SkillGapService
from app.services.skill_service import SkillService


router = APIRouter()


@router.get("/overview", response_model=ApiResponse[SkillOverview])
def skills_overview(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return ApiResponse(data=SkillService(db).overview(current_user))


@router.get("/history", response_model=ApiResponse[list[SkillHistoryOut]])
def skills_history(
    skill_id: int | None = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return ApiResponse(data=SkillService(db).history(current_user, skill_id=skill_id))


@router.post("/sync-from-resume", response_model=ApiResponse[SyncFromResumeResult])
def sync_from_resume(
    payload: SyncFromResumeRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    data = SkillService(db).sync_from_resume(current_user, payload)
    return ApiResponse(data=data, message=data.message)


@router.post("/gap-analysis", response_model=ApiResponse[GapAnalysisOut])
def create_gap_analysis(
    payload: GapAnalysisCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_ai_quota),
):
    data = SkillGapService(db).analyze(current_user, payload)
    return ApiResponse(
        data=data,
        message="差距分析完成（基于 Phase 3 rule-match-v1，优先级为 Phase 5 规则）",
    )


@router.get("/gap-analysis/{analysis_id}", response_model=ApiResponse[GapAnalysisOut])
def get_gap_analysis(
    analysis_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return ApiResponse(data=SkillGapService(db).get(current_user, analysis_id))


@router.get("", response_model=ApiResponse[list[SkillOut]])
def list_skills(
    category: str | None = None,
    status: str | None = None,
    source: str | None = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return ApiResponse(
        data=SkillService(db).list(
            current_user, category=category, status=status, source=source
        )
    )


@router.post("", response_model=ApiResponse[SkillOut])
def create_skill(
    payload: SkillCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return ApiResponse(data=SkillService(db).create(current_user, payload), message="技能已添加")


@router.get("/{skill_id}", response_model=ApiResponse[SkillOut])
def get_skill(
    skill_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return ApiResponse(data=SkillService(db).get(current_user, skill_id))


@router.put("/{skill_id}", response_model=ApiResponse[SkillOut])
def update_skill(
    skill_id: int,
    payload: SkillUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return ApiResponse(
        data=SkillService(db).update(current_user, skill_id, payload),
        message="技能已更新",
    )


@router.delete("/{skill_id}", response_model=ApiResponse[MessageResponse])
def delete_skill(
    skill_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    SkillService(db).delete(current_user, skill_id)
    return ApiResponse(data=MessageResponse(message="技能已删除"), message="技能已删除")


@router.post("/{skill_id}/confirm", response_model=ApiResponse[SkillOut])
def confirm_skill(
    skill_id: int,
    payload: SkillConfirmRequest | None = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    data = SkillService(db).confirm(current_user, skill_id, payload or SkillConfirmRequest())
    return ApiResponse(data=data, message="已记录用户确认掌握（不会伪装成简历解析结果）")
