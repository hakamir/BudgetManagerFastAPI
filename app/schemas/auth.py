from pydantic import BaseModel, EmailStr, Field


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
