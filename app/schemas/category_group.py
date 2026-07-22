from uuid import UUID

from pydantic import BaseModel, ConfigDict

from app.schemas.icon import IconOut


class CategoryGroupItem(BaseModel):
    public_id: UUID
    name: str
    icon: IconOut | None


class CategoryTypeGroups(BaseModel):
    expense: list[CategoryGroupItem]
    income: list[CategoryGroupItem]

class CategoryGroupOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    locale: str
    system: CategoryTypeGroups
    user: CategoryTypeGroups

