from fastapi import APIRouter, Body, Depends, File, Form, Query, UploadFile  # Body used by pause/submit
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import get_current_user, require_ai_quota
from app.models.user import User
from app.schemas.common import ApiResponse
from app.schemas.interview import (
    AnswerSubmit,
    BehaviorSaveRequest,
    InterviewCreate,
    InterviewDetail,
    InterviewListResponse,
    InterviewReport,
    InterviewSubmitRequest,
)
from app.services.interview_service import InterviewService


router = APIRouter()


@router.get("", response_model=ApiResponse[InterviewListResponse])
def list_interviews(
    page: int = Query(1, ge=1),
    page_size: int = Query(10, ge=1, le=50),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return ApiResponse(data=InterviewService(db).list(current_user, page, page_size))


@router.post("", response_model=ApiResponse[InterviewDetail])
def create_interview(
    payload: InterviewCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    data = InterviewService(db).create(current_user, payload)
    return ApiResponse(data=data, message="面试已创建（规则出题）")


@router.get("/{interview_id}", response_model=ApiResponse[InterviewDetail])
def get_interview(
    interview_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return ApiResponse(data=InterviewService(db).get(current_user, interview_id))


@router.post("/{interview_id}/start", response_model=ApiResponse[InterviewDetail])
def start_interview(
    interview_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return ApiResponse(data=InterviewService(db).start(current_user, interview_id), message="面试已开始")


@router.post("/{interview_id}/pause", response_model=ApiResponse[InterviewDetail])
def pause_interview(
    interview_id: int,
    payload: BehaviorSaveRequest | None = Body(default=None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return ApiResponse(
        data=InterviewService(db).pause(current_user, interview_id, behavior=payload),
        message="面试已暂停",
    )


@router.post("/{interview_id}/behaviors", response_model=ApiResponse[InterviewDetail])
def save_behavior(
    interview_id: int,
    payload: BehaviorSaveRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return ApiResponse(
        data=InterviewService(db).save_behavior(current_user, interview_id, payload),
        message="行为数据已保存",
    )


@router.post("/{interview_id}/answers", response_model=ApiResponse[InterviewDetail])
def save_answer(
    interview_id: int,
    payload: AnswerSubmit,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return ApiResponse(data=InterviewService(db).answer(current_user, interview_id, payload), message="回答已保存")


@router.post("/{interview_id}/answers/audio", response_model=ApiResponse[InterviewDetail])
async def upload_answer_audio(
    interview_id: int,
    question_id: int = Form(...),
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_ai_quota),
):
    data = await InterviewService(db).answer_from_audio(
        current_user,
        interview_id,
        question_id,
        file,
    )
    return ApiResponse(data=data, message="语音识别成功，已写入回答")


@router.post("/{interview_id}/submit", response_model=ApiResponse[InterviewDetail])
def submit_interview(
    interview_id: int,
    payload: InterviewSubmitRequest | None = Body(default=None),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_ai_quota),
):
    behavior = payload.behavior if payload else None
    return ApiResponse(
        data=InterviewService(db).submit(current_user, interview_id, behavior=behavior),
        message="面试已提交",
    )


@router.get("/{interview_id}/report", response_model=ApiResponse[InterviewReport])
def interview_report(
    interview_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return ApiResponse(data=InterviewService(db).report(current_user, interview_id))


@router.post("/{interview_id}/evaluate", response_model=ApiResponse[InterviewDetail])
def evaluate_interview(
    interview_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_ai_quota),
):
    InterviewService(db).evaluate(current_user, interview_id)
    return ApiResponse(data=InterviewService(db).get(current_user, interview_id))
