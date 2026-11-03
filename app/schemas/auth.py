from typing import Annotated

from pydantic import BaseModel, EmailStr, Field, AfterValidator

def _normalize_email(v: str) -> str:
    return v.lower()

def _check_password_policy(v: str) -> str:
    if len(v) < 12:
        raise ValueError("Password must be at least 12 characters long")
    if len(v) > 128:
        raise ValueError("Password is too long")
    return v

Email = Annotated[EmailStr, AfterValidator(_normalize_email)]
Password = Annotated[str, AfterValidator(_check_password_policy)]

class Register(BaseModel):
    email: Email
    password: Password

    model_config = {"extra": "forbid"}


class Login(BaseModel):
    email: Email
    password: str = Field(min_length=1, max_length=128)

    model_config = {"extra": "forbid"}


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"


class MessageResponse(BaseModel):
    message: str


class ForgotPassword(BaseModel):
    email: Email


class ResetPassword(BaseModel):
    token: str = Field(min_length=20, max_length=200)
    new_password: Password