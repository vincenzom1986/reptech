from sqlalchemy import ForeignKey, Index, Integer, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


class MentionBrand(Base):
    """Assegnazione materializzata brand->mention.

    Scritta SEMPRE dall'oracolo assign_themes su una pseudo-taxonomy dei brand
    tracciati (generazione/self-heal in brand_store.rebuild_brand_assignments,
    append al confirm): parita' per costruzione con lo scan live.

    UNIQUE (project_id, mention_id, brand_key): rete di sicurezza anti-doppioni
    per self-heal concorrenti (vedi lock+ri-check in
    brand_store.rebuild_brand_assignments)."""
    __tablename__ = "mention_brand"
    __table_args__ = (
        UniqueConstraint("project_id", "mention_id", "brand_key", name="uq_mention_brand_pair"),
        Index("ix_mention_brand_project_brand", "project_id", "brand_key"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"), index=True)
    mention_id: Mapped[int] = mapped_column(ForeignKey("mentions.id", ondelete="CASCADE"), index=True)
    brand_key: Mapped[str] = mapped_column(Text)
