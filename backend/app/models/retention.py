"""Tempi di conservazione dei dati per progetto (RNF-PRIV-OBB-004).

Una riga per progetto: mesi di conservazione dei contenuti social/interazioni digitali e degli
articoli di stampa (NULL = per tutta la durata del contratto). La cancellazione allo scadere dei
termini la esegue il job giornaliero (`app/reptech/retention.py`); `last_run_*` ne conservano
l'ultimo esito per l'interfaccia. Cancellata in `delete_project_cascade`.
"""
from datetime import datetime

from sqlalchemy import JSON, DateTime, ForeignKey, Integer, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


class RetentionPolicy(Base):
    __tablename__ = "retention_policy"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"), unique=True, index=True)
    social_months: Mapped[int | None] = mapped_column(Integer, default=None)
    news_months: Mapped[int | None] = mapped_column(Integer, default=None)
    updated_by: Mapped[str | None] = mapped_column(Text, default=None)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
    last_run_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)
    last_run_result: Mapped[dict | None] = mapped_column(JSON, default=None)
