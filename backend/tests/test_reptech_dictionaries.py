import json
from datetime import date, datetime, timezone

import pytest

from app.models import EntityStats, Project, SupervisedEntity
from app.reptech.dictionaries_store import (
    active_upload, can_delete, effective_from, entities_of, store_upload, topics_of)

UTC = timezone.utc


@pytest.mark.parametrize("uploaded,expected", [
    (datetime(2026, 5, 1, 9, tzinfo=UTC), date(2026, 6, 1)),
    (datetime(2026, 5, 10, 12, tzinfo=UTC), date(2026, 6, 1)),
    (datetime(2026, 5, 11, 9, tzinfo=UTC), date(2026, 7, 1)),
    (datetime(2026, 5, 31, 9, tzinfo=UTC), date(2026, 7, 1)),
    (datetime(2026, 12, 3, 9, tzinfo=UTC), date(2027, 1, 1)),
    (datetime(2026, 12, 11, 9, tzinfo=UTC), date(2027, 2, 1)),
    (datetime(2026, 11, 20, 9, tzinfo=UTC), date(2027, 1, 1)),
    # 10 maggio 23:30 UTC = 11 maggio 01:30 a Roma → già "dopo il 10"
    (datetime(2026, 5, 10, 23, 30, tzinfo=UTC), date(2026, 7, 1)),
])
def test_effective_from_day_10_rule_in_rome_time(uploaded, expected):
    assert effective_from(uploaded) == expected


ENTI = {"anno_riferimento": 2025, "entities": [
    {"id": "xyz", "denominazione": "Banca XYZ", "codice_abi": "01234", "classificazione": "banca",
     "account": {"x": ["@BancaXYZ"]}, "keyword": ["xyz bank"],
     "statistiche": {"reclami": 120, "esposti": 4, "ricorsi_abf": 2, "rapporti": 1_000_000}},
    {"id": "abc", "denominazione": "Banca ABC", "keyword": ["banca abc"]},
]}
TEM = {"topics": [{"id": "truffe", "name": "Truffe", "keywords": ["truffa", "phishing"]}]}


@pytest.fixture
def pid(db, db_org_id):
    p = Project(name="RT", kind="reptech", org_id=db_org_id)
    db.add(p)
    db.commit()
    return p.id


def _b(obj):
    return json.dumps(obj).encode()


def test_store_valid_enti_creates_entities_and_stats(db, pid):
    up = store_upload(db, pid, "enti", "enti.json", _b(ENTI), "prima versione", None,
                      now=datetime(2026, 5, 3, tzinfo=UTC))
    assert (up.status, up.effective_from) == ("valid", date(2026, 6, 1))
    ents = {e.entity_key: e for e in db.query(SupervisedEntity).filter_by(upload_id=up.id)}
    assert ents["xyz"].accounts == {"x": ["bancaxyz"]} and ents["xyz"].category == "banca"
    st = db.query(EntityStats).filter_by(project_id=pid, entity_key="xyz").one()
    assert (st.year, st.reclami, st.rapporti) == (2025, 120, 1_000_000)
    assert [e.id for e in entities_of(db, up)] == ["xyz", "abc"]


def test_store_invalid_json_or_schema(db, pid):
    bad = store_upload(db, pid, "enti", "e.json", b"{not json", None, None, now=datetime(2026, 5, 3, tzinfo=UTC))
    assert bad.status == "invalid" and "JSON non valido" in bad.errors[0]
    dup = store_upload(db, pid, "enti", "e.json", _b({"entities": [{"id": "a", "denominazione": "A", "keyword": ["a"]},
                                                                  {"id": "a", "denominazione": "B", "keyword": ["b"]}]}),
                       None, None, now=datetime(2026, 5, 3, tzinfo=UTC))
    assert dup.status == "invalid" and "duplicati" in dup.errors[0]
    assert db.query(SupervisedEntity).count() == 0
    with pytest.raises(ValueError):
        store_upload(db, pid, "altro", "x.json", _b(TEM), None, None)


def test_apply_now_is_current_month(db, pid):
    up = store_upload(db, pid, "tematico", "t.json", _b(TEM), None, None,
                      now=datetime(2026, 5, 20, tzinfo=UTC), apply_now=True)
    assert up.effective_from == date(2026, 5, 1) and up.applied_now
    assert [t.id for t in topics_of(up)] == ["truffe"]


def test_active_upload_by_date(db, pid):
    v1 = store_upload(db, pid, "enti", "v1.json", _b(ENTI), None, None, now=datetime(2026, 3, 5, tzinfo=UTC))  # da aprile
    v2 = store_upload(db, pid, "enti", "v2.json", _b(ENTI), None, None, now=datetime(2026, 5, 5, tzinfo=UTC))  # da giugno
    store_upload(db, pid, "enti", "bad.json", b"x", None, None, now=datetime(2026, 5, 6, tzinfo=UTC))
    assert active_upload(db, pid, "enti", date(2026, 3, 31)) is None
    assert active_upload(db, pid, "enti", date(2026, 4, 15)).id == v1.id
    assert active_upload(db, pid, "enti", date(2026, 6, 1)).id == v2.id
    assert active_upload(db, pid, "tematico", date(2026, 6, 1)) is None


def test_can_delete_only_by_day_10_and_before_effective(db, pid):
    up = store_upload(db, pid, "enti", "e.json", _b(ENTI), None, None, now=datetime(2026, 5, 3, tzinfo=UTC))
    assert can_delete(up, datetime(2026, 5, 10, 12, tzinfo=UTC))
    assert not can_delete(up, datetime(2026, 5, 11, 12, tzinfo=UTC))     # oltre il 10
    assert not can_delete(up, datetime(2026, 6, 2, 12, tzinfo=UTC))      # già in vigore
    late = store_upload(db, pid, "enti", "e.json", _b(ENTI), None, None, now=datetime(2026, 5, 20, tzinfo=UTC))
    assert not can_delete(late, datetime(2026, 5, 21, tzinfo=UTC))       # caricato dopo il 10
    assert can_delete(late, datetime(2026, 6, 5, tzinfo=UTC))            # entro il 10 del mese dopo, non ancora in vigore (luglio)
