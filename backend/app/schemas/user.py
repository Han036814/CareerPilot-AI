from datetime import datetime

from pydantic import BaseModel, EmailStr, Field


class UserProfileOut(BaseModel):
    real_name: str | None = None
    phone: str | None = None
    gender: str | None = None
    city: str | None = None
    education: str | None = None
    years_of_experience: int | None = None
    target_position: str | None = None
    target_city: str | None = None
    expected_salary: str | None = None
    bio: str | None = None

    model_config = {"from_attributes": True}


class UserOut(BaseModel):
    id: int
    email: EmailStr
    nickname: str
    avatar_url: str | None = None
    role: str
    is_active: bool
    created_at: datetime
    profile: UserProfileOut | None = None

    model_config = {"from_attributes": True}


class UserProfileUpdate(BaseModel):
    nickname: str | None = Field(default=None, min_length=2, max_length=64)
    avatar_url: str | None = Field(default=None, max_length=512)
    real_name: str | None = Field(default=None, max_length=64)
    phone: str | None = Field(default=None, max_length=32)
    gender: str | None = Field(default=None, max_length=16)
    city: str | None = Field(default=None, max_length=64)
    education: str | None = Field(default=None, max_length=64)
    years_of_experience: int | None = Field(default=None, ge=0, le=50)
    target_position: str | None = Field(default=None, max_length=128)
    target_city: str | None = Field(default=None, max_length=64)
    expected_salary: str | None = Field(default=None, max_length=64)
    bio: str | None = None


class PasswordChangeRequest(BaseModel):
    old_password: str = Field(min_length=6, max_length=72)
    new_password: str = Field(min_length=8, max_length=72)
