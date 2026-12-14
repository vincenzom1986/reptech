from datetime import datetime, timezone

from app.models import MentionEnrichment
from app.reptech.classifier import FakeReptechClassifier, LiteLLMReptechClassifier, run_classification
from app.reptech.enrich import run_entities
from tests.reptech_helpers import TEMATICO, add, make_project, upload

UTC = timezone.utc


def _seed(db, org_id):
    pid, ds = make_project(db, org_id)
    upload(db, pid)
    upload(db, pid, TEMATICO, kind="tematico")
    ids = {
        "u1": add(db, pid, ds, "@bancaxyz mi hanno truffato con un sms falso, conto bloccato!"),
        "u2": add(db, pid, ds, "Banca ABC app ottima"),
        "ente": add(db, pid, ds, "@utente1 ci scriva in DM", author="bancaxyz"),
        "news": add(db, pid, ds, "Banca XYZ multata per phishing", author="Sole", channel="News"),
        "off": add(db, pid, ds, "Bel tempo a Roma"),
    }
    run_entities(db, pid)
    return pid, ids


def fn(item):
    t = item.text_masked.lower()
    if "truffato" in t:
        return ("fortemente negativo", ("truffe",), True)
    if "ottima" in t:
        return ("positivo", (), False)
    if "multata" in t:
        return ("negativo", (), True)            # interlocuzione proposta su una news → ignorata
    return ("neutro", ("app",), True)


def test_classification_fields(db, db_org_id):
    pid, ids = _seed(db, db_org_id)
    clf = FakeReptechClassifier(fn, batch_size=2)
    assert run_classification(db, pid, clf) == {"done": 3, "failed": 0}
    e = {k: db.get(MentionEnrichment, v) for k, v in ids.items()}
    assert (e["u1"].sentiment_class, e["u1"].sentiment_score, e["u1"].is_interlocution) == ("fortemente negativo", -1.0, True)
    assert e["u1"].topic_primary == "truffe" and set(e["u1"].topic_evidence) == {"truffato", "sms falso"}
    assert e["u1"].topics == ["truffe", "conti"]
    assert (e["u2"].sentiment_class, e["u2"].sentiment_score, e["u2"].topic_primary) == ("positivo", 0.5, "app")
    assert e["ente"].sentiment_class is None and e["ente"].is_interlocution is None   # post dell'ente: non classificato
    assert (e["news"].sentiment_score, e["news"].is_interlocution) == (-0.5, None)
    assert e["off"].sentiment_class is None                       # fuori perimetro: non classificata
    assert e["u1"].model_versions["sentiment"] == "fake@0"
    # il modello riceve SOLO testo mascherato
    assert all("Banca" not in i.text_masked and "bancaxyz" not in i.text_masked.lower().replace("@[ente", "")
               for i in clf.seen)


def test_failed_rows_retried_next_run(db, db_org_id):
    pid, ids = _seed(db, db_org_id)
    flaky = FakeReptechClassifier(lambda it: None if "ottima" in it.text_masked else fn(it))
    assert run_classification(db, pid, flaky) == {"done": 2, "failed": 1}
    assert run_classification(db, pid, FakeReptechClassifier(fn)) == {"done": 1, "failed": 0}
    assert run_classification(db, pid, FakeReptechClassifier(fn)) == {"done": 0, "failed": 0}


def test_provider_exception_is_counted_not_raised(db, db_org_id):
    pid, _ = _seed(db, db_org_id)

    class Boom(FakeReptechClassifier):
        def classify(self, *a, **k):
            raise RuntimeError("rate limit")
    assert run_classification(db, pid, Boom()) == {"done": 0, "failed": 3}


def test_litellm_classifier_uses_complete_with_org(monkeypatch):
    seen = {}

    def fake_complete(messages, *, model=None, db=None, org_id=None, timeout=30.0, **kw):
        seen.update(model=model, org_id=org_id)
        return '[{"i":1,"sentiment":"negativo","topics":[],"interlocution":true}]'
    monkeypatch.setattr("app.ingest.ai.llm.complete", fake_complete)
    from app.reptech.core.llm_labeler import LabelItem
    out = LiteLLMReptechClassifier().classify([LabelItem("1", "post", "[ENTE_TARGET] ko")], [], org_id=7)
    assert out[0].sentiment == "negativo" and seen == {"model": None, "org_id": 7}


def test_topic_rules_ignore_entity_names(db, db_org_id):
    pid, ds = make_project(db, db_org_id)
    upload(db, pid, {"entities": [{"id": "fs", "denominazione": "Fintech Stella", "keyword": ["fintech stella"]}]})
    upload(db, pid, {"topics": [{"id": "fintech", "name": "Fintech", "keywords": ["fintech"]},
                                {"id": "app", "name": "App", "keywords": ["app"]}]}, kind="tematico")
    m = add(db, pid, ds, "Fintech Stella: app che non funziona")
    run_entities(db, pid)
    run_classification(db, pid, FakeReptechClassifier(lambda it: ("negativo", (), True)))
    e = db.get(MentionEnrichment, m)
    assert e.topic_primary == "app" and e.topics == ["app"]


def test_new_thematic_dictionary_reapplied_without_llm(db, db_org_id):
    from app.reptech.classifier import apply_topic_rules
    pid, ds = make_project(db, db_org_id)
    upload(db, pid)
    upload(db, pid, TEMATICO, kind="tematico")
    m = add(db, pid, ds, "@bancaxyz il mutuo è fermo da mesi")
    run_entities(db, pid)
    clf = FakeReptechClassifier(lambda it: ("negativo", ("app",), True))
    run_classification(db, pid, clf)
    e = db.get(MentionEnrichment, m)
    assert e.topic_primary == "app"                                   # regole: nulla → topic LLM
    upload(db, pid, {"topics": [{"id": "mutui", "name": "Mutui", "keywords": ["mutuo"]}]}, kind="tematico",
           when=datetime(2026, 5, 1, tzinfo=timezone.utc), apply_now=True)
    assert run_classification(db, pid, clf) == {"done": 0, "failed": 0}          # nessuna nuova chiamata LLM
    assert apply_topic_rules(db, pid) == 1
    db.expire_all()
    e = db.get(MentionEnrichment, m)
    assert (e.topic_primary, e.topics, e.topic_evidence) == ("mutui", ["mutui", "app"], ["mutuo"])
    assert e.model_versions["sentiment"] == "fake@0" and e.model_versions["llm_topics"] == ["app"]


# --- coppie contenuto + ente (I4, D1, D2, D6) ---------------------------------------------------

def _per_ente(it):
    """Negativo solo se il segnaposto dell'ente della coppia è subito prima di «non funziona»."""
    return ("negativo", (), True) if "[ENTE_TARGET] non funziona" in it.text_masked else ("positivo", (), False)


def _due_enti(db, org_id):
    from tests.reptech_helpers import ENTI
    pid, ds = make_project(db, org_id)
    upload(db, pid, ENTI)
    upload(db, pid, TEMATICO, kind="tematico")
    m = add(db, pid, ds, "@bancaxyz ottima, @banca_abc non funziona")       # principale: xyz (prima esplicita)
    run_entities(db, pid)
    return pid, ds, m


def _coppia(db, m, ente):
    from app.models import MentionEntity
    return db.query(MentionEntity).filter_by(mention_id=m, entity_key=ente).one()


def test_each_pair_judged_with_its_own_mask(db, db_org_id):
    from app.models import MentionPrediction
    pid, _, m = _due_enti(db, db_org_id)
    clf = FakeReptechClassifier(_per_ente)
    assert run_classification(db, pid, clf) == {"done": 2, "failed": 0}
    a, b, e = _coppia(db, m, "xyz"), _coppia(db, m, "abc"), db.get(MentionEnrichment, m)
    assert (a.sentiment_class, b.sentiment_class, e.sentiment_class) == ("positivo", "negativo", "positivo")
    assert (a.is_interlocution, b.is_interlocution) == (False, True)
    assert a.classified_at is not None and b.classified_at is not None
    assert b.model_versions["sentiment"] == "fake@0" and b.topics is not None
    assert sorted(i.text_masked for i in clf.seen) == ["@[ENTE_ALTRO] ottima, @[ENTE_TARGET] non funziona",
                                                       "@[ENTE_TARGET] ottima, @[ENTE_ALTRO] non funziona"]
    # D10: le predizioni del registro restano per contenuto, sull'ente principale
    assert [(p.mention_id, p.sentiment_class) for p in db.query(MentionPrediction)] == [(m, "positivo")]


def test_pairs_classified_once(db, db_org_id):
    pid, _, _ = _due_enti(db, db_org_id)
    run_classification(db, pid, FakeReptechClassifier(_per_ente))
    again = FakeReptechClassifier(_per_ente)
    assert run_classification(db, pid, again) == {"done": 0, "failed": 0} and again.seen == []


def test_after_migration_only_missing_pairs(db, db_org_id):
    """Dopo la migrazione contenuto e coppia principale sono valutati, le altre coppie no (D4): solo
    «Ricalcola» (`backlog`, D15) le valuta, gli avvii automatici no."""
    from app.reptech.pairs import EVAL_FIELDS
    pid, _, m = _due_enti(db, db_org_id)
    run_classification(db, pid, FakeReptechClassifier(_per_ente))
    b = _coppia(db, m, "abc")
    for f in EVAL_FIELDS:
        setattr(b, f, None)
    db.commit()
    auto = FakeReptechClassifier(_per_ente)
    assert run_classification(db, pid, auto) == {"done": 0, "failed": 0} and auto.seen == []
    clf, job = FakeReptechClassifier(_per_ente), {}
    stats = run_classification(db, pid, clf, job=job, backlog=True)
    assert stats == {"done": 1, "failed": 0} and job["total"] == 1
    assert [i.text_masked for i in clf.seen] == ["@[ENTE_ALTRO] ottima, @[ENTE_TARGET] non funziona"]
    assert _coppia(db, m, "abc").sentiment_class == "negativo"
    assert db.get(MentionEnrichment, m).sentiment_class == "positivo"


def test_entity_post_naming_another_entity_not_classified(db, db_org_id):
    """D6: un post di un ente che nomina un altro ente non genera valutazioni."""
    from tests.reptech_helpers import ENTI
    pid, ds = make_project(db, db_org_id)
    upload(db, pid, ENTI)
    add(db, pid, ds, "@banca_abc collaborazione con noi, servizio che non funziona", author="bancaxyz")
    run_entities(db, pid)
    clf = FakeReptechClassifier(_per_ente)
    assert run_classification(db, pid, clf) == {"done": 0, "failed": 0} and clf.seen == []


def test_topic_rules_per_pair_copy_only_principal(db, db_org_id, monkeypatch):
    from app.reptech import classifier as cl
    from app.reptech.classifier import apply_topic_rules
    pid, _, m = _due_enti(db, db_org_id)
    run_classification(db, pid, FakeReptechClassifier(_per_ente))
    upload(db, pid, {"topics": [{"id": "qualita", "name": "Qualità", "keywords": ["non funziona"]}]},
           kind="tematico", when=datetime(2026, 5, 1, tzinfo=timezone.utc), apply_now=True)
    seen, orig = [], cl._assign_topics

    def spy(row, masked, published, tv):
        seen.append((row.entity_key if hasattr(row, "entity_key") else None, masked))
        return orig(row, masked, published, tv)
    monkeypatch.setattr(cl, "_assign_topics", spy)
    assert apply_topic_rules(db, pid) == 2
    assert sorted(seen) == [("abc", "@[ENTE_ALTRO] ottima, @[ENTE_TARGET] non funziona"),
                            ("xyz", "@[ENTE_TARGET] ottima, @[ENTE_ALTRO] non funziona")]
    db.expire_all()
    a, b, e = _coppia(db, m, "xyz"), _coppia(db, m, "abc"), db.get(MentionEnrichment, m)
    assert a.topic_primary == b.topic_primary == e.topic_primary == "qualita"
    # il contenuto è la copia della coppia principale (D2), non di quella di abc
    monkeypatch.setattr(cl, "_assign_topics", lambda row, *a: setattr(row, "topic_primary", row.entity_key))
    apply_topic_rules(db, pid)
    db.expire_all()
    assert (db.get(MentionEnrichment, m).topic_primary, _coppia(db, m, "abc").topic_primary) == ("xyz", "abc")
