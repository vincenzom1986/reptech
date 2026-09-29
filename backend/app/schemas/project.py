from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict


ProjectKind = Literal["listening", "reptech"]


class ProjectCreate(BaseModel):
    name: str
    description: str | None = None
    kind: ProjectKind = "listening"


class ProjectOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    description: str | None
    kind: str = "listening"
    created_at: datetime


class ProjectUpdate(BaseModel):
    name: str
