from sqlalchemy import BigInteger, Float, ForeignKey, Index, Integer, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


class MetricsDaily(Base):
    """Aggregato giornaliero materializzato (project, day, channel) per lo STATO
    DEFAULT (spam esclusi, duplicati esclusi). Materializza il GROUP BY che
    sql_overview e temporal() calcolano al volo -> query filtrate ad-hoc <1s.

    day e' 'YYYY-MM-DD' (stessa stringa di _utc_day_expr) o NULL (mention senza
    published_at). Popolato/aggiornato da daily_store (rebuild con lock+re-check,
    marker index_config.metrics_daily_ver). Parita' byte-identica al path live.
    UNIQUE (project_id, day, channel) come rete anti-doppioni per rebuild concorrenti."""
    __tablename__ = "metrics_daily"
    __table_args__ = (
        UniqueConstraint("project_id", "day", "channel", name="uq_metrics_daily_key"),
        Index("ix_metrics_daily_project_day", "project_id", "day"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"), index=True)
    day: Mapped[str | None] = mapped_column(Text)          # 'YYYY-MM-DD' o NULL
    channel: Mapped[str | None] = mapped_column(Text)
    mention_count: Mapped[int] = mapped_column(Integer)
    pos_count: Mapped[int] = mapped_column(Integer)
    neu_count: Mapped[int] = mapped_column(Integer)
    neg_count: Mapped[int] = mapped_column(Integer)
    unk_count: Mapped[int] = mapped_column(Integer)
    sent_sum: Mapped[float] = mapped_column(Float)
    sent_cnt: Mapped[int] = mapped_column(Integer)
    reach_sum: Mapped[int] = mapped_column(BigInteger)
    engagement_sum: Mapped[float] = mapped_column(Float)
    interactions_sum: Mapped[float] = mapped_column(Float)
