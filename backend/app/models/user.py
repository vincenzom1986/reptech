from datetime import datetime

from sqlalchemy import JSON, Boolean, DateTime, ForeignKey, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    org_id: Mapped[int] = mapped_column(ForeignKey("organizations.id"), index=True)
    email: Mapped[str] = mapped_column(String(320), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(Text)
    name: Mapped[str] = mapped_column(String(255))
    role: Mapped[str] = mapped_column(String(16), default="member")  # owner|admin|member
    email_verified: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    # blocco dopo troppi tentativi di accesso errati (RNF-SEC-OBB-012)
    failed_logins: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    locked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)
    # utenze locali (amministrazione del Fornitore) e utenze della Banca, create dai file di anagrafica
    # e ruoli (RNF-INT-OBB-004/005) e autenticate solo in federazione (RNF-ID-OBB-001)
    source: Mapped[str] = mapped_column(String(8), default="local", server_default="local")   # local|bank
    active: Mapped[bool] = mapped_column(Boolean, default=True, server_default="1")
    attributes: Mapped[dict | None] = mapped_column(JSON, default=None)   # altri dati di anagrafica dal file
    # regole delle password delle utenze locali (RNF-SEC-OBB-003)
    password_changed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)
    must_change_password: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0")
    expiry_notified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)
