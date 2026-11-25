from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.ai.career_advisor import CareerAdvisor
from app.core.database import get_db
from app.core.deps import get_current_user
from app.models.user import User
from app.schemas.advisor import (
    AdvisorStatus,
    ConversationCreate,
    ConversationDetail,
    ConversationOut,
    ConversationUpdate,
    MessageCreate,
    MessageOut,
)
from app.schemas.common import ApiResponse, MessageResponse
from app.services.advisor_service import AdvisorService


router = APIRouter()


@router.get("/status", response_model=ApiResponse[AdvisorStatus])
def advisor_status(current_user: User = Depends(get_current_user)):
    _ = current_user
    return ApiResponse(data=AdvisorStatus(**CareerAdvisor().status()))


@router.get("/conversations", response_model=ApiResponse[list[ConversationOut]])
def list_conversations(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return ApiResponse(data=AdvisorService(db).list_conversations(current_user))


@router.post("/conversations", response_model=ApiResponse[ConversationOut])
def create_conversation(
    payload: ConversationCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return ApiResponse(
        data=AdvisorService(db).create_conversation(current_user, payload),
        message="会话已创建",
    )


@router.get("/conversations/{conv_id}", response_model=ApiResponse[ConversationDetail])
def get_conversation(
    conv_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return ApiResponse(data=AdvisorService(db).get_conversation(current_user, conv_id))


@router.put("/conversations/{conv_id}", response_model=ApiResponse[ConversationOut])
def rename_conversation(
    conv_id: int,
    payload: ConversationUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return ApiResponse(data=AdvisorService(db).rename(current_user, conv_id, payload), message="已重命名")


@router.delete("/conversations/{conv_id}", response_model=ApiResponse[MessageResponse])
def delete_conversation(
    conv_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    AdvisorService(db).delete(current_user, conv_id)
    return ApiResponse(data=MessageResponse(message="会话已删除"), message="会话已删除")


@router.post("/conversations/{conv_id}/messages", response_model=ApiResponse[MessageOut])
def send_message(
    conv_id: int,
    payload: MessageCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    # On success would return assistant message; currently always 503 after saving user msg
    data = AdvisorService(db).send_message(current_user, conv_id, payload)
    return ApiResponse(data=data)
