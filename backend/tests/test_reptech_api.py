from datetime import datetime, timezone

import pytest
from sqlalchemy.orm import sessionmaker

from app.reptech.classifier import FakeReptechClassifier, run_classification
from app.reptech.enrich import run_entities
from app.reptech.interlocutions import run_interlocutions
from tests.reptech_helpers import ENTI, TEMATICO, add, upload

U = timezone.utc


@pytest.fixture
def pid(client, db_engine):
    pid = client.post("/projects", json={"name": "RT", "kind": "reptech"}).json()["id"]
    S = sessionmaker(bind=db_engine)
    with S() as db:
        from app.models import Dataset
        ds = Dataset(project_id=pid, filename="s.csv")
        db.add(ds)
        db.commit()
        upload(db, pid, ENTI)
        upload(db, pid, TEMATICO, kind="tematico")
        add(db, pid, ds.id, "@bancaxyz conto bloccato KO", author="anna", external_id="A1",
            url="https://x.com/anna/1", at=datetime(2026, 5, 4, 9, tzinfo=U))
        add(db, pid, ds.id, "@anna ci scriva in DM", author="bancaxyz", parent_external_id="A1",
            at=datetime(2026, 5, 4, 9, 45, tzinfo=U))
        add(db, pid, ds.id, "Banca ABC app OK", author="bruno", at=datetime(2026, 6, 1, 9, tzinfo=U))
        add(db, pid, ds.id, "Banca XYZ multata", author="Sole", channel="News", title="XYZ multata",
            at=datetime(2026, 6, 2, 9, tzinfo=U))
        run_entities(db, pid)
        run_classification(db, pid, FakeReptechClassifier(
            lambda it: ("negativo", (), True) if "KO" in it.text_masked else ("positivo", (), False)))
        run_interlocutions(db, pid)
    return pid


def test_home_social_entities(client, pid):
    h = client.get(f"/projects/{pid}/reptech/home").json()
    assert h["totals"] == {"posts": 2, "interlocutions": 1, "articles": 1}
    s = client.get(f"/projects/{pid}/reptech/social", params={"period": "2026-05"}).json()
    assert s["interlocutions"]["avg_first_response_minutes"] == 45.0
    ents = client.get(f"/projects/{pid}/reptech/entities").json()
    assert [e["entity"] for e in ents][:2] == ["abc", "xyz"] or [e["entity"] for e in ents][:2] == ["xyz", "abc"]
    assert {e["entity"] for e in ents} == {"xyz", "abc", "pay"}          # anche enti senza contenuti


def test_multi_value_filters(client, pid):
    h = client.get(f"/projects/{pid}/reptech/home", params=[("entities", "xyz"), ("entities", "abc"),
                                                            ("sentiments", "positivo")]).json()
    assert h["totals"]["posts"] == 1


def test_entity_card(client, pid):
    c = client.get(f"/projects/{pid}/reptech/entities/xyz").json()
    assert c["entity"]["name"] == "Banca XYZ S.p.A." and c["home"]["totals"]["articles"] == 1
    assert c["social"]["interlocutions"]["explicit_answered"] == 1
    assert client.get(f"/projects/{pid}/reptech/entities/nessuno").status_code == 404


def test_mentions_reader(client, pid):
    r = client.get(f"/projects/{pid}/reptech/mentions", params={"kind": "interlocutions"})
    assert r.headers["x-total-count"] == "1"
    m = r.json()[0]
    assert m["text"].startswith("@bancaxyz") and m["url"] == "https://x.com/anna/1"
    assert m["interlocution"]["response_text"] == "@anna ci scriva in DM"
    assert m["interlocution"]["match_method"] == "metadata" and m["interlocution"]["response_minutes"] == 45.0
    assert (m["language"], m["language_origin"]) == ("und", "dedotta")     # fonte senza lingua, testo troppo povero
    # la risposta invita in privato: è già l'intervento (45 minuti); nessuna risoluzione dichiarata né conferma
    i = m["interlocution"]
    assert (i["intervention_minutes"], i["intervention_at"]) == (45.0, "2026-05-04T09:45:00")
    assert (i["entity_resolution_minutes"], i["user_confirmation_minutes"]) == (None, None)
    art = client.get(f"/projects/{pid}/reptech/mentions", params={"kind": "articles"}).json()
    assert art[0]["title"] == "XYZ multata" and art[0]["published_at"] == "2026-06-02T09:00:00"
    page = client.get(f"/projects/{pid}/reptech/mentions", params={"kind": "all", "limit": 2, "offset": 2})
    assert page.headers["x-total-count"] == "4" and len(page.json()) == 2
    assert client.get(f"/projects/{pid}/reptech/mentions", params={"kind": "boh"}).status_code == 422


def test_mentions_reader_esito_senza_risposta(client, db_engine):
    """Il lettore mostra l'esito anche quando l'ente non ha risposto."""
    pid = client.post("/projects", json={"name": "RT2", "kind": "reptech"}).json()["id"]
    S = sessionmaker(bind=db_engine)
    with S() as db:
        from app.models import Dataset
        ds = Dataset(project_id=pid, filename="s.csv")
        db.add(ds)
        db.commit()
        upload(db, pid, ENTI)
        upload(db, pid, TEMATICO, kind="tematico")
        add(db, pid, ds.id, "@bancaxyz conto bloccato KO", author="anna", at=datetime(2026, 5, 4, 9, tzinfo=U))
        add(db, pid, ds.id, "@bancaxyz grazie, ora è tutto risolto", author="anna",
            at=datetime(2026, 5, 5, 9, tzinfo=U))
        run_entities(db, pid)
        run_classification(db, pid, FakeReptechClassifier(
            lambda it: ("negativo", (), True) if "KO" in it.text_masked else ("positivo", (), False)))
        run_interlocutions(db, pid)
    r = client.get(f"/projects/{pid}/reptech/mentions", params={"kind": "interlocutions"})
    assert r.status_code == 200 and r.headers["x-total-count"] == "1"
    i = r.json()[0]["interlocution"]
    assert (i["response_text"], i["response_at"], i["response_minutes"], i["match_method"]) == (None, None, None, "none")
    assert (i["outcome"], i["outcome_text"]) == ("positivo", "@bancaxyz grazie, ora è tutto risolto")
    assert (i["resolution_minutes"], i["private_handoff"]) == (None, False)
    assert (i["intervention_minutes"], i["intervention_at"], i["entity_resolution_minutes"],
            i["user_confirmation_minutes"]) == (None, None, None, None)      # senza risposta, nessun tempo
    # la quota della dashboard conta solo le interlocuzioni con risposta: qui nessuna
    s = client.get(f"/projects/{pid}/reptech/social", params={"period": "2026-05"}).json()["interlocutions"]
    assert (s["answered"], s["resolved"], s["resolved_pct"], s["avg_resolution_minutes"]) == (0, 0, None, None)
    assert (s["resolved_all"], s["resolved_all_pct"]) == (1, 100.0)


def test_filters_meta_validation_and_guards(client, pid):
    fm = client.get(f"/projects/{pid}/reptech/filters-meta").json()
    assert fm["months"] == ["2026-05", "2026-06"] and len(fm["entities"]) == 3
    assert fm["topic_names"]["app"] == "App e home banking"
    assert client.get(f"/projects/{pid}/reptech/home", params={"period": "2026-13"}).status_code == 422
    assert client.get(f"/projects/{pid}/reptech/home", params={"sentiments": "arrabbiato"}).status_code == 422
    lp = client.post("/projects", json={"name": "L"}).json()["id"]
    assert client.get(f"/projects/{lp}/reptech/home").status_code == 409


def test_cache_hit_same_payload(client, pid):
    a = client.get(f"/projects/{pid}/reptech/social").json()
    b = client.get(f"/projects/{pid}/reptech/social").json()
    assert a == b
