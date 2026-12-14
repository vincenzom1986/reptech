"""Valutazione per coppia contenuto + ente (I4, D1-D4)

- mention_entity: quindici colonne di valutazione (app.reptech.pairs.EVAL_FIELDS), vuote e con lo
  stesso tipo che hanno su mention_enrichment, più l'indice (project_id, classified_at).
- La valutazione esistente del contenuto si copia sulla coppia dell'ente principale
  (is_target e entity_key = target_entity); le altre coppie restano «da valutare» (D4).
- interlocution: il vincolo unico su mention_id diventa (mention_id, entity_key) (D3).

I numeri non cambiano: la coppia principale ha la valutazione di prima, le altre entrano negli
indicatori solo quando sono valutate (D5, D16).

Revision ID: f8a9b0c1d2e3
Revises: e7f8a9b0c1d2
Create Date: 2026-12-14

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "f8a9b0c1d2e3"
down_revision: Union[str, Sequence[str], None] = "e7f8a9b0c1d2"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# copia fissa di app.reptech.pairs.EVAL_FIELDS (una migrazione non dipende dal codice che cambia),
# con i tipi delle colonne omonime di mention_enrichment
_COLONNE = (
    ("sentiment_class", sa.String(24)),
    ("sentiment_score", sa.Float()),
    ("sentiment_score_method", sa.String(16)),
    ("sentiment_rationale", sa.Text()),
    ("sentiment_refined_from", sa.String(24)),
    ("is_interlocution", sa.Boolean()),
    ("topic_primary", sa.Text()),
    ("topics", sa.JSON()),
    ("topic_evidence", sa.JSON()),
    ("tone", sa.String(24)),
    ("tone_confidence", sa.Float()),
    ("tone_evidence", sa.JSON()),
    ("tone_source", sa.String(64)),
    ("model_versions", sa.JSON()),
    ("classified_at", sa.DateTime(timezone=True)),
)

# nome del vincolo unico su mention_id: su PostgreSQL è quello assegnato dal database alla colonna
# `unique=True`; su SQLite il vincolo non ha nome e la naming_convention del batch gli dà lo stesso
_UQ_MENTION = "interlocution_mention_id_key"
_UQ_COPPIA = "uq_interlocution_mention_entity"
_CONVENZIONE = {"uq": "%(table_name)s_%(column_0_name)s_key"}


def upgrade() -> None:
    for nome, tipo in _COLONNE:
        op.add_column("mention_entity", sa.Column(nome, tipo, nullable=True))
    op.create_index("ix_mention_entity_project_classified", "mention_entity", ["project_id", "classified_at"])

    # sottoquery correlate: portabili su SQLite e PostgreSQL
    assegna = ", ".join(
        f"{nome} = (SELECT e.{nome} FROM mention_enrichment e WHERE e.mention_id = mention_entity.mention_id "
        f"AND e.target_entity = mention_entity.entity_key)"
        for nome, _ in _COLONNE)
    op.execute(f"UPDATE mention_entity SET {assegna} WHERE is_target")

    # su PostgreSQL ALTER TABLE; su SQLite (che non altera i vincoli) la tabella si ricrea
    with op.batch_alter_table("interlocution", recreate="auto", naming_convention=_CONVENZIONE) as batch:
        batch.drop_constraint(_UQ_MENTION, type_="unique")
        batch.create_unique_constraint(_UQ_COPPIA, ["mention_id", "entity_key"])


def downgrade() -> None:
    # resta l'interlocuzione dell'ente principale; i riferimenti reiteration_of verso quelle tolte
    # restano come sono (non hanno chiave esterna)
    op.execute(
        "DELETE FROM interlocution WHERE entity_key <> COALESCE(("
        "SELECT e.target_entity FROM mention_enrichment e WHERE e.mention_id = interlocution.mention_id), "
        "interlocution.entity_key)")
    # contenuti senza ente principale con più interlocuzioni: si tiene la prima
    op.execute(
        "DELETE FROM interlocution WHERE EXISTS (SELECT 1 FROM interlocution o "
        "WHERE o.mention_id = interlocution.mention_id AND o.id < interlocution.id)")
    with op.batch_alter_table("interlocution", recreate="auto") as batch:
        batch.drop_constraint(_UQ_COPPIA, type_="unique")
        batch.create_unique_constraint(_UQ_MENTION, ["mention_id"])

    op.drop_index("ix_mention_entity_project_classified", table_name="mention_entity")
    for nome, _ in reversed(_COLONNE):
        op.drop_column("mention_entity", nome)
