from pydantic import BaseModel, ConfigDict


class IconOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    src: str
