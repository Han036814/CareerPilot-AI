from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import get_current_user, require_ai_quota
from app.models.user import User
from app.schemas.common import ApiResponse, MessageResponse
from app.schemas.matching import (
    MatchCreateRequest,
    MatchDetailOut,
    MatchListResponse,
    SkillGapReport,
)
from app.services.matching_service import MatchingService


router = APIRouter()


@router.post("", response_model=ApiResponse[MatchDetailOut])
def create_match(
    payload: MatchCreateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_ai_quota),
):
    data = MatchingService(db).create(current_user, payload)
    return ApiResponse(data=data, message="匹配完成（规则算法）")


@router.get("", response_model=ApiResponse[MatchListResponse])
def list_matches(
    page: int = Query(1, ge=1),
    page_size: int = Query(10, ge=1, le=50),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return ApiResponse(data=MatchingService(db).list(current_user, page, page_size))


@router.get("/{match_id}", response_model=ApiResponse[MatchDetailOut])
def get_match(
    match_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return ApiResponse(data=MatchingService(db).get(current_user, match_id))


@router.delete("/{match_id}", response_model=ApiResponse[MessageResponse])
def delete_match(
    match_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    MatchingService(db).delete(current_user, match_id)
    return ApiResponse(data=MessageResponse(message="匹配记录已删除"), message="匹配记录已删除")


@router.get("/{match_id}/skill-gaps", response_model=ApiResponse[SkillGapReport])
def skill_gaps(
    match_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return ApiResponse(data=MatchingService(db).skill_gaps(current_user, match_id))
