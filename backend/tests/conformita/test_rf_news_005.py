"""Ogni articolo che entra negli indicatori porta l'ente a cui si riferisce, il giudizio con lo score,
l'ambito di tutela, la testata e il canale."""
from datetime import datetime, timezone

import pytest

pytestmark = pytest.mark.requisito("RF-NEWS-OBB-005")
U = timezone.utc


def test_articolo_arricchito_e_classificato(db, db_org_id):
    """Dopo arricchimento e classificazione, la riga dell'articolo restituita da `fetch_rows` ha ente,
    giudizio, score a una cifra decimale, ambito, testata e canale."""
    from app.reptech.analytics import ReptechFilters, entity_meta, fetch_rows
    from app.reptech.classifier import FakeReptechClassifier, apply_topic_rules, run_classification
    from app.reptech.enrich import run_entities
    from app.reptech.exclusions import run_exclusions
    from tests.reptech_helpers import TEMATICO, add, make_project, upload

    pid, ds = make_project(db, db_org_id)
    upload(db, pid)
    upload(db, pid, TEMATICO, kind="tematico")
    mid = add(db, pid, ds, "La Banca XYZ ha subito una truffa con sms falso ai danni dei clienti.", channel="News",
              author="Il Sole", title="Xyz bank, truffa ai clienti", at=datetime(2026, 5, 4, 9, tzinfo=U))
    run_entities(db, pid)
    run_exclusions(db, pid)
    run_classification(db, pid, FakeReptechClassifier(lambda it: ("negativo", (), False, -0.43)))
    apply_topic_rules(db, pid)

    righe = fetch_rows(db, pid, ReptechFilters(), entity_meta(db, pid))
    assert [(r.id, r.source_type, r.target_entity, r.sentiment_class, r.sentiment_score, r.topic_primary,
             r.author_handle, r.channel) for r in righe] == \
        [(mid, "news", "xyz", "negativo", -0.4, "truffe", "Il Sole", "News")]
