from urllib.parse import urlencode

from fastapi import APIRouter, Depends, Query
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import get_db
from app.core.deps import get_current_user
from app.models.user import User
from app.schemas.auth import (
    AdminRegisterRequest,
    EmailCodeLoginRequest,
    EmailCodeSendRequest,
    LoginRequest,
    PasswordResetRequest,
    PhoneLoginRequest,
    PhonePasswordResetRequest,
    RegisterRequest,
    SmsCodeLoginRequest,
    SmsCodeSendRequest,
    TokenResponse,
)
from app.schemas.common import ApiResponse, MessageResponse
from app.schemas.user import UserOut
from app.services.auth_service import AuthService
from app.services.oauth_service import OAuthService


router = APIRouter()


@router.post("/register", response_model=ApiResponse[TokenResponse])
def register(payload: RegisterRequest, db: Session = Depends(get_db)):
    data = AuthService(db).register(payload)
    return ApiResponse(data=data, message="注册成功")


@router.post("/register/admin", response_model=ApiResponse[TokenResponse])
def register_admin(payload: AdminRegisterRequest, db: Session = Depends(get_db)):
    data = AuthService(db).register_admin(payload)
    return ApiResponse(data=data, message="管理员注册成功")


@router.post("/login", response_model=ApiResponse[TokenResponse])
def login(payload: LoginRequest, db: Session = Depends(get_db)):
    data = AuthService(db).login(payload)
    return ApiResponse(data=data, message="登录成功")


@router.post("/login/qq-email", response_model=ApiResponse[TokenResponse])
def login_qq_email(payload: LoginRequest, db: Session = Depends(get_db)):
    """QQ 邮箱专用登录：仅允许 @qq.com / @foxmail.com。"""
    data = AuthService(db).login(payload, require_qq_email=True)
    return ApiResponse(data=data, message="QQ 邮箱登录成功")


@router.post("/login/phone", response_model=ApiResponse[TokenResponse])
def login_phone(payload: PhoneLoginRequest, db: Session = Depends(get_db)):
    data = AuthService(db).login_by_phone(payload)
    return ApiResponse(data=data, message="登录成功")


@router.post("/email-code/send", response_model=ApiResponse[MessageResponse])
def send_email_code(payload: EmailCodeSendRequest, db: Session = Depends(get_db)):
    AuthService(db).send_email_code(payload)
    return ApiResponse(
        data=MessageResponse(message="验证码已发送，5 分钟内有效"),
        message="验证码已发送，5 分钟内有效",
    )


@router.post("/login/email-code", response_model=ApiResponse[TokenResponse])
def login_email_code(payload: EmailCodeLoginRequest, db: Session = Depends(get_db)):
    data = AuthService(db).login_by_email_code(payload)
    return ApiResponse(data=data, message="登录成功")


@router.post("/password/reset", response_model=ApiResponse[MessageResponse])
def reset_password(payload: PasswordResetRequest, db: Session = Depends(get_db)):
    AuthService(db).reset_password(payload)
    return ApiResponse(
        data=MessageResponse(message="密码重置成功"),
        message="密码重置成功",
    )


@router.post("/password/reset/phone", response_model=ApiResponse[MessageResponse])
def reset_password_by_phone(payload: PhonePasswordResetRequest, db: Session = Depends(get_db)):
    AuthService(db).reset_password_by_phone(payload)
    return ApiResponse(
        data=MessageResponse(message="密码重置成功"),
        message="密码重置成功",
    )


@router.post("/sms-code/send", response_model=ApiResponse[MessageResponse])
def send_sms_code(payload: SmsCodeSendRequest, db: Session = Depends(get_db)):
    AuthService(db).send_sms_code(payload)
    return ApiResponse(
        data=MessageResponse(message="验证码已发送，5 分钟内有效"),
        message="验证码已发送，5 分钟内有效",
    )


@router.post("/login/sms-code", response_model=ApiResponse[TokenResponse])
def login_sms_code(payload: SmsCodeLoginRequest, db: Session = Depends(get_db)):
    data = AuthService(db).login_by_sms_code(payload)
    return ApiResponse(data=data, message="登录成功")


@router.get("/oauth/providers")
def oauth_providers(db: Session = Depends(get_db)):
    return ApiResponse(data=OAuthService(db).providers_status())


@router.get("/oauth/{provider}/start")
def oauth_start(
    provider: str,
    remember: bool = Query(default=True),
    redirect: bool = Query(default=True),
    db: Session = Depends(get_db),
):
    try:
        url = OAuthService(db).build_authorize_url(provider, remember=remember)
    except Exception as exc:  # noqa: BLE001
        detail = getattr(exc, "detail", None) or str(exc)
        if redirect:
            q = urlencode({"error": str(detail)[:300]})
            return RedirectResponse(url=f"{settings.oauth_frontend_callback}?{q}", status_code=302)
        from fastapi import HTTPException

        raise HTTPException(status_code=400, detail=detail) from exc
    if redirect:
        return RedirectResponse(url=url, status_code=302)
    return ApiResponse(data={"authorize_url": url, "provider": provider})


@router.get("/oauth/{provider}/callback")
def oauth_callback(
    provider: str,
    code: str = Query(default=""),
    state: str = Query(default=""),
    db: Session = Depends(get_db),
):
    try:
        token, remember = OAuthService(db).handle_callback(provider, code=code, state=state)
    except Exception as exc:  # noqa: BLE001
        detail = getattr(exc, "detail", None) or str(exc)
        q = urlencode({"error": str(detail)[:300]})
        return RedirectResponse(url=f"{settings.oauth_frontend_callback}?{q}", status_code=302)

    q = urlencode(
        {
            "token": token.access_token,
            "remember": "1" if remember else "0",
            "provider": provider,
        }
    )
    return RedirectResponse(url=f"{settings.oauth_frontend_callback}?{q}", status_code=302)


@router.get("/me", response_model=ApiResponse[UserOut])
def me(current_user: User = Depends(get_current_user)):
    return ApiResponse(data=UserOut.model_validate(current_user), message="ok")


@router.post("/logout", response_model=ApiResponse[MessageResponse])
def logout(current_user: User = Depends(get_current_user)):
    _ = current_user
    return ApiResponse(data=MessageResponse(message="已退出登录"), message="已退出登录")
