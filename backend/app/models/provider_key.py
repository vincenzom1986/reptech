from datetime import datetime

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


class ProviderKey(Base):
    __tablename__ = "provider_keys"

    org_id: Mapped[int] = mapped_column(ForeignKey("organizations.id"), primary_key=True)
    provider: Mapped[str] = mapped_column(Text, primary_key=True)
    encrypted_key: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
    # ultima verifica gratuita (elenco modelli) e ultima prova di richiesta: azzerate a ogni sostituzione
    auth_ok: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    auth_code: Mapped[str | None] = mapped_column(Text, nullable=True)
    auth_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    auth_credit_usd: Mapped[float | None] = mapped_column(Float, nullable=True)  # solo OpenRouter
    req_ok: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    req_code: Mapped[str | None] = mapped_column(Text, nullable=True)
    req_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
