from uuid import UUID
from pydantic import BaseModel, ConfigDict
from app.schemas.icon import IconOut


class CategoryItemOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    public_id: UUID
    name: str
    icon: IconOut | None

