from __future__ import annotations

import logging
import random
import smtplib
import ssl
from datetime import datetime, timedelta, timezone
from email.mime.text import MIMEText

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import create_access_token, hash_password, verify_password
from app.models.user import EmailVerificationCode, SmsVerificationCode, User
from app.repositories.user_repository import UserRepository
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
    UserBrief,
)
from app.schemas.user import PasswordChangeRequest, UserOut, UserProfileUpdate
from app.services.sms_sender import send_verify_sms

logger = logging.getLogger(__name__)

ADMIN_REGISTER_BLOCKED_EMAIL = "admin@careerpilot.ai"


class AuthService:
    def __init__(self, db: Session):
        self.db = db
        self.repo = UserRepository(db)

    def register(self, payload: RegisterRequest) -> TokenResponse:
        email = payload.email.strip().lower()
        phone = payload.phone.strip()
        if email == ADMIN_REGISTER_BLOCKED_EMAIL:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="管理员账号不开放注册",
            )
        if self.repo.get_by_email(email):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="该邮箱已被注册",
            )
        if self.repo.get_by_phone(phone):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="该手机号已注册",
            )
        if not any(c.isalpha() for c in payload.password) or not any(
            c.isdigit() for c in payload.password
        ):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="密码需同时包含字母和数字",
            )

        user = self.repo.create_user(
            email=email,
            password_hash=hash_password(payload.password),
            nickname=payload.nickname.strip(),
            role="user",
            phone=phone,
        )
        return self._token_response(user)

    def register_admin(self, payload: AdminRegisterRequest) -> TokenResponse:
        expected = (settings.admin_register_code or "").strip()
        if not expected or payload.invite_code.strip() != expected:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="内部验证码错误",
            )
        account = str(payload.email).strip().lower()
        if self.repo.get_by_email(account):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="该账号已被注册",
            )
        if not any(c.isalpha() for c in payload.password) or not any(
            c.isdigit() for c in payload.password
        ):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="密码需同时包含字母和数字",
            )
        nickname = (account.split("@")[0] if "@" in account else account)[:64] or "管理员"
        user = self.repo.create_user(
            email=account,
            password_hash=hash_password(payload.password),
            nickname=nickname,
            role="admin",
        )
        return self._token_response(user)

    def login(self, payload: LoginRequest, *, require_qq_email: bool = False) -> TokenResponse:
        email = payload.email.strip().lower()
        if require_qq_email and not self._is_qq_email(email):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="QQ 邮箱登录仅支持 @qq.com 或 @foxmail.com 邮箱",
            )
        user = self.repo.get_by_email(email)
        if user is None or not verify_password(payload.password, user.password_hash):
            hint = "邮箱或密码错误"
            if user is not None and user.oauth_provider:
                hint = f"该账号主要通过{user.oauth_provider}登录创建，请使用对应授权登录，或使用已设置的密码"
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail=hint if user is not None else "邮箱或密码错误",
            )
        if not user.is_active:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="账号已被禁用",
            )
        return self._token_response(user)

    def login_by_phone(self, payload: PhoneLoginRequest) -> TokenResponse:
        phone = payload.phone.strip()
        user = self.repo.get_by_phone(phone)
        if user is None or not verify_password(payload.password, user.password_hash):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="手机号或密码错误",
            )
        if not user.is_active:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="账号已被禁用",
            )
        return self._token_response(user)

    def send_email_code(self, payload: EmailCodeSendRequest) -> None:
        purpose = (payload.purpose or "login").strip().lower()
        if purpose not in {"login", "reset"}:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="验证码用途无效",
            )
        email = str(payload.email).strip().lower()
        if not self._is_qq_email(email):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="仅支持 QQ 邮箱验证码登录",
            )
        user = self.repo.get_by_email(email)
        if user is None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="该邮箱尚未注册，请先注册",
            )

        now = datetime.now(timezone.utc)
        recent = (
            self.db.query(EmailVerificationCode)
            .filter(
                EmailVerificationCode.email == email,
                EmailVerificationCode.expires_at > now,
                EmailVerificationCode.created_at >= now - timedelta(seconds=60),
            )
            .first()
        )
        if recent:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="发送过于频繁，请 60 秒后再试",
            )

        code = f"{random.randint(0, 999999):06d}"
        row = EmailVerificationCode(
            email=email,
            code=code,
            purpose=purpose,
            expires_at=now + timedelta(minutes=5),
            used=0,
            created_at=now,
        )
        self.db.add(row)
        self.db.commit()
        self.db.refresh(row)

        if not settings.email_code_configured:
            logger.info(
                "[DEV] %s %s验证码：%s（5 分钟内有效）",
                email,
                "密码重置" if purpose == "reset" else "登录",
                code,
            )
            return

        try:
            self._send_login_code_mail(email, code, purpose=purpose)
        except HTTPException:
            self.db.delete(row)
            self.db.commit()
            raise
        except Exception as exc:  # noqa: BLE001
            logger.warning("SMTP send failed: %s", exc)
            self.db.delete(row)
            self.db.commit()
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="验证码邮件发送失败，请稍后重试",
            ) from exc

    def reset_password(self, payload: PasswordResetRequest) -> None:
        email = str(payload.email).strip().lower()
        user = self.repo.get_by_email(email)
        if user is None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="该邮箱尚未注册，请先注册",
            )
        if not any(c.isalpha() for c in payload.new_password) or not any(
            c.isdigit() for c in payload.new_password
        ):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="密码需同时包含字母和数字",
            )

        now = datetime.now(timezone.utc)
        row = (
            self.db.query(EmailVerificationCode)
            .filter(
                EmailVerificationCode.email == email,
                EmailVerificationCode.used == 0,
                EmailVerificationCode.expires_at > now,
                EmailVerificationCode.purpose == "reset",
            )
            .order_by(EmailVerificationCode.created_at.desc())
            .first()
        )
        if row is None or row.code != payload.code.strip():
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="验证码错误或已过期",
            )

        row.used = 1
        user.password_hash = hash_password(payload.new_password)
        self.db.add(row)
        self.db.add(user)
        self.db.commit()

    def login_by_email_code(self, payload: EmailCodeLoginRequest) -> TokenResponse:
        email = str(payload.email).strip().lower()
        now = datetime.now(timezone.utc)
        row = (
            self.db.query(EmailVerificationCode)
            .filter(
                EmailVerificationCode.email == email,
                EmailVerificationCode.used == 0,
                EmailVerificationCode.expires_at > now,
                EmailVerificationCode.purpose == "login",
            )
            .order_by(EmailVerificationCode.created_at.desc())
            .first()
        )
        if row is None or row.code != payload.code.strip():
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="验证码错误或已过期",
            )
        row.used = 1
        self.db.add(row)
        self.db.commit()

        user = self.repo.get_by_email(email)
        if user is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="验证码错误或已过期",
            )
        if not user.is_active:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="账号已被禁用",
            )
        return self._token_response(user)

    def send_sms_code(self, payload: SmsCodeSendRequest) -> None:
        purpose = (payload.purpose or "login").strip().lower()
        if purpose not in {"login", "reset"}:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="验证码用途无效",
            )
        phone = payload.phone.strip()
        user = self.repo.get_by_phone(phone)
        if user is None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="该手机号尚未注册，请先注册",
            )

        now = datetime.now(timezone.utc)
        recent = (
            self.db.query(SmsVerificationCode)
            .filter(
                SmsVerificationCode.phone == phone,
                SmsVerificationCode.expires_at > now,
                SmsVerificationCode.created_at >= now - timedelta(seconds=60),
            )
            .first()
        )
        if recent:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="发送过于频繁，请 60 秒后再试",
            )

        code = f"{random.randint(0, 999999):06d}"

        if settings.aliyun_sms_configured:
            send_verify_sms(phone, code)
        else:
            logger.info(
                "[DEV] 手机号 %s %s验证码：%s（5 分钟内有效）",
                phone,
                "密码重置" if purpose == "reset" else "登录",
                code,
            )

        row = SmsVerificationCode(
            phone=phone,
            code=code,
            purpose=purpose,
            expires_at=now + timedelta(minutes=5),
            used=0,
            created_at=now,
        )
        self.db.add(row)
        self.db.commit()
        self.db.refresh(row)

    def reset_password_by_phone(self, payload: PhonePasswordResetRequest) -> None:
        phone = payload.phone.strip()
        user = self.repo.get_by_phone(phone)
        if user is None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="该手机号尚未注册，请先注册",
            )
        if not any(c.isalpha() for c in payload.new_password) or not any(
            c.isdigit() for c in payload.new_password
        ):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="密码需同时包含字母和数字",
            )

        now = datetime.now(timezone.utc)
        row = (
            self.db.query(SmsVerificationCode)
            .filter(
                SmsVerificationCode.phone == phone,
                SmsVerificationCode.used == 0,
                SmsVerificationCode.expires_at > now,
                SmsVerificationCode.purpose == "reset",
            )
            .order_by(SmsVerificationCode.created_at.desc())
            .first()
        )
        if row is None or row.code != payload.code.strip():
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="验证码错误或已过期",
            )

        row.used = 1
        user.password_hash = hash_password(payload.new_password)
        self.db.add(row)
        self.db.add(user)
        self.db.commit()

    def login_by_sms_code(self, payload: SmsCodeLoginRequest) -> TokenResponse:
        phone = payload.phone.strip()
        now = datetime.now(timezone.utc)
        row = (
            self.db.query(SmsVerificationCode)
            .filter(
                SmsVerificationCode.phone == phone,
                SmsVerificationCode.used == 0,
                SmsVerificationCode.expires_at > now,
                SmsVerificationCode.purpose == "login",
            )
            .order_by(SmsVerificationCode.created_at.desc())
            .first()
        )
        if row is None or row.code != payload.code.strip():
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="验证码错误或已过期",
            )
        row.used = 1
        self.db.add(row)
        self.db.commit()

        user = self.repo.get_by_phone(phone)
        if user is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="验证码错误或已过期",
            )
        if not user.is_active:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="账号已被禁用",
            )
        return self._token_response(user)

    @staticmethod
    def _send_login_code_mail(to_email: str, code: str, *, purpose: str = "login") -> None:
        is_reset = purpose == "reset"
        subject = "CareerPilot AI 密码重置验证码" if is_reset else "CareerPilot AI 登录验证码"
        action = "密码重置" if is_reset else "登录"
        msg = MIMEText(
            f"您的{action}验证码为 {code}，5 分钟内有效，请勿泄露给他人。",
            "plain",
            "utf-8",
        )
        msg["Subject"] = subject
        msg["From"] = f"{settings.email_from_name} <{settings.smtp_user}>"
        msg["To"] = to_email

        context = ssl.create_default_context()
        with smtplib.SMTP_SSL(
            settings.smtp_host,
            settings.smtp_port,
            context=context,
            timeout=20,
        ) as server:
            server.login(settings.smtp_user, settings.smtp_auth_code)
            server.sendmail(settings.smtp_user, [to_email], msg.as_string())

    @staticmethod
    def _is_qq_email(email: str) -> bool:
        return email.endswith("@qq.com") or email.endswith("@foxmail.com")

    def get_me(self, user: User) -> UserOut:
        return UserOut.model_validate(user)

    def update_profile(self, user: User, payload: UserProfileUpdate) -> UserOut:
        data = payload.model_dump(exclude_unset=True)
        if "nickname" in data and data["nickname"]:
            user.nickname = data.pop("nickname")
        if "avatar_url" in data:
            user.avatar_url = data.pop("avatar_url")

        if user.profile is None:
            from app.models.user import UserProfile

            user.profile = UserProfile(user_id=user.id)

        for key, value in data.items():
            setattr(user.profile, key, value)

        self.repo.save(user)
        refreshed = self.repo.get_by_id(user.id)
        return UserOut.model_validate(refreshed)

    def change_password(self, user: User, payload: PasswordChangeRequest) -> None:
        if not verify_password(payload.old_password, user.password_hash):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="原密码不正确",
            )
        if not any(c.isalpha() for c in payload.new_password) or not any(
            c.isdigit() for c in payload.new_password
        ):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="新密码需同时包含字母和数字",
            )
        user.password_hash = hash_password(payload.new_password)
        self.repo.save(user)

    def _token_response(self, user: User) -> TokenResponse:
        token = create_access_token(
            user.id,
            extra_claims={"role": user.role, "email": user.email},
        )
        return TokenResponse(
            access_token=token,
            user=UserBrief.model_validate(user),
        )
