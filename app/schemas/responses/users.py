from uuid import UUID

from pydantic import BaseModel, ConfigDict

from app.models.user import UserRole
from app.schemas.responses.profiles import ProfileResponse


class UserMeResponse(BaseModel):
    public_id: UUID
    email: str
    role: UserRole
    profile: ProfileResponse

    model_config = ConfigDict(from_attributes=True)