from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Integer, Text, func
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.types import JSON

from app.db import Base


class ProjectThemes(Base):
    __tablename__ = "project_themes"

    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"), index=True)
    themes: Mapped[list] = mapped_column(JSON)
    sample_size: Mapped[int | None] = mapped_column(Integer, default=None)
    model: Mapped[str | None] = mapped_column(Text, default=None)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    # count(Mention) del progetto al momento del popolamento assignments (marker
    # staleness del theme_store; None = assignments mai popolati per questa taxonomy)
    assignments_data_ver: Mapped[int | None] = mapped_column(Integer, default=None)
    # Appunti di costruzione della tassonomia (es. keyword scartate perché generiche/brand)
    meta: Mapped[dict | None] = mapped_column(JSON, default=None)
