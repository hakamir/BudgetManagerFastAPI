from typing import Annotated

from pydantic import BaseModel, EmailStr, Field, AfterValidator


class Register(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8)

    model_config = {"extra": "forbid"}


class Login(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1)

    model_config = {"extra": "forbid"}


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"


class MessageResponse(BaseModel):
    message: str

def _check_password_policy(v: str) -> str:
    if len(v) < 12:
        raise ValueError("Password must be at least 12 characters long")
    if len(v) > 128:                       # évite de hasher des entrées géantes (DoS)
        raise ValueError("Password is too long")
    return v


Password = Annotated[str, AfterValidator(_check_password_policy)]  # à réutiliser dans Register / ChangePassword


class ForgotPassword(BaseModel):
    email: EmailStr


class ResetPassword(BaseModel):
    token: str = Field(min_length=20, max_length=200)
    new_password: Password