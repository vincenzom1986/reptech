from datetime import datetime

from pydantic import BaseModel, ConfigDict


class MentionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    project_id: int
    channel: str | None
    source_tool: str | None
    author_handle: str | None
    author_name: str | None
    text: str | None
    url: str | None
    language: str | None
    published_at: datetime | None
    media_type: str | None
    likes: int | None
    comments: int | None
    shares: int | None
    views: int | None
    reach: int | None
    engagement: float | None
    sentiment: float | None
    country: str | None
