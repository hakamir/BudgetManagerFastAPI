from uuid import UUID
from pydantic import BaseModel, ConfigDict
from app.schemas.category import CategoryItemOut
from app.schemas.icon import IconOut


class CategoryGroupItem(BaseModel):
    public_id: UUID
    name: str
    icon: IconOut | None


class CategoryGroupItemOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    public_id: UUID
    name: str
    icon: IconOut | None

class CategoryGroupWithCategoriesOut(CategoryGroupItemOut):
    categories: list[CategoryItemOut]

