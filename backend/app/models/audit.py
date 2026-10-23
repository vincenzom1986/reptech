"""Registro di sicurezza (RNF-SEC-OBB-010/011/012).

Una riga per evento: accessi riusciti e falliti, blocchi di account, accessi negati a risorse,
modifiche di utenze, ruoli e configurazioni. Il registro è in sola aggiunta (nessuna API di modifica
o cancellazione; su Postgres un trigger lo impone anche a livello di database) e ogni riga porta
l'impronta della precedente (`prev_hash` → `hash`): una modifica o cancellazione a posteriori
rompe la catena ed è rilevata da `GET /audit/verify`. Nessuna FK: il registro sopravvive alla
cancellazione di utenti e organizzazioni.
"""
from datetime import datetime

from sqlalchemy import JSON, DateTime, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


class AuditEvent(Base):
    __tablename__ = "audit_event"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    ts: Mapped[str] = mapped_column(String(32))                     # UTC ISO, è ciò che entra nell'impronta
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), index=True)
    org_id: Mapped[int | None] = mapped_column(Integer, default=None, index=True)
    user_id: Mapped[int | None] = mapped_column(Integer, default=None)
    user_email: Mapped[str | None] = mapped_column(Text, default=None)
    event: Mapped[str] = mapped_column(String(48), index=True)
    outcome: Mapped[str] = mapped_column(String(8))                  # ok | fail
    detail: Mapped[dict | None] = mapped_column(JSON, default=None)
    ip: Mapped[str | None] = mapped_column(String(64), default=None)
    request_id: Mapped[str | None] = mapped_column(String(64), default=None)
    prev_hash: Mapped[str] = mapped_column(String(64))
    hash: Mapped[str] = mapped_column(String(64))
