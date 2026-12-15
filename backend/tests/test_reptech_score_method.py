"""Metodo dello score di sentiment (`sentiment_score_method`): migrazione, registro dei modelli,
azzeramento al cambio di ente, classificatore finto."""
from datetime import datetime, timezone

from app.models import MentionEnrichment, MentionPrediction
from app.reptech import registry
from app.reptech.classifier import FakeReptechClassifier, classify_into_predictions, run_classification
from app.reptech.core.labels import SCORE_METHODS
from app.reptech.enrich import run_entities
from tests.reptech_helpers import add, make_project, upload

U = timezone.utc


def _seed(db, db_org_id):
    pid, ds = make_project(db, db_org_id)
    upload(db, pid)
    mid = add(db, pid, ds, "@bancaxyz servizio discreto", author="anna", at=datetime(2026, 5, 4, 9, tzinfo=U))
    run_entities(db, pid)
    return pid, mid


def test_metodi_ammessi():
    assert SCORE_METHODS == ("modello", "valore_atteso", "classe")


def test_classificatore_finto_tre_quattro_o_cinque_valori(db, db_org_id):
    pid, mid = _seed(db, db_org_id)
    tre = FakeReptechClassifier(lambda it: ("positivo", ("conti",), True))
    (lbl,) = tre.classify([type("I", (), {"uid": "1", "source_type": "post", "text_masked": "x"})()], [])
    assert (lbl.sentiment, lbl.topics, lbl.interlocution, lbl.score, lbl.probs) == ("positivo", ("conti",), True, None, None)
    quattro = FakeReptechClassifier(lambda it: ("positivo", (), False, 0.3))
    (lbl,) = quattro.classify([type("I", (), {"uid": "1", "source_type": "post", "text_masked": "x"})()], [])
    assert (lbl.score, lbl.probs) == (0.3, None)
    cinque = FakeReptechClassifier(lambda it: ("positivo", (), False, None, [0, 0, 0.5, 0.5, 0]))
    (lbl,) = cinque.classify([type("I", (), {"uid": "1", "source_type": "post", "text_masked": "x"})()], [])
    assert (lbl.score, lbl.probs) == (None, (0, 0, 0.5, 0.5, 0))


def test_attivazione_di_un_modello_copia_score_e_metodo(db, db_org_id):
    pid, mid = _seed(db, db_org_id)
    run_classification(db, pid, FakeReptechClassifier(lambda it: ("positivo", (), False), version="fake@a"))
    e = db.get(MentionEnrichment, mid)
    assert (e.sentiment_score, e.sentiment_score_method) == (0.5, "classe")
    stats = classify_into_predictions(db, pid, FakeReptechClassifier(lambda it: ("positivo", (), False, 0.27),
                                                                     version="fake@b"))
    p = db.query(MentionPrediction).filter_by(model_id=stats["model_id"]).one()
    assert (p.sentiment_score, p.sentiment_score_method) == (0.27, "modello")
    db.refresh(e)
    assert (e.sentiment_score, e.sentiment_score_method) == (0.5, "classe")      # la dashboard non cambia
    registry.activate(db, pid, stats["model_id"])
    db.refresh(e)
    assert (e.sentiment_score, e.sentiment_score_method) == (0.27, "modello")


def test_registro_ricostruito_dalle_righe_esistenti_conserva_il_metodo(db, db_org_id):
    pid, mid = _seed(db, db_org_id)
    e = db.get(MentionEnrichment, mid)
    e.sentiment_class, e.sentiment_score, e.sentiment_score_method = "positivo", 0.5, "classe"
    e.model_versions = {"sentiment": "llm:x/y@v2"}
    db.commit()
    assert registry.ensure_registry(db, pid) == 1
    p = db.query(MentionPrediction).filter_by(mention_id=mid).one()
    assert (p.sentiment_score, p.sentiment_score_method) == (0.5, "classe")


def test_cambio_di_ente_azzera_score_e_metodo(db, db_org_id):
    # al cambio di ente il contenuto prende tutti i campi di valutazione della nuova coppia (D13)
    from app.reptech.pairs import EVAL_FIELDS
    assert "sentiment_score" in EVAL_FIELDS and "sentiment_score_method" in EVAL_FIELDS


def test_playground_riporta_il_metodo(db, db_org_id):
    from app.reptech import monitor as mon
    pid, _ = _seed(db, db_org_id)
    clf = FakeReptechClassifier(lambda it: ("positivo", (), False, 0.9))
    (r,) = mon.analyze(db, pid, [{"text": "@bancaxyz servizio ottimo"}], clf, analysis="sentiment")
    assert (r["sentiment_class"], r["sentiment_score"], r["sentiment_score_method"]) == ("positivo", 0.59, "modello")
