from pydantic import BaseModel, EmailStr, Field


class Register(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8)

    model_config = {"extra": "forbid"}


class Login(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1)

    model_config = {"extra": "forbid"}


class AuthResponse(BaseModel):
    message: str
    user_id: int
