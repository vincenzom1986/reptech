from datetime import datetime, timezone

from app.models import MentionEnrichment, MentionPrediction, ReptechModel
from app.reptech import registry
from app.reptech.analytics import ReptechFilters, entity_meta, fetch_rows
from app.reptech.classifier import FakeReptechClassifier, classify_into_predictions, run_classification
from app.reptech.enrich import run_entities
from tests.reptech_helpers import ENTI, TEMATICO, add, make_project, upload

U = timezone.utc


def _seed(db, org_id):
    pid, ds = make_project(db, org_id)
    upload(db, pid, ENTI)
    upload(db, pid, TEMATICO, kind="tematico")
    ids = [add(db, pid, ds, "@bancaxyz conto bloccato", author="anna"),
           add(db, pid, ds, "Banca ABC app ottima", author="bruno"),
           add(db, pid, ds, "@bancaxyz ci scriva", author="bancaxyz")]          # post dell'ente: non classificato
    run_entities(db, pid)
    return pid, ids


NEG = FakeReptechClassifier(lambda it: ("negativo", (), True), version="fake@neg")
POS = FakeReptechClassifier(lambda it: ("positivo", ("app",), False), version="fake@pos")


def test_first_model_registered_active_with_predictions(db, db_org_id):
    pid, ids = _seed(db, db_org_id)
    run_classification(db, pid, NEG)
    models = registry.list_models(db, pid)
    assert [(m["version"], m["active"], m["predictions"], m["backend"]) for m in models] == [("fake@neg", True, 2, "fake")]
    p = db.query(MentionPrediction).filter_by(mention_id=ids[0]).one()
    assert (p.sentiment_class, p.is_interlocution) == ("negativo", True)


def test_second_model_only_predictions_then_activate(db, db_org_id):
    pid, ids = _seed(db, db_org_id)
    run_classification(db, pid, NEG)
    stats = classify_into_predictions(db, pid, POS)
    assert stats["done"] == 2
    assert classify_into_predictions(db, pid, POS)["done"] == 0                     # già fatte: si saltano
    assert {e.sentiment_class for e in db.query(MentionEnrichment) if e.sentiment_class} == {"negativo"}
    pos_id = stats["model_id"]
    assert registry.active_model(db, pid).version == "fake@neg"
    # RF-IA-RETR-OBB-001: gli indicatori leggono il modello scelto
    meta = entity_meta(db, pid)
    rows = fetch_rows(db, pid, ReptechFilters(model=pos_id), meta)
    assert {r.sentiment_class for r in rows if r.sentiment_class} == {"positivo"}
    assert len(fetch_rows(db, pid, ReptechFilters(model=pos_id, sentiments=("positivo",)), meta)) == 2
    assert len(fetch_rows(db, pid, ReptechFilters(sentiments=("positivo",)), meta)) == 0
    n = registry.activate(db, pid, pos_id)
    assert n == 2 and registry.active_model(db, pid).id == pos_id
    e = db.get(MentionEnrichment, ids[0])
    assert (e.sentiment_class, e.is_interlocution, e.model_versions["sentiment"]) == ("positivo", False, "fake@pos")
    assert e.topics == ["conti", "app"]                                              # regole + topic LLM del nuovo modello
    from app.models import Interlocution
    assert db.query(Interlocution).count() == 0                                      # interlocuzioni ricalcolate


def test_ensure_registry_backfills_legacy_rows(db, db_org_id):
    pid, ids = _seed(db, db_org_id)
    for mid, v in ((ids[0], "llm:openrouter/deepseek/deepseek-chat@v1"), (ids[1], "lexicon@v1")):
        e = db.get(MentionEnrichment, mid)
        e.sentiment_class, e.sentiment_score = "negativo", -0.5
        e.model_versions = {"sentiment": v, "llm_topics": []}
    e = db.get(MentionEnrichment, ids[1])
    db.commit()
    assert registry.ensure_registry(db, pid) == 2
    assert registry.ensure_registry(db, pid) == 0                                    # idempotente
    models = {m.version: m for m in db.query(ReptechModel)}
    assert models["llm:openrouter/deepseek/deepseek-chat@v1"].params == {"llm_model": "openrouter/deepseek/deepseek-chat"}
    assert models["lexicon@v1"].backend == "lexicon"
    assert sum(m.active for m in models.values()) == 1


def test_lexicon_active_gives_way_to_llm(db, db_org_id):
    from app.reptech.core.lexicon import LexiconReptechClassifier
    pid, _ = _seed(db, db_org_id)
    run_classification(db, pid, LexiconReptechClassifier())
    assert registry.active_model(db, pid).backend == "lexicon"
    registry.register(db, pid, NEG, activate_if_none=True)
    assert registry.active_model(db, pid).version == "fake@neg"


def test_pipeline_uses_active_llm_model(db, db_org_id, monkeypatch):
    from app.reptech import pipeline
    from app.reptech.classifier import LiteLLMReptechClassifier
    pid, _ = _seed(db, db_org_id)
    from app.reptech.core.llm_labeler import PROMPT_VERSION
    m = ReptechModel(project_id=pid, version=f"llm:x/y@{PROMPT_VERSION}", backend="llm", params={"llm_model": "x/y"},
                     active=True)
    db.add(m)
    db.commit()
    seen = []

    def fake_classify(self, items, topics, *, db=None, org_id=None):
        seen.append(self.model)
        return FakeReptechClassifier().classify(items, topics)
    monkeypatch.setattr(LiteLLMReptechClassifier, "classify", fake_classify)
    job = {}
    pipeline.run_pipeline(db, pid, job)
    assert seen == ["x/y"] and job["classified"] == 2
    assert db.query(MentionPrediction).filter_by(model_id=m.id).count() == 2


def test_activate_resets_non_principal_pairs(db, db_org_id):
    """D14: le predizioni valgono per l'ente principale; contenuto e coppia principale le prendono,
    le altre coppie tornano da valutare (nessun indicatore mescola due modelli)."""
    from app.models import MentionEntity
    from app.reptech.pairs import EVAL_FIELDS
    pid, ds = make_project(db, db_org_id)
    upload(db, pid, ENTI)
    upload(db, pid, TEMATICO, kind="tematico")
    m = add(db, pid, ds, "@bancaxyz conto bloccato, @banca_abc idem", author="anna")
    run_entities(db, pid)
    run_classification(db, pid, NEG)
    pairs = {p.entity_key: p for p in db.query(MentionEntity).filter_by(mention_id=m)}
    assert pairs["abc"].sentiment_class == "negativo"
    pos_id = classify_into_predictions(db, pid, POS)["model_id"]
    assert registry.activate(db, pid, pos_id) == 1
    db.expire_all()
    pairs = {p.entity_key: p for p in db.query(MentionEntity).filter_by(mention_id=m)}
    e = db.get(MentionEnrichment, m)
    assert (e.sentiment_class, e.model_versions["sentiment"]) == ("positivo", "fake@pos")
    assert (pairs["xyz"].sentiment_class, pairs["xyz"].model_versions["sentiment"]) == ("positivo", "fake@pos")
    assert pairs["xyz"].topics == e.topics == ["conti", "app"] and pairs["xyz"].classified_at is not None
    assert all(getattr(pairs["abc"], f) is None for f in EVAL_FIELDS)
