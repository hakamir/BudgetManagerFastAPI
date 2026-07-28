from typing import Generic, TypeVar

from pydantic import BaseModel

from app.schemas.category_group import CategoryGroupItemOut, CategoryGroupWithCategoriesOut

T = TypeVar('T')

class CategoryTypeGroups(BaseModel, Generic[T]):
    expense: list[T]
    income: list[T]


class CategoryGroupsResponse(BaseModel):
    locale: str

    system: CategoryTypeGroups[CategoryGroupItemOut]
    user: CategoryTypeGroups[CategoryGroupItemOut]


class CategoryGroupsWithCategoriesResponse(BaseModel):
    locale: str

    system: CategoryTypeGroups[CategoryGroupWithCategoriesOut]
    user: CategoryTypeGroups[CategoryGroupWithCategoriesOut]