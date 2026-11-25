from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import get_current_user
from app.models.user import User
from app.schemas.common import ApiResponse, MessageResponse
from app.schemas.user import PasswordChangeRequest, UserOut, UserProfileUpdate
from app.services.auth_service import AuthService


router = APIRouter()


@router.get("/me", response_model=ApiResponse[UserOut])
def get_my_profile(current_user: User = Depends(get_current_user)):
    return ApiResponse(data=UserOut.model_validate(current_user))


@router.put("/me", response_model=ApiResponse[UserOut])
def update_my_profile(
    payload: UserProfileUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    data = AuthService(db).update_profile(current_user, payload)
    return ApiResponse(data=data, message="资料已更新")


@router.post("/me/password", response_model=ApiResponse[MessageResponse])
def change_password(
    payload: PasswordChangeRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    AuthService(db).change_password(current_user, payload)
    return ApiResponse(data=MessageResponse(message="密码已修改"), message="密码已修改")
