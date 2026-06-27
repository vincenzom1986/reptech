from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Integer, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.types import JSON

from app.db import Base


class MappingTemplate(Base):
    __tablename__ = "mapping_templates"
    __table_args__ = (UniqueConstraint("org_id", "fingerprint"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    org_id: Mapped[int] = mapped_column(ForeignKey("organizations.id"), index=True)
    fingerprint: Mapped[str] = mapped_column(String(64), index=True)
    source_tool: Mapped[str | None] = mapped_column(String(128), default=None)
    mapping: Mapped[dict] = mapped_column(JSON)
    sample_headers: Mapped[list | None] = mapped_column(JSON, default=None)
    times_used: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), default=None, onupdate=func.now()
    )
