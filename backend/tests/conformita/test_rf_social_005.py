"""Tempi di risposta e di risoluzione ricavati dalle date dei contenuti."""
from datetime import datetime, timezone

import pytest

pytestmark = pytest.mark.requisito("RF-SOCIAL-OBB-005")


def test_tempi_in_minuti_dalla_data_del_post(db, db_org_id):
    from app.models import Interlocution
    from app.reptech.classifier import FakeReptechClassifier, run_classification
    from app.reptech.enrich import run_entities
    from app.reptech.interlocutions import run_interlocutions
    from tests.reptech_helpers import add, make_project, upload

    U = timezone.utc
    pid, ds = make_project(db, db_org_id)
    upload(db, pid)
    q = add(db, pid, ds, "@bancaxyz bonifico non arrivato", author="anna", external_id="A1",
            at=datetime(2026, 5, 4, 9, 0, tzinfo=U))
    add(db, pid, ds, "@anna verifichiamo", author="bancaxyz", parent_external_id="A1", external_id="R1",
        at=datetime(2026, 5, 4, 10, 30, tzinfo=U))
    add(db, pid, ds, "@bancaxyz grazie, risolto", author="anna", parent_external_id="R1",
        at=datetime(2026, 5, 5, 9, 0, tzinfo=U))
    run_entities(db, pid)
    run_classification(db, pid, FakeReptechClassifier(
        lambda it: ("negativo", (), True) if "bonifico" in it.text_masked else ("positivo", (), False)))
    run_interlocutions(db, pid)
    r = db.query(Interlocution).filter_by(mention_id=q).one()
    assert r.opened_at.replace(tzinfo=None) == datetime(2026, 5, 4, 9, 0)
    assert r.response_at.replace(tzinfo=None) == datetime(2026, 5, 4, 10, 30)
    assert r.response_minutes == 90.0
    assert r.outcome == "positivo" and r.resolution_minutes == 1440.0      # dall'apertura all'esito
