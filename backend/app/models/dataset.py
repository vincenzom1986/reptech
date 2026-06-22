from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.types import JSON

from app.db import Base


class Dataset(Base):
    __tablename__ = "datasets"

    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"))
    filename: Mapped[str] = mapped_column(String(512))
    source_tool: Mapped[str | None] = mapped_column(String(128), default=None)
    rows_total: Mapped[int] = mapped_column(Integer, default=0)
    rows_ok: Mapped[int] = mapped_column(Integer, default=0)
    rows_skipped: Mapped[int] = mapped_column(Integer, default=0)
    status: Mapped[str] = mapped_column(String(32), default="done")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    # M2: motore auto-adattivo
    upload_id: Mapped[str | None] = mapped_column(String(64), default=None, index=True)
    fingerprint: Mapped[str | None] = mapped_column(String(64), default=None)
    mapping: Mapped[dict | None] = mapped_column(JSON, default=None)
    warnings: Mapped[list | None] = mapped_column(JSON, default=None)
    file_format: Mapped[str | None] = mapped_column(String(16), default=None)
    encoding: Mapped[str | None] = mapped_column(String(32), default=None)
    delimiter: Mapped[str | None] = mapped_column(String(8), default=None)
    granularity: Mapped[str | None] = mapped_column(String(16), default=None)
    staging_path: Mapped[str | None] = mapped_column(String(1024), default=None)
