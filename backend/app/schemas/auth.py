import re

from pydantic import BaseModel, EmailStr, Field, field_validator


PHONE_RE = re.compile(r"^1\d{10}$")


def _validate_cn_phone(v: str) -> str:
    phone = (v or "").strip()
    if not PHONE_RE.match(phone):
        raise ValueError("请输入 11 位大陆手机号")
    return phone


class RegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=72)
    nickname: str = Field(min_length=2, max_length=64)
    phone: str

    @field_validator("phone")
    @classmethod
    def phone_must_be_cn_mobile(cls, v: str) -> str:
        return _validate_cn_phone(v)


class AdminRegisterRequest(BaseModel):
    email: str = Field(min_length=2, max_length=64)
    password: str = Field(min_length=8, max_length=72)
    invite_code: str = Field(min_length=6, max_length=20)

    @field_validator("email")
    @classmethod
    def account_must_be_nonempty(cls, v: str) -> str:
        account = (v or "").strip()
        if len(account) < 2:
            raise ValueError("请输入账号")
        return account


class LoginRequest(BaseModel):
    email: str = Field(min_length=1, max_length=255)
    password: str = Field(min_length=6, max_length=72)

    @field_validator("email")
    @classmethod
    def account_must_be_nonempty(cls, v: str) -> str:
        account = (v or "").strip()
        if not account:
            raise ValueError("请输入账号")
        return account


class EmailCodeSendRequest(BaseModel):
    email: EmailStr
    purpose: str = "login"


class EmailCodeLoginRequest(BaseModel):
    email: EmailStr
    code: str = Field(min_length=6, max_length=6)

    @field_validator("code")
    @classmethod
    def code_must_be_digits(cls, v: str) -> str:
        code = (v or "").strip()
        if not re.fullmatch(r"\d{6}", code):
            raise ValueError("请输入 6 位数字验证码")
        return code


class PasswordResetRequest(BaseModel):
    email: EmailStr
    code: str = Field(min_length=6, max_length=6)
    new_password: str = Field(min_length=8, max_length=72)

    @field_validator("code")
    @classmethod
    def code_must_be_digits(cls, v: str) -> str:
        code = (v or "").strip()
        if not re.fullmatch(r"\d{6}", code):
            raise ValueError("请输入 6 位数字验证码")
        return code


class PhoneLoginRequest(BaseModel):
    phone: str
    password: str = Field(min_length=6, max_length=72)

    @field_validator("phone")
    @classmethod
    def phone_must_be_cn_mobile(cls, v: str) -> str:
        return _validate_cn_phone(v)


class SmsCodeSendRequest(BaseModel):
    phone: str
    purpose: str = "login"

    @field_validator("phone")
    @classmethod
    def phone_must_be_cn_mobile(cls, v: str) -> str:
        return _validate_cn_phone(v)


class SmsCodeLoginRequest(BaseModel):
    phone: str
    code: str = Field(min_length=6, max_length=6)

    @field_validator("phone")
    @classmethod
    def phone_must_be_cn_mobile(cls, v: str) -> str:
        return _validate_cn_phone(v)

    @field_validator("code")
    @classmethod
    def code_must_be_digits(cls, v: str) -> str:
        code = (v or "").strip()
        if not re.fullmatch(r"\d{6}", code):
            raise ValueError("请输入 6 位数字验证码")
        return code


class PhonePasswordResetRequest(BaseModel):
    phone: str
    code: str = Field(min_length=6, max_length=6)
    new_password: str = Field(min_length=8, max_length=72)

    @field_validator("phone")
    @classmethod
    def phone_must_be_cn_mobile(cls, v: str) -> str:
        return _validate_cn_phone(v)

    @field_validator("code")
    @classmethod
    def code_must_be_digits(cls, v: str) -> str:
        code = (v or "").strip()
        if not re.fullmatch(r"\d{6}", code):
            raise ValueError("请输入 6 位数字验证码")
        return code


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: "UserBrief"


class UserBrief(BaseModel):
    id: int
    email: str
    nickname: str
    role: str
    avatar_url: str | None = None

    model_config = {"from_attributes": True}


TokenResponse.model_rebuild()
