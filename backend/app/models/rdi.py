"""Valutazione su dataset (prova RDI Banca d'Italia): impostazioni per organizzazione, coda dei giri
consumata dal worker ML, battito del worker per la diagnostica.

I file caricati e lo zip dei risultati stanno nel DB (pochi MB): web e worker girano in container
diversi senza disco condiviso (Azure Container Apps).
"""
from datetime import datetime

from sqlalchemy import JSON, DateTime, ForeignKey, Index, Integer, LargeBinary, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


class RdiSettings(Base):
    __tablename__ = "rdi_settings"

    org_id: Mapped[int] = mapped_column(ForeignKey("organizations.id"), primary_key=True)
    values: Mapped[dict] = mapped_column(JSON, default=dict)
    updated_by: Mapped[str | None] = mapped_column(Text, default=None)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


class AiConfig(Base):
    """Configurazione AI dell'organizzazione oltre alle impostazioni correnti (RdiSettings):
    - deployments: [{name, kind: llm|embedding, residency: eu|global}] dichiarati dall'amministratore
      (la residenza decide se un giro con dati reali può usarli);
    - profiles: [{name, description, values, updated_by, updated_at}] configurazioni complete con nome;
    - active_profile: nome del profilo applicato per ultimo (le impostazioni possono poi divergere)."""
    __tablename__ = "ai_config"

    org_id: Mapped[int] = mapped_column(ForeignKey("organizations.id"), primary_key=True)
    deployments: Mapped[list] = mapped_column(JSON, default=list)
    profiles: Mapped[list] = mapped_column(JSON, default=list)
    active_profile: Mapped[str | None] = mapped_column(Text, default=None)
    updated_by: Mapped[str | None] = mapped_column(Text, default=None)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


class RdiRun(Base):
    """Stato queued → running → done | failed | cancelled (cancel_requested mentre gira)."""
    __tablename__ = "rdi_run"
    __table_args__ = (Index("ix_rdi_run_status", "status", "id"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    org_id: Mapped[int] = mapped_column(ForeignKey("organizations.id"), index=True)
    label: Mapped[str | None] = mapped_column(Text, default=None)
    status: Mapped[str] = mapped_column(String(20), default="queued")
    config: Mapped[dict] = mapped_column(JSON, default=dict)
    train_name: Mapped[str] = mapped_column(Text)
    test_name: Mapped[str] = mapped_column(Text)
    taxonomy_name: Mapped[str] = mapped_column(Text)
    train_data: Mapped[bytes] = mapped_column(LargeBinary)
    test_data: Mapped[bytes] = mapped_column(LargeBinary)
    taxonomy_data: Mapped[bytes] = mapped_column(LargeBinary)
    # golden facoltativo (solo prove interne / «Prova generale»): se c'è, il giro calcola i punti
    golden_name: Mapped[str | None] = mapped_column(Text, default=None)
    golden_data: Mapped[bytes | None] = mapped_column(LargeBinary, default=None)
    progress: Mapped[dict | None] = mapped_column(JSON, default=None)    # {stage, frac, log: [...]}
    summary: Mapped[dict | None] = mapped_column(JSON, default=None)     # sintesi del report
    result_zip: Mapped[bytes | None] = mapped_column(LargeBinary, default=None)
    error: Mapped[str | None] = mapped_column(Text, default=None)
    requested_by: Mapped[str | None] = mapped_column(Text, default=None)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)


class WorkerHeartbeat(Base):
    """Ultimo segnale di vita di un worker (diagnostica: «il worker ML è acceso?»)."""
    __tablename__ = "worker_heartbeat"

    name: Mapped[str] = mapped_column(String(64), primary_key=True)
    seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    info: Mapped[dict | None] = mapped_column(JSON, default=None)
