from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy import Boolean, DateTime, ForeignKey, Index, Integer, Numeric, Text, func, text
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


class OrgAiSettings(Base):
    """Interruttore AI per organizzazione. Riga assente = AI spenta."""

    __tablename__ = "org_ai_settings"

    org_id: Mapped[int] = mapped_column(ForeignKey("organizations.id"), primary_key=True)
    ai_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False,
                                             server_default=text("false"))
    monthly_cap_eur: Mapped[Decimal | None] = mapped_column(Numeric(10, 2), nullable=True)
    cap_mode: Mapped[str] = mapped_column(Text, nullable=False, default="warn", server_default="warn")
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(),
                                                 onupdate=func.now())
    # niente FK verso users (come audit_event): l'utente può essere cancellato
    updated_by: Mapped[int | None] = mapped_column(Integer, nullable=True)


def _utcnow_naive() -> datetime:
    """UTC senza fuso: stessa forma di `month_start_rome` (confronti identici su SQLite e Postgres)."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


class AiUsage(Base):
    """Registro dei consumi AI: una riga per chiamata al provider (anche se fallita).

    Niente FK verso users (come audit_event). Alla cancellazione del progetto le righe restano
    con `project_id = NULL` (`delete_project_cascade`). `cost_eur` NULL = modello senza prezzo."""

    __tablename__ = "ai_usage"
    __table_args__ = (Index("ix_ai_usage_org_created", "org_id", "created_at"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    org_id: Mapped[int] = mapped_column(ForeignKey("organizations.id"), nullable=False)
    project_id: Mapped[int | None] = mapped_column(ForeignKey("projects.id"), nullable=True)
    user_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    feature: Mapped[str] = mapped_column(Text, nullable=False)
    model: Mapped[str] = mapped_column(Text, nullable=False)
    tokens_in: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    tokens_out: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    tokens_estimated: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False,
                                                   server_default=text("false"))
    cost_eur: Mapped[Decimal | None] = mapped_column(Numeric(12, 6), nullable=True)
    status: Mapped[str] = mapped_column(Text, nullable=False, default="ok")
    # UTC naive (come month_start_rome)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=_utcnow_naive)


class AiModelPrice(Base):
    """Prezzi per org, in EUR per milione di token, compilati dal proprietario (mai nel codice)."""

    __tablename__ = "ai_model_price"

    org_id: Mapped[int] = mapped_column(ForeignKey("organizations.id"), primary_key=True)
    model: Mapped[str] = mapped_column(Text, primary_key=True)
    input_eur_per_mtok: Mapped[Decimal] = mapped_column(Numeric(10, 4), nullable=False)
    output_eur_per_mtok: Mapped[Decimal] = mapped_column(Numeric(10, 4), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(),
                                                 onupdate=func.now())
    updated_by: Mapped[int | None] = mapped_column(Integer, nullable=True)
