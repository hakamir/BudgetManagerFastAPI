from app.models import User
from app.schemas.responses.users import UserMeResponse


def serialize_user_me(user: User) -> UserMeResponse:
    """The user and their profile: a 1:1 mapping, validated from the ORM relationships."""
    return UserMeResponse.model_validate(user)
