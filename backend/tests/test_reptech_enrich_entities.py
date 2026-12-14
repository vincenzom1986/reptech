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


# --- coppie contenuto + ente: upsert al ricalcolo (I4, D6, D13) ---

def _coppie(db, mid):
    return {x.entity_key: x for x in db.query(MentionEntity).filter_by(mention_id=mid)}


def test_ricalcolo_conserva_la_valutazione_delle_coppie(db, db_org_id):
    pid, ds = make_project(db, db_org_id)
    upload(db, pid)
    m = add(db, pid, ds, "@bancaxyz ottima, @banca_abc non funziona")
    run_entities(db, pid)
    b = _coppie(db, m)["abc"]
    quando = datetime(2026, 5, 5, 10, tzinfo=UTC)
    b.sentiment_class, b.sentiment_score, b.classified_at = "negativo", -0.6, quando
    pair_id = b.id
    db.commit()
    run_entities(db, pid)
    db.expire_all()
    coppie = _coppie(db, m)
    assert set(coppie) == {"xyz", "abc"}
    b = coppie["abc"]
    assert (b.id, b.sentiment_class, b.sentiment_score) == (pair_id, "negativo", -0.6)
    assert b.classified_at is not None and b.is_target is False
    assert coppie["xyz"].is_target is True


def test_coppia_di_ente_non_piu_nominato_sparisce(db, db_org_id):
    from app.models import Mention
    pid, ds = make_project(db, db_org_id)
    upload(db, pid)
    m = add(db, pid, ds, "@bancaxyz ottima, @banca_abc non funziona")
    run_entities(db, pid)
    keep_id = _coppie(db, m)["xyz"].id
    db.get(Mention, m).text = "@bancaxyz ottima"
    db.commit()
    run_entities(db, pid)
    db.expire_all()
    coppie = _coppie(db, m)
    assert set(coppie) == {"xyz"} and coppie["xyz"].id == keep_id


# v1: "abc" è solo un nome (menzione implicita), il principale è "xyz" (esplicito).
# v2: "abc" ha l'account @banca_abc, citato prima di @bancaxyz: il principale diventa "abc".
_V1_SOLO_NOME = {"entities": [
    {"id": "xyz", "denominazione": "Banca XYZ S.p.A.", "account": {"x": ["bancaxyz"]}, "classificazione": "banca"},
    {"id": "abc", "denominazione": "Banca ABC", "keyword": ["banca abc"], "classificazione": "banca"},
]}
_TESTO_D13 = "@banca_abc Banca ABC non funziona, @bancaxyz ottima"


def _cambio_principale(db, db_org_id, valuta_b):
    pid, ds = make_project(db, db_org_id)
    assert upload(db, pid, _V1_SOLO_NOME).status == "valid"
    m = add(db, pid, ds, _TESTO_D13)
    run_entities(db, pid)
    e = _enr(db, m)
    assert e.target_entity == "xyz"
    e.sentiment_class, e.sentiment_score, e.classified_at = "positivo", 0.6, datetime(2026, 5, 5, tzinfo=UTC)
    if valuta_b:
        b = _coppie(db, m)["abc"]
        b.sentiment_class, b.sentiment_score, b.sentiment_score_method = "negativo", -0.6, "modello"
        b.topics, b.topic_primary, b.tone = ["conti"], "conti", "arrabbiato"
        b.is_interlocution, b.classified_at = True, datetime(2026, 5, 6, tzinfo=UTC)
    db.commit()
    upload(db, pid, ENTI, when=datetime(2026, 5, 1, tzinfo=UTC), apply_now=True)
    run_entities(db, pid)
    db.expire_all()
    return m


def test_d13_nuovo_principale_riusa_la_valutazione_della_coppia(db, db_org_id):
    from app.reptech.pairs import EVAL_FIELDS
    m = _cambio_principale(db, db_org_id, valuta_b=True)
    e, coppie = _enr(db, m), _coppie(db, m)
    assert e.target_entity == "abc"
    assert coppie["abc"].is_target is True and coppie["xyz"].is_target is False
    assert {f: getattr(e, f) for f in EVAL_FIELDS} == {f: getattr(coppie["abc"], f) for f in EVAL_FIELDS}
    assert (e.sentiment_class, e.sentiment_score, e.topics, e.is_interlocution) == ("negativo", -0.6, ["conti"], True)


def test_d13_nuovo_principale_senza_valutazione_lascia_il_contenuto_vuoto(db, db_org_id):
    from app.reptech.pairs import EVAL_FIELDS
    m = _cambio_principale(db, db_org_id, valuta_b=False)
    e = _enr(db, m)
    assert e.target_entity == "abc"
    assert all(getattr(e, f) is None for f in EVAL_FIELDS)


def test_post_di_un_ente_crea_le_coppie_come_prima(db, db_org_id):
    pid, ds = make_project(db, db_org_id)
    upload(db, pid)
    m = add(db, pid, ds, "@banca_abc grazie, ne parliamo con PayFast", author="@BancaXYZ")
    run_entities(db, pid)
    run_entities(db, pid)
    e = _enr(db, m)
    assert (e.author_role, e.author_entity, e.target_entity) == ("ente", "xyz", "xyz")
    assert {(x.entity_key, x.kind, x.is_target) for x in db.query(MentionEntity).filter_by(mention_id=m)} == {
        ("abc", "explicit", False), ("pay", "implicit", False)}


def _predizioni(db, pid, *mids):
    """Due modelli del registro, ciascuno con una predizione per ogni contenuto dato."""
    from app.models import MentionPrediction, ReptechModel
    for v in ("fake@1", "fake@2"):
        mod = ReptechModel(project_id=pid, version=v, backend="fake", params={}, active=False)
        db.add(mod)
        db.flush()
        for mid in mids:
            db.add(MentionPrediction(project_id=pid, mention_id=mid, model_id=mod.id, sentiment_class="positivo"))
    db.commit()


def _contate(db, mid):
    from app.models import MentionPrediction
    return db.query(MentionPrediction).filter_by(mention_id=mid).count()


def test_d13_cambio_di_principale_cancella_le_predizioni_del_contenuto(db, db_org_id):
    """Le predizioni del registro (confronto tra modelli, D10) valgono per il testo mascherato verso
    il vecchio ente principale: al cambio non si portano sul nuovo ente."""
    pid, ds = make_project(db, db_org_id)
    upload(db, pid, _V1_SOLO_NOME)
    m = add(db, pid, ds, _TESTO_D13)
    altro = add(db, pid, ds, "@bancaxyz aiuto")
    run_entities(db, pid)
    _predizioni(db, pid, m, altro)
    run_entities(db, pid)                                   # nessun cambio: predizioni intatte
    assert (_contate(db, m), _contate(db, altro)) == (2, 2)
    upload(db, pid, ENTI, when=datetime(2026, 5, 1, tzinfo=UTC), apply_now=True)
    run_entities(db, pid)
    db.expire_all()
    assert _enr(db, m).target_entity == "abc" and _enr(db, altro).target_entity == "xyz"
    assert (_contate(db, m), _contate(db, altro)) == (0, 2)
