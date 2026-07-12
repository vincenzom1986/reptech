from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Integer, Text, func
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.types import JSON

from app.db import Base


class IndexConfig(Base):
    __tablename__ = "index_config"

    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"), unique=True, index=True)
    config: Mapped[dict] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None, onupdate=func.now())
    # marker staleness del brand_store (mirror di assignments_data_ver su ProjectThemes):
    # firma sha1 di tracked_brands + count(Mention) al momento del popolamento.
    brands_sig: Mapped[str | None] = mapped_column(Text, default=None)
    brand_data_ver: Mapped[int | None] = mapped_column(Integer, default=None)
    metrics_daily_ver: Mapped[int | None] = mapped_column(Integer, default=None)
