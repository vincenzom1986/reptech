"""Valutazione su dataset (prova RDI Banca d'Italia): impostazioni per organizzazione, coda dei giri
consumata dal worker ML, battito del worker per la diagnostica.

I file caricati e lo zip dei risultati stanno nel DB (pochi MB): web e worker girano in container
diversi senza disco condiviso (Azure Container Apps).
"""
from datetime import datetime
from typing import Any

from sqlalchemy import (JSON, Boolean, DateTime, ForeignKey, Index, Integer, LargeBinary, String, Text,
                        UniqueConstraint, func)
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
    # revisione (Classificazione testi): casi incerti con gli elementi per valutarli e output completi del modello
    # per rigenerare i file con le correzioni senza rieseguire il giro (None nei giri precedenti)
    review: Mapped[dict | None] = mapped_column(JSON, default=None)
    predictions: Mapped[dict | None] = mapped_column(JSON, default=None)
    error: Mapped[str | None] = mapped_column(Text, default=None)
    requested_by: Mapped[str | None] = mapped_column(Text, default=None)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)


class RdiCorrection(Base):
    """Decisione di una persona su un caso del test (passo «Revisione»). Non tocca gli output del modello
    (`RdiRun.predictions`): i file si rigenerano applicando le decisioni. Una sola decisione per
    (giro, task, post): l'ultima sostituisce la precedente."""
    __tablename__ = "rdi_correction"
    __table_args__ = (UniqueConstraint("run_id", "task", "post_id", name="uq_rdi_correction_case"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    run_id: Mapped[int] = mapped_column(ForeignKey("rdi_run.id", ondelete="CASCADE"), index=True)
    task: Mapped[str] = mapped_column(String(20))               # sentiment | topic | topic_modeling
    post_id: Mapped[str] = mapped_column(Text)
    value: Mapped[Any] = mapped_column(JSON, nullable=False)    # etichetta, lista di topic o id del topic
    confirmed_model: Mapped[bool] = mapped_column(Boolean, default=False)
    note: Mapped[str | None] = mapped_column(Text, default=None)
    decided_by: Mapped[str | None] = mapped_column(Text, default=None)   # chi ha deciso (email)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class WorkerHeartbeat(Base):
    """Ultimo segnale di vita di un worker (diagnostica: «il worker ML è acceso?»)."""
    __tablename__ = "worker_heartbeat"

    name: Mapped[str] = mapped_column(String(64), primary_key=True)
    seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    info: Mapped[dict | None] = mapped_column(JSON, default=None)
