from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr
from app.schemas.auth import Password


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    public_id: UUID
    email: EmailStr
    role: str
    is_active: bool
    created_at: datetime


class UserUpdate(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    email: EmailStr | None = None


class UpdateProfile(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    firstname: str
    lastname: str
    currency: str
    locale: str
    timezone: str


class ChangePassword(BaseModel):
    old_password: Password
    new_password: Password
