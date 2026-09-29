from datetime import datetime, timezone

from app.models import MentionEnrichment, MentionEntity
from app.reptech.enrich import run_entities
from tests.reptech_helpers import ENTI, add, make_project, upload

UTC = timezone.utc


def _enr(db, mid):
    return db.get(MentionEnrichment, mid)


def test_user_explicit_implicit_entity_author_and_news(db, db_org_id):
    pid, ds = make_project(db, db_org_id)
    upload(db, pid)                                     # in vigore da febbraio 2026
    m1 = add(db, pid, ds, "@bancaxyz mi avete bloccato il conto, meglio Banca ABC")
    m2 = add(db, pid, ds, "L'inchiesta su PayFast è interessante")
    m3 = add(db, pid, ds, "@utente1 ci scriva in DM", author="@BancaXYZ")
    m4 = add(db, pid, ds, "Banca XYZ multata dall'autorità", author="Il Sole", channel="News")
    m5 = add(db, pid, ds, "Bel tempo a Roma")
    assert run_entities(db, pid) == 5
    e1 = _enr(db, m1)
    assert (e1.target_entity, e1.mention_kind, e1.author_role, e1.is_private_user) == ("xyz", "explicit", "utente", True)
    assert {(x.entity_key, x.kind, x.is_target) for x in db.query(MentionEntity).filter_by(mention_id=m1)} == {
        ("xyz", "explicit", True), ("abc", "implicit", False)}
    assert (_enr(db, m2).target_entity, _enr(db, m2).mention_kind) == ("pay", "implicit")
    e3 = _enr(db, m3)
    assert (e3.author_role, e3.author_entity, e3.target_entity, e3.is_private_user) == ("ente", "xyz", "xyz", False)
    e4 = _enr(db, m4)
    assert (e4.source_type, e4.target_entity, e4.is_private_user) == ("news", "xyz", False)
    assert _enr(db, m5).target_entity is None


def test_dictionary_version_by_publication_date(db, db_org_id):
    pid, ds = make_project(db, db_org_id)
    v1 = {"entities": [{"id": "xyz", "denominazione": "Banca XYZ", "keyword": ["banca xyz"]}]}
    assert upload(db, pid, v1, when=datetime(2026, 1, 5, tzinfo=UTC)).status == "valid"   # da febbraio
    upload(db, pid, ENTI, when=datetime(2026, 4, 5, tzinfo=UTC))           # da maggio (aggiunge PayFast)
    old = add(db, pid, ds, "PayFast non funziona", at=datetime(2026, 3, 1, tzinfo=UTC))
    new = add(db, pid, ds, "PayFast non funziona", at=datetime(2026, 5, 2, tzinfo=UTC))
    before = add(db, pid, ds, "Banca XYZ", at=datetime(2026, 1, 20, tzinfo=UTC))   # prima di ogni versione
    before_pay = add(db, pid, ds, "PayFast non funziona", at=datetime(2026, 1, 20, tzinfo=UTC))
    run_entities(db, pid)
    assert _enr(db, old).target_entity is None
    assert _enr(db, new).target_entity == "pay"
    # storico precedente alla prima versione → prima versione (v1: XYZ sì, PayFast no)
    assert _enr(db, before).target_entity == "xyz"
    assert _enr(db, before_pay).target_entity is None


def test_rerun_idempotent_and_keeps_classification_unless_target_changes(db, db_org_id):
    pid, ds = make_project(db, db_org_id)
    upload(db, pid)
    m = add(db, pid, ds, "@bancaxyz aiuto")
    run_entities(db, pid)
    e = _enr(db, m)
    e.sentiment_class, e.sentiment_score = "negativo", -0.4
    db.commit()
    run_entities(db, pid)
    assert db.query(MentionEntity).filter_by(mention_id=m).count() == 1
    assert _enr(db, m).sentiment_class == "negativo"                 # target invariato → conservato
    upload(db, pid, {"entities": [{"id": "abc", "denominazione": "Banca ABC", "account": {"x": ["bancaxyz"]}}]},
           when=datetime(2026, 5, 1, tzinfo=UTC), apply_now=True)       # l'handle ora è di "abc"
    run_entities(db, pid)
    db.expire_all()
    assert _enr(db, m).target_entity == "abc" and _enr(db, m).sentiment_class is None


def test_no_dictionary_means_no_target(db, db_org_id):
    pid, ds = make_project(db, db_org_id)
    m = add(db, pid, ds, "@bancaxyz aiuto")
    run_entities(db, pid)
    assert _enr(db, m).target_entity is None and db.query(MentionEntity).count() == 0
