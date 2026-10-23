from datetime import datetime, timezone

import pytest
from sqlalchemy.orm import sessionmaker

from app.models import GeneralTopic, MentionEnrichment, TopicModelRun
from app.reptech import topic_model as tm
from app.reptech import worker
from app.reptech.enrich import run_entities
from app.reptech.exclusions import run_exclusions
from tests.reptech_helpers import ENTI, add, make_project, upload

U = timezone.utc


def _seed(db, org_id, n_news=24, n_posts=22):
    pid, ds = make_project(db, org_id)
    upload(db, pid, ENTI)
    for i in range(n_news):
        topic = "phishing sms clienti truffati" if i % 2 else "utile trimestre crescita investimenti"
        add(db, pid, ds, f"Banca XYZ {topic} articolo numero {i}", author="Testata", channel="News",
            title=f"Titolo {i}", at=datetime(2026, 5, 1 + i % 20, tzinfo=U))
    for i in range(n_posts):
        add(db, pid, ds, f"@bancaxyz app non funziona bonifico {i}", author=f"u{i}")
    add(db, pid, ds, "@bancaxyz risposta", author="bancaxyz")          # post dell'ente: fuori
    add(db, pid, ds, "@bancaxyz conto top #adv", author="influencer")  # sponsorizzato: fuori
    run_entities(db, pid)
    run_exclusions(db, pid)
    return pid


def test_build_docs_masks_entity_and_scopes(db, db_org_id):
    pid = _seed(db, db_org_id)
    docs = tm.build_docs(db, pid)
    assert len(docs["news"]) == 24 and len(docs["post"]) == 22        # ente e sponsor esclusi
    assert all("XYZ" not in d and "bancaxyz" not in d and "ENTE_" not in d for _, d in docs["news"] + docs["post"])
    assert docs["news"][0][1].startswith("Titolo 0 ")


def test_queue_dedup_claim_and_requeue(db, db_org_id):
    pid = _seed(db, db_org_id, 0, 0)
    r1 = tm.enqueue_run(db, pid)
    assert tm.enqueue_run(db, pid).id == r1.id                         # una sola run in coda
    claimed = tm.claim_next_run(db)
    assert (claimed.id, claimed.status) == (r1.id, "running")
    assert tm.claim_next_run(db) is None
    assert tm.enqueue_run(db, pid).id != r1.id                         # con una run in corso se ne accoda un'altra
    assert tm.requeue_stale(db) == 1
    assert db.get(TopicModelRun, r1.id).status == "queued"


def test_process_run_saves_clusters_and_assignments(db, db_org_id):
    pid = _seed(db, db_org_id)
    fake = tm.FakeTopicModeler(lambda d: 1 if "phishing" in d else (2 if "utile" in d else None))
    run = tm.process_run(db, tm.claim_next_run(db) or tm.enqueue_run(db, pid) and tm.claim_next_run(db), fake)
    assert run.status == "done" and run.model_version == "fake-topics@0"
    assert run.n_docs == {"news": 24, "post": 22}
    assert fake.calls == [24, 22]                                       # un fit per fonte, intero dataset
    topics = tm.general_topics(db, pid)
    assert {t: v["size"] for t, v in topics["news"].items()} == {1: 12, 2: 12}
    assert "phishing" in topics["news"][1]["keywords"] and " · " in topics["news"][1]["label"]
    assert topics["post"] == {}                                         # nessun post assegnato a un cluster
    news_rows = db.query(MentionEnrichment).filter_by(source_type="news").all()
    assert sorted({e.topic_general for e in news_rows}) == [1, 2]


def test_small_scope_skipped_and_new_run_replaces_old(db, db_org_id):
    pid = _seed(db, db_org_id, n_news=24, n_posts=5)
    tm.enqueue_run(db, pid)
    tm.process_run(db, tm.claim_next_run(db), tm.FakeTopicModeler(lambda d: 7))
    tm.enqueue_run(db, pid)
    run2 = tm.process_run(db, tm.claim_next_run(db), tm.FakeTopicModeler(lambda d: 3))
    assert tm.active_run(db, pid).id == run2.id
    assert list(tm.general_topics(db, pid)["news"]) == [3] and tm.general_topics(db, pid)["post"] == {}
    assert {e.topic_general for e in db.query(MentionEnrichment).filter_by(source_type="post")} == {None}


def test_failed_run_keeps_previous_active(db, db_org_id):
    pid = _seed(db, db_org_id)
    tm.enqueue_run(db, pid)
    ok = tm.process_run(db, tm.claim_next_run(db), tm.FakeTopicModeler(lambda d: 1))

    class Boom:
        version = "boom"

        def fit(self, docs):
            raise RuntimeError("memoria esaurita")
    tm.enqueue_run(db, pid)
    bad = tm.process_run(db, tm.claim_next_run(db), Boom())
    assert (bad.status, bad.error) == ("failed", "memoria esaurita")
    assert tm.active_run(db, pid).id == ok.id
    assert db.query(GeneralTopic).filter_by(run_id=bad.id).count() == 0


def test_worker_run_once(db, db_org_id, db_engine):
    pid = _seed(db, db_org_id)
    tm.enqueue_run(db, pid)
    factory = sessionmaker(bind=db_engine)
    assert worker.run_once(factory, lambda: tm.FakeTopicModeler(lambda d: 0)) is True
    assert worker.run_once(factory, lambda: tm.FakeTopicModeler()) is False
    db.expire_all()
    assert tm.latest_run(db, pid).status == "done"


def test_bertopic_modeler_tfidf_offline():
    pytest.importorskip("bertopic")
    docs = ([f"truffa phishing sms falso conto svuotato cliente {i}" for i in range(40)]
            + [f"mutuo tasso rata surroga casa banca {i}" for i in range(40)])
    assign, words = tm.BERTopicModeler("tfidf", min_topic_size=5).fit(docs)
    assert len(assign) == 80 and len(words) >= 2
    first, second = {a for a in assign[:40] if a is not None}, {a for a in assign[40:] if a is not None}
    assert first and second and not (first & second)


def test_merge_same_label():
    words = {0: ["truffa", "sms", "conto", "x"], 3: ["truffa", "sms", "conto", "y"], 5: ["mutuo", "rata", "tasso"]}
    assign, merged = tm.merge_same_label([3, 0, None, 5, 3], words)
    assert assign == [0, 0, None, 5, 0] and sorted(merged) == [0, 5]


def test_run_stores_quality_metrics(db, db_org_id):
    pid = _seed(db, db_org_id)
    tm.enqueue_run(db, pid)
    run = tm.process_run(db, tm.claim_next_run(db),
                         tm.FakeTopicModeler(lambda d: 1 if "phishing" in d else (2 if "utile" in d else None)))
    m = run.params["metrics"]["news"]
    assert m["n_topics"] == 2 and 0 < m["diversity_pct"] <= 100
    assert -1 <= m["coherence_npmi"] <= 1 and "coherence_umass" in m
    assert tm.quality_metrics({0: ["a"]}, ["a b"]) == {"n_topics": 1}
