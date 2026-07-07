from sqlalchemy import ForeignKey, Integer, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


class MentionTheme(Base):
    """Assegnazione materializzata tema->mention.

    Scritta SEMPRE dall'oracolo assign_themes (generazione temi, append al
    confirm, self-heal del loader): parita' per costruzione. tax_ref = id della
    riga ProjectThemes usata al popolamento (marker staleness)."""
    __tablename__ = "mention_theme"

    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"), index=True)
    mention_id: Mapped[int] = mapped_column(ForeignKey("mentions.id", ondelete="CASCADE"), index=True)
    theme_id: Mapped[str] = mapped_column(Text)
    tax_ref: Mapped[int] = mapped_column(Integer)
