from datetime import datetime

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Index, Integer, Text, text
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.types import JSON

from app.db import Base


class Mention(Base):
    __tablename__ = "mentions"
    __table_args__ = (
        Index("ix_mentions_project_published_id", "project_id", "published_at", "id"),
        Index("ix_mentions_project_parent", "project_id", "parent_external_id"),   # RepTech: thread
        Index("ix_mentions_project_channel_published_id", "project_id", "channel", "published_at", "id"),
        Index(
            "ix_mentions_project_analytics_cover",
            "project_id",
            "published_at",
            "channel",
            postgresql_include=[
                "sentiment", "reach", "engagement", "likes", "comments", "shares",
                "author_followers", "post_type",
            ],
            postgresql_where=text("spam IS NOT TRUE AND is_duplicate IS NOT TRUE AND published_at IS NOT NULL"),
        ),
        Index("ix_mentions_project_dupkey", "project_id", "dup_cluster_key"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"), index=True)
    dataset_id: Mapped[int | None] = mapped_column(ForeignKey("datasets.id"), default=None)

    # Canonical string fields hold arbitrary values from heterogeneous tool exports
    # (e.g. Brandwatch MediaTypeList lists), so they are unlimited Text, not fixed-length
    # VARCHAR — a length limit makes Postgres raise StringDataRightTruncation on real data.
    source_tool: Mapped[str | None] = mapped_column(Text, default=None)
    channel: Mapped[str | None] = mapped_column(Text, default=None, index=True)
    external_id: Mapped[str | None] = mapped_column(Text, default=None)
    # RepTech: thread (domanda→risposta) e titolo degli articoli
    parent_external_id: Mapped[str | None] = mapped_column(Text, default=None)
    thread_id: Mapped[str | None] = mapped_column(Text, default=None)
    title: Mapped[str | None] = mapped_column(Text, default=None)
    # Social: link e account proprietario del post del thread (le risposte ne portano il riferimento)
    thread_url: Mapped[str | None] = mapped_column(Text, default=None)
    thread_author: Mapped[str | None] = mapped_column(Text, default=None)
    url: Mapped[str | None] = mapped_column(Text, default=None)

    text: Mapped[str | None] = mapped_column(Text, default=None)
    language: Mapped[str | None] = mapped_column(Text, default=None)
    published_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), default=None, index=True
    )
    media_type: Mapped[str | None] = mapped_column(Text, default=None)

    author_handle: Mapped[str | None] = mapped_column(Text, default=None)
    author_name: Mapped[str | None] = mapped_column(Text, default=None)
    author_followers: Mapped[int | None] = mapped_column(Integer, default=None)

    likes: Mapped[int | None] = mapped_column(Integer, default=None)
    comments: Mapped[int | None] = mapped_column(Integer, default=None)
    shares: Mapped[int | None] = mapped_column(Integer, default=None)
    views: Mapped[int | None] = mapped_column(Integer, default=None)
    reach: Mapped[int | None] = mapped_column(Integer, default=None)
    engagement: Mapped[float | None] = mapped_column(Float, default=None)
    sentiment: Mapped[float | None] = mapped_column(Float, default=None)
    # Chi ha dato il voto calcolato dal tool: 'rules' (dizionario gratuito) | 'llm' (AI) |
    # 'student' (modello addestrato dai voti dell'AI) | None (voto del file importato o assente).
    # Derivata, NON in FIELD_TYPES, mai in export.
    sentiment_source: Mapped[str | None] = mapped_column(Text, default=None)

    country: Mapped[str | None] = mapped_column(Text, default=None)
    spam: Mapped[bool | None] = mapped_column(Boolean, default=None)
    influencer_score: Mapped[float | None] = mapped_column(Float, default=None)
    domain: Mapped[str | None] = mapped_column(Text, default=None)
    gender: Mapped[str | None] = mapped_column(Text, default=None)
    # Stima di cluster della fascia d'età dell'autore (euristica per-autore, Fase 1).
    # Derivata, NON in FIELD_TYPES, mai un dato certo del singolo.
    estimated_age_band: Mapped[str | None] = mapped_column(Text, default=None)
    age_confidence: Mapped[float | None] = mapped_column(Float, default=None)
    # 'heuristic' (Fase 1) | 'llm' (Fase 2 affinato dall'AI) | None. Il funnel LLM salta i 'llm';
    # il job euristico non tocca gli autori con righe 'llm'. Derivata, NON in FIELD_TYPES.
    age_source: Mapped[str | None] = mapped_column(Text, default=None)
    # Derivato all'ingest da classify_post_type (post/reply/repost/news/unknown). NON mappabile.
    post_type: Mapped[str | None] = mapped_column(Text, default=None)
    # Derivato dal modulo dedup (mark_duplicates). NON mappabile.
    is_duplicate: Mapped[bool | None] = mapped_column(Boolean, default=None)
    # Chiave del cluster near-dup (dup_cluster_key). Materializzata all'ingest per il recompute
    # incrementale. Derivata, NON mappabile, mai in risposta.
    dup_cluster_key: Mapped[str | None] = mapped_column(Text, default=None)
    # md5(strip+lower(text)): la diversità dei temi conta i testi distinti su questa
    # colonna leggera invece di fetchare `text` (353 MB su 77k).
    text_sig: Mapped[str | None] = mapped_column(Text, default=None)
    raw: Mapped[dict | None] = mapped_column(JSON, default=None)
