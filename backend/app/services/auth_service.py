from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.core.security import create_access_token, hash_password, verify_password
from app.models.user import User
from app.repositories.user_repository import UserRepository
from app.schemas.auth import LoginRequest, RegisterRequest, TokenResponse, UserBrief
from app.schemas.user import PasswordChangeRequest, UserOut, UserProfileUpdate


class AuthService:
    def __init__(self, db: Session):
        self.repo = UserRepository(db)

    def register(self, payload: RegisterRequest) -> TokenResponse:
        if self.repo.get_by_email(payload.email):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="该邮箱已被注册",
            )
        if not any(c.isalpha() for c in payload.password) or not any(
            c.isdigit() for c in payload.password
        ):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="密码需同时包含字母和数字",
            )

        user = self.repo.create_user(
            email=payload.email,
            password_hash=hash_password(payload.password),
            nickname=payload.nickname.strip(),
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
