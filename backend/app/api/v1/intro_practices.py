from fastapi import APIRouter, Depends, File, Query, UploadFile
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import get_current_user, require_ai_quota
from app.models.user import User
from app.schemas.common import ApiResponse, MessageResponse
from app.schemas.intro_practice import (
    IntroBehaviorEventsPayload,
    IntroPracticeCreate,
    IntroPracticeListResponse,
    IntroPracticeOut,
    IntroPracticeUpdate,
)
from app.schemas.intro_practice_score import (
    IntroPracticeScoreRequest,
    IntroScoreCompareResponse,
    IntroScoreHistoryResponse,
)
from app.services.intro_practice_service import IntroPracticeService

router = APIRouter()


@router.get("", response_model=ApiResponse[IntroPracticeListResponse])
def list_intro_practices(
    page: int = Query(1, ge=1),
    page_size: int = Query(10, ge=1, le=50),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return ApiResponse(data=IntroPracticeService(db).list(current_user, page, page_size))


@router.post("", response_model=ApiResponse[IntroPracticeOut])
def create_intro_practice(
    payload: IntroPracticeCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    data = IntroPracticeService(db).create(current_user, payload)
    return ApiResponse(data=data, message="训练记录已创建")


@router.get("/score-history", response_model=ApiResponse[IntroScoreHistoryResponse])
def intro_practice_score_history(
    limit: int = Query(30, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return ApiResponse(data=IntroPracticeService(db).score_history(current_user, limit=limit))


@router.get("/{session_id}", response_model=ApiResponse[IntroPracticeOut])
def get_intro_practice(
    session_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return ApiResponse(data=IntroPracticeService(db).get(current_user, session_id))


@router.put("/{session_id}", response_model=ApiResponse[IntroPracticeOut])
def update_intro_practice(
    session_id: int,
    payload: IntroPracticeUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    data = IntroPracticeService(db).update(current_user, session_id, payload)
    return ApiResponse(data=data, message="训练记录已更新")


@router.post("/{session_id}/analyze-audio", response_model=ApiResponse[IntroPracticeOut])
async def analyze_intro_practice_audio(
    session_id: int,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_ai_quota),
):
    data = await IntroPracticeService(db).analyze_audio(current_user, session_id, file)
    return ApiResponse(data=data, message="语音分析完成")


@router.post("/{session_id}/analyze", response_model=ApiResponse[IntroPracticeOut])
def analyze_intro_practice_report(
    session_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_ai_quota),
):
    data = IntroPracticeService(db).analyze_report(current_user, session_id)
    return ApiResponse(data=data, message="综合训练报告已生成")


@router.post("/{session_id}/score", response_model=ApiResponse[IntroPracticeOut])
def score_intro_practice(
    session_id: int,
    payload: IntroPracticeScoreRequest = IntroPracticeScoreRequest(),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_ai_quota),
):
    data = IntroPracticeService(db).score_session(current_user, session_id, payload)
    return ApiResponse(data=data, message="百分制评分已完成")


@router.get("/{session_id}/score-compare", response_model=ApiResponse[IntroScoreCompareResponse])
def intro_practice_score_compare(
    session_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return ApiResponse(data=IntroPracticeService(db).score_compare(current_user, session_id))


@router.put("/{session_id}/behavior-events", response_model=ApiResponse[IntroPracticeOut])
def put_intro_practice_behavior_events(
    session_id: int,
    payload: IntroBehaviorEventsPayload,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    data = IntroPracticeService(db).save_behavior_events(current_user, session_id, payload)
    return ApiResponse(data=data, message="行为事件已保存")


@router.delete("/{session_id}/behavior-events", response_model=ApiResponse[IntroPracticeOut])
def delete_intro_practice_behavior_events(
    session_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    data = IntroPracticeService(db).clear_behavior_events(current_user, session_id)
    return ApiResponse(data=data, message="行为事件已清除")


@router.delete("/{session_id}", response_model=ApiResponse[MessageResponse])
def delete_intro_practice(
    session_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    IntroPracticeService(db).delete(current_user, session_id)
    return ApiResponse(data=MessageResponse(message="训练记录已删除"), message="训练记录已删除")
