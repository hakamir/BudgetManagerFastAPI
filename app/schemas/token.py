from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel


class AccessTokenPayload(BaseModel):
    sub: int
    type: Literal["access"]
    exp: datetime
    iat: datetime
    jti: UUID
    sid: str