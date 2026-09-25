from datetime import datetime, timezone

import pytest

from app.reptech.analytics import (ReptechFilters, entities_table, entity_meta, fetch_interlocutions, fetch_rows,
                                   filters_meta, home, latest_stats, social)
from app.reptech.classifier import FakeReptechClassifier, run_classification
from app.reptech.enrich import run_entities
from app.reptech.interlocutions import run_interlocutions
from tests.reptech_helpers import TEMATICO, add, make_project, upload

U = timezone.utc
ENTI = {"anno_riferimento": 2025, "entities": [
    {"id": "xyz", "denominazione": "Banca XYZ", "account": {"x": ["bancaxyz"]}, "classificazione": "banca",
     "statistiche": {"reclami": 120, "rapporti": 1_000_000}},
    {"id": "abc", "denominazione": "Banca ABC", "account": {"x": ["banca_abc"]}, "classificazione": "banca"},
    {"id": "pay", "denominazione": "PayFast", "keyword": ["payfast"], "classificazione": "istituto di pagamento"},
]}

SENT = {"KO": ("fortemente negativo", True), "NO": ("negativo", True), "OK": ("positivo", False),
        "NE": ("neutro", False)}


def clf(item):
    for tag, (s, inter) in SENT.items():
        if tag in item.text_masked:
            return (s, (), inter)
    return ("neutro", (), False)


@pytest.fixture
def data(db, db_org_id):
    pid, ds = make_project(db, db_org_id)
    upload(db, pid, ENTI)
    upload(db, pid, TEMATICO, kind="tematico")
    A = lambda text, **kw: add(db, pid, ds, text, **kw)
    ids = {
        # maggio: XYZ
        "x1": A("@bancaxyz KO conto bloccato", author="anna", external_id="X1", likes=10, shares=2,
                at=datetime(2026, 5, 4, 9, tzinfo=U)),
        "x1r": A("@anna ci scriva in DM", author="bancaxyz", parent_external_id="X1", at=datetime(2026, 5, 4, 11, tzinfo=U)),
        "x2": A("@bancaxyz NO app lenta", author="bruno", likes=4, shares=0, at=datetime(2026, 5, 5, 9, tzinfo=U)),
        "x3": A("Banca XYZ OK app bella", author="carla", likes=6, shares=4, at=datetime(2026, 5, 6, 9, tzinfo=U)),
        "x4": A("Banca XYZ NO truffa sms falso", author="dario", at=datetime(2026, 5, 7, 9, tzinfo=U)),
        "xn": A("Banca XYZ NO multata", author="Sole", channel="News", at=datetime(2026, 5, 8, 9, tzinfo=U)),
        # giugno: ABC + PayFast
        "a1": A("@banca_abc NO conto", author="elena", at=datetime(2026, 6, 1, 9, tzinfo=U)),
        "p1": A("PayFast OK", author="fabio", channel="Facebook", language="en", at=datetime(2026, 6, 2, 9, tzinfo=U)),
        "spam": A("@bancaxyz KO", author="bot", spam=True, at=datetime(2026, 6, 2, 9, tzinfo=U)),
    }
    run_entities(db, pid)
    run_classification(db, pid, FakeReptechClassifier(clf))
    run_interlocutions(db, pid)
    return pid, ids


def _calc(db, pid, **f):
    filt = ReptechFilters(**f)
    meta = entity_meta(db, pid)
    rows = fetch_rows(db, pid, filt, meta)
    inter = fetch_interlocutions(db, pid, {r.id for r in rows})
    return rows, inter, meta


def test_social_all(db, data):
    pid, _ = data
    rows, inter, _ = _calc(db, pid)
    s = social(rows, inter)
    p = s["posts"]
    assert (p["total"], p["explicit"], p["implicit"], p["implicit_pct"]) == (6, 3, 3, 50.0)
    assert p["monthly"] == [{"month": "2026-05", "explicit": 2, "implicit": 2, "total": 4},
                            {"month": "2026-06", "explicit": 1, "implicit": 1, "total": 2}]
    assert p["sentiment"] == {"fortemente negativo": 1, "negativo": 3, "neutro": 0, "positivo": 2,
                              "fortemente positivo": 0}
    # score: -1, -0.5, 0.5, -0.5, -0.5, 0.5 → media -0.25
    assert p["avg_score"] == -0.25
    assert p["popularity"]["explicit"]["reposts"]["total"] == 2 and p["popularity"]["all"]["likes"]["total"] == 20
    assert s["entity_posts"] == {"total": 1, "to_users": 1, "to_users_pct": 100.0,
                                 "replies_to_private": 1, "no_repost": 1, "reposts": 0, "citing_users": 1,
                                 "monthly": [{"month": "2026-05", "count": 1}]}
    i = s["interlocutions"]
    assert (i["total"], i["explicit"], i["implicit"]) == (4, 3, 1)
    assert (i["explicit_answered"], i["explicit_answered_pct"], i["avg_first_response_minutes"]) == (1, 33.3, 120.0)
    assert i["response_methods"] == {"metadata": 1, "none": 3}
    # l'unica risposta sposta in DM e non c'è seguito pubblico → esito non osservabile
    assert (i["answered"], i["resolved"], i["resolved_pct"], i["private_handoff"]) == (1, 0, 0.0, 1)
    assert i["outcomes"] == {"positivo": 0, "negativo": 0, "in_privato": 1, "non_determinato": 0}
    assert i["avg_resolution_minutes"] is None
    assert {t["topic"]: t["count"] for t in p["topics"]} == {"conti": 2, "app": 2, "truffe": 1, "__none__": 1}


def test_filters(db, data):
    pid, _ = data
    rows, inter, _ = _calc(db, pid, period="2026-06")
    assert social(rows, inter)["posts"]["total"] == 2
    rows, *_ = _calc(db, pid, period="2026")
    assert len(rows) == 8
    rows, *_ = _calc(db, pid, entities=("xyz",))
    assert {r.target_entity for r in rows} == {"xyz"} and len(rows) == 6
    rows, *_ = _calc(db, pid, categories=("istituto di pagamento",))
    assert [r.target_entity for r in rows] == ["pay"]
    rows, *_ = _calc(db, pid, sentiments=("negativo",), channels=("Twitter",))
    assert len(rows) == 3
    rows, *_ = _calc(db, pid, topics=("app",))
    assert len(rows) == 2
    rows, *_ = _calc(db, pid, langs=("en",))
    assert len(rows) == 1
    rows, *_ = _calc(db, pid, score_max=-0.6)
    assert len(rows) == 1


def test_filters_validation():
    with pytest.raises(ValueError):
        ReptechFilters(period="2026-13").validate()
    with pytest.raises(ValueError):
        ReptechFilters(sentiments=("arrabbiato",)).validate()
    ReptechFilters(period="2026-05", sentiments=("negativo",)).validate()


def test_home(db, data):
    pid, _ = data
    rows, inter, meta = _calc(db, pid)
    h = home(rows, inter, meta, latest_stats(db, pid, 2026))
    assert h["totals"] == {"posts": 6, "interlocutions": 4, "articles": 1}
    assert [x["entity"] for x in h["posts"]["top_volume"]] == ["xyz", "abc", "pay"]
    assert h["posts"]["top_negative"] == []                                  # nessun ente con >= 5 post
    ex = {x["entity"]: x for x in h["explicit_chart"]}
    assert ex["xyz"] == {"entity": "xyz", "name": "Banca XYZ", "explicit": 2, "unanswered": 1, "reclami": 120,
                         "negative_pct": 100.0}
    assert h["articles"]["top_volume"][0]["entity"] == "xyz"


def test_entities_table_and_meta(db, data):
    pid, _ = data
    rows, inter, meta = _calc(db, pid)
    t = {x["entity"]: x for x in entities_table(rows, inter, meta)}
    assert (t["xyz"]["posts"], t["xyz"]["interlocutions"], t["xyz"]["articles"], t["xyz"]["response_rate"]) == (4, 3, 1, 50.0)
    assert t["pay"]["category"] == "istituto di pagamento"
    fm = filters_meta(db, pid, meta)
    assert fm["months"] == ["2026-05", "2026-06"] and fm["years"] == ["2026"]
    assert "Twitter" in fm["channels"] and fm["categories"] == ["banca", "istituto di pagamento"]


def test_entity_replies_not_dropped_as_duplicates(db, data):
    pid, ids = data
    from app.models import Mention
    db.get(Mention, ids["x1r"]).is_duplicate = True        # risposta standard marcata "promo"
    db.get(Mention, ids["x2"]).is_duplicate = True          # un utente duplicato resta escluso
    db.commit()
    rows, inter, _ = _calc(db, pid)
    s = social(rows, inter)
    assert s["entity_posts"]["total"] == 1 and s["posts"]["total"] == 5
