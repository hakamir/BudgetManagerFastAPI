from pydantic import BaseModel, ConfigDict


class ProfileResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    firstname: str | None
    lastname: str | None
    avatar_url: str | None = None
    currency: str
    locale: str
    timezone: str
    is_completed: bool