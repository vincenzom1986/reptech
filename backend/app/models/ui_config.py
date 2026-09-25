"""Configurazione dell'interfaccia gestita dal Supervisor.

- `HelpEntry` (RNF-ACC-OBB-003): testo dell'help online per sezione e pubblico, per organizzazione;
  se manca vale il testo predefinito (`app/help/defaults.py`).
- `FieldRule` (RNF-ACC-OBB-005): regola di validazione di un campo compilato dagli utenti, per
  progetto; se manca vale la regola predefinita (`app/reptech/field_rules.py`).
"""
from datetime import datetime

from sqlalchemy import JSON, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


class HelpEntry(Base):
    __tablename__ = "help_entry"
    __table_args__ = (UniqueConstraint("org_id", "section", "audience", name="uq_help_entry"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    org_id: Mapped[int] = mapped_column(ForeignKey("organizations.id"), index=True)
    section: Mapped[str] = mapped_column(String(32))
    audience: Mapped[str] = mapped_column(String(16))          # tutti | utente | supervisor
    title: Mapped[str] = mapped_column(Text)
    body: Mapped[str] = mapped_column(Text)
    updated_by: Mapped[str | None] = mapped_column(Text, default=None)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


class FieldRule(Base):
    __tablename__ = "field_rule"
    __table_args__ = (UniqueConstraint("project_id", "field", name="uq_field_rule"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"), index=True)
    field: Mapped[str] = mapped_column(String(48))
    rule: Mapped[dict] = mapped_column(JSON)
    updated_by: Mapped[str | None] = mapped_column(Text, default=None)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
