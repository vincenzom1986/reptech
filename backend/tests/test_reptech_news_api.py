from datetime import datetime, timezone

import pytest
from sqlalchemy.orm import sessionmaker

from app.models import Dataset
from app.reptech import topic_model as tm
from app.reptech.classifier import FakeReptechClassifier, apply_topic_rules, run_classification
from app.reptech.enrich import run_entities
from app.reptech.exclusions import run_exclusions
from app.reptech.interlocutions import run_interlocutions
from tests.reptech_helpers import ENTI, TEMATICO, add, upload

U = timezone.utc
CLS = {"KO": "fortemente negativo", "NO": "negativo", "OK": "positivo"}


def clf(it):
    for tag, c in CLS.items():
        if tag in it.text_masked:
            return (c, (), tag != "OK")
    return ("neutro", (), False)


@pytest.fixture
def npid(client, db_engine):
    pid = client.post("/projects", json={"name": "RT", "kind": "reptech"}).json()["id"]
    S = sessionmaker(bind=db_engine)
    with S() as db:
        ds = Dataset(project_id=pid, filename="s.csv")
        db.add(ds)
        db.commit()
        upload(db, pid, ENTI)
        upload(db, pid, TEMATICO, kind="tematico")
        A = lambda text, **kw: add(db, pid, ds.id, text, channel="News", **kw)
        A("Banca XYZ KO truffa con sms falso ai clienti", author="Il Sole", title="Truffa ai clienti XYZ",
          at=datetime(2026, 5, 2, 9, tzinfo=U))
        A("Banca XYZ NO phishing, clienti truffati", author="Corriere", title="Phishing XYZ",
          at=datetime(2026, 5, 3, 9, tzinfo=U))
        A("Banca ABC OK utile in crescita per il conto", author="Il Sole", title="ABC, utile in crescita",
          at=datetime(2026, 6, 3, 9, tzinfo=U))
        A("Banca ABC OK utile in crescita per il conto", author="Altro", title="ABC, utile in crescita",
          at=datetime(2026, 6, 4, 9, tzinfo=U))                                        # duplicato
        A("Banca XYZ e Banca ABC in calo", author="Il Sole", title="Rassegna stampa del giorno",
          at=datetime(2026, 6, 5, 9, tzinfo=U))                                        # rassegna
        add(db, pid, ds.id, "@bancaxyz NO truffa subita", author="anna", at=datetime(2026, 5, 6, 9, tzinfo=U))
        run_entities(db, pid)
        run_exclusions(db, pid)
        run_classification(db, pid, FakeReptechClassifier(clf))
        apply_topic_rules(db, pid)
        run_interlocutions(db, pid)
    return pid


def test_news_endpoint(client, npid):
    d = client.get(f"/projects/{npid}/reptech/news").json()
    assert d["totals"]["articles"] == 3 and d["totals"]["tutela"] == 3       # duplicato e rassegna esclusi
    amb = {a["topic"]: a for a in d["ambiti"]}
    assert amb["truffe"]["count"] == 2 and amb["truffe"]["pct"] == 66.7
    assert {k["keyword"] for k in amb["truffe"]["keywords"]} >= {"truffa", "phishing"}
    assert d["general"] == [] and d["totals"]["unassigned_general"] == 3
    assert client.get(f"/projects/{npid}/reptech/news", params={"period": "2026-06"}).json()["totals"]["articles"] == 1


def test_comparison_and_topic_detail(client, npid):
    c = client.get(f"/projects/{npid}/reptech/comparison").json()
    assert (c["totals"]["posts"], c["totals"]["articles"]) == (1, 3)
    t = client.get(f"/projects/{npid}/reptech/topics/truffe").json()
    assert t["name"] == "Truffe" and (t["totals"]["posts"], t["totals"]["articles"]) == (1, 2)
    assert t["entities"][0]["entity"] == "xyz"
    # il filtro topic corrente non restringe l'approfondimento
    t2 = client.get(f"/projects/{npid}/reptech/topics/truffe", params={"topics": "conti"}).json()
    assert t2["totals"] == t["totals"]


def test_titles_by_sentiment_and_keyword(client, npid):
    r = client.get(f"/projects/{npid}/reptech/mentions", params={"kind": "articles", "order": "sentiment"})
    assert r.headers["x-total-count"] == "3"
    assert [m["sentiment_class"] for m in r.json()] == ["fortemente negativo", "negativo", "positivo"]
    k = client.get(f"/projects/{npid}/reptech/mentions", params={"kind": "articles", "keyword": "phishing"}).json()
    assert [m["title"] for m in k] == ["Phishing XYZ"]
    assert client.get(f"/projects/{npid}/reptech/mentions", params={"order": "caso"}).status_code == 422


def test_topic_model_queue_and_cache_refresh(client, npid, db_engine):
    st = client.get(f"/projects/{npid}/reptech/topic-model").json()
    assert st == {"latest": None, "active": None, "topics": {"news": 0, "post": 0}}
    run = client.post(f"/projects/{npid}/reptech/topic-model").json()
    assert run["status"] == "queued" and run["requested_by"]
    assert client.post(f"/projects/{npid}/reptech/topic-model").json()["id"] == run["id"]
    before = client.get(f"/projects/{npid}/reptech/news").json()
    assert before["general"] == []
    S = sessionmaker(bind=db_engine)
    with S() as db:                                   # il worker (altro processo) elabora la run
        tm.MIN_DOCS, old = 1, tm.MIN_DOCS
        try:
            tm.process_run(db, tm.claim_next_run(db), tm.FakeTopicModeler(lambda d: 4 if "truff" in d.lower() else 5))
        finally:
            tm.MIN_DOCS = old
    after = client.get(f"/projects/{npid}/reptech/news").json()     # count invariato: la cache si rinnova lo stesso
    assert {g["topic"]: g["count"] for g in after["general"]} == {4: 2, 5: 1}
    st = client.get(f"/projects/{npid}/reptech/topic-model").json()
    assert st["active"]["status"] == "done" and st["topics"]["news"] == 2
    gen = client.get(f"/projects/{npid}/reptech/mentions", params={"kind": "articles", "general_topic": 5}).json()
    assert [m["topic_general"] for m in gen] == [5]


def test_pipeline_enqueues_topic_run(client, npid, db_engine, monkeypatch):
    from app.reptech import pipeline
    monkeypatch.setattr(pipeline, "CLASSIFIER_FACTORY", lambda: FakeReptechClassifier(clf))
    S = sessionmaker(bind=db_engine)
    with S() as db:
        job = {}
        pipeline.run_pipeline(db, npid, job)
        assert job["excluded"] == {"duplicate": 1, "roundup": 1}
        assert tm.latest_run(db, npid).status == "queued"
