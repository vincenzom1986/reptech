from datetime import datetime

from sqlalchemy import DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.types import JSON

from app.db import Base


class Mention(Base):
    __tablename__ = "mentions"

    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"), index=True)
    dataset_id: Mapped[int | None] = mapped_column(ForeignKey("datasets.id"), default=None)

    source_tool: Mapped[str | None] = mapped_column(String(128), default=None)
    channel: Mapped[str | None] = mapped_column(String(64), default=None, index=True)
    external_id: Mapped[str | None] = mapped_column(String(256), default=None)
    url: Mapped[str | None] = mapped_column(Text, default=None)

    text: Mapped[str | None] = mapped_column(Text, default=None)
    language: Mapped[str | None] = mapped_column(String(16), default=None)
    published_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), default=None, index=True
    )
    media_type: Mapped[str | None] = mapped_column(String(32), default=None)

    author_handle: Mapped[str | None] = mapped_column(String(256), default=None)
    author_name: Mapped[str | None] = mapped_column(String(256), default=None)
    author_followers: Mapped[int | None] = mapped_column(Integer, default=None)

    likes: Mapped[int | None] = mapped_column(Integer, default=None)
    comments: Mapped[int | None] = mapped_column(Integer, default=None)
    shares: Mapped[int | None] = mapped_column(Integer, default=None)
    views: Mapped[int | None] = mapped_column(Integer, default=None)
    reach: Mapped[int | None] = mapped_column(Integer, default=None)
    engagement: Mapped[float | None] = mapped_column(Float, default=None)
    sentiment: Mapped[float | None] = mapped_column(Float, default=None)

    country: Mapped[str | None] = mapped_column(String(64), default=None)
    raw: Mapped[dict | None] = mapped_column(JSON, default=None)
