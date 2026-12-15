"""Indicatori social dell'ondata 8: post degli enti (RF-SOCIAL-OBB-014), utenti che scrivono a più
enti (RF-SOCIAL-OBB-015), evidenza separata degli utenti privati (RF-SOCIAL-OBB-012/013)."""
from datetime import datetime, timezone

from app.reptech.analytics import (ReptechFilters, entity_meta, entity_replies_to_private, fetch_interlocutions,
                                   fetch_rows, social)
from app.reptech.classifier import FakeReptechClassifier, run_classification
from app.reptech.enrich import entity_post_flags, run_entities
from app.reptech.interlocutions import run_interlocutions
from tests.reptech_helpers import TEMATICO, add, make_project, upload

U = timezone.utc
ENTI = {"anno_riferimento": 2025, "entities": [
    {"id": "xyz", "denominazione": "Banca XYZ", "account": {"x": ["bancaxyz"]}, "classificazione": "banca"},
    {"id": "abc", "denominazione": "Banca ABC", "account": {"x": ["banca_abc"]}, "classificazione": "banca"},
]}


def test_entity_post_flags():
    h = {"bancaxyz": "xyz", "banca_abc": "abc"}
    assert entity_post_flags("@anna ci scriva in DM", None, h) == (False, True)
    assert entity_post_flags("Nuova app disponibile! #banca", None, h) == (False, False)
    assert entity_post_flags("Con @banca_abc per il fintech day", None, h) == (False, False)   # un ente, non un utente
    assert entity_post_flags("RT @giornale: la nostra filiale apre", None, h) == (True, False)
    assert entity_post_flags("Aperta la filiale", "repost", h) == (True, False)
    assert entity_post_flags("scrivi a info@bancaxyz.it", None, h) == (False, False)          # e-mail, non menzione


def _data(db, org):
    pid, ds = make_project(db, org)
    upload(db, pid, ENTI)
    upload(db, pid, TEMATICO, kind="tematico")
    A = lambda text, **kw: add(db, pid, ds, text, **kw)  # noqa: E731
    A("@bancaxyz conto bloccato da giorni", author="anna", external_id="P1", likes=5, shares=1,
      at=datetime(2026, 5, 4, 9, tzinfo=U))
    A("@bancaxyz ancora niente", author="anna", likes=1, at=datetime(2026, 5, 5, 9, tzinfo=U))
    A("@banca_abc app lenta", author="anna", at=datetime(2026, 5, 6, 9, tzinfo=U))
    A("Banca XYZ ottimo servizio", author="bruno", likes=10, shares=3, at=datetime(2026, 5, 6, 9, tzinfo=U))
    A("@anna ci scriva in privato", author="bancaxyz", parent_external_id="P1", at=datetime(2026, 5, 4, 11, tzinfo=U))
    A("Novità: nuova app per i clienti", author="bancaxyz", at=datetime(2026, 5, 7, 9, tzinfo=U))
    A("RT @giornale: Banca XYZ apre a Roma", author="bancaxyz", at=datetime(2026, 5, 8, 9, tzinfo=U))
    A("Grazie @bruno per la fiducia!", author="bancaxyz", at=datetime(2026, 5, 9, 9, tzinfo=U))
    run_entities(db, pid)
    run_classification(db, pid, FakeReptechClassifier(lambda it: ("negativo", (), "bloccato" in it.text_masked)))
    run_interlocutions(db, pid)
    meta = entity_meta(db, pid)
    rows = fetch_rows(db, pid, ReptechFilters(), meta)
    return pid, rows, fetch_interlocutions(db, pid, {r.id for r in rows})


def test_entity_posts_indicators(db, db_org_id):
    pid, rows, inter = _data(db, db_org_id)
    s = social(rows, inter, replies_to_private=entity_replies_to_private(db, pid, rows, inter))
    e = s["entity_posts"]
    assert e["total"] == 4
    assert e["reposts"] == 1 and e["no_repost"] == 3
    assert e["citing_users"] == 2                 # @anna e @bruno
    assert e["replies_to_private"] == 1           # risposta al post P1 di anna
    assert e["to_users"] == 2                     # risposta + citazione


def test_authors_and_private_split(db, db_org_id):
    pid, rows, inter = _data(db, db_org_id)
    p = social(rows, inter)["posts"]
    a = p["authors"]
    assert a["users"] == 2 and a["multi_post_users"] == 1 and a["multi_entity_users"] == 1
    assert a["top"][0] == {"author": "anna", "channel": "Twitter", "posts": 3, "entities": ["abc", "xyz"]}
    assert p["popularity"]["private"]["likes"]["total"] == 16
    assert p["popularity"]["explicit_private"]["reposts"]["total"] == 1
    assert p["popularity"]["implicit_private"]["likes"]["total"] == 10
    assert isinstance(p["topics_private"], list)


def test_replies_fallback_without_db(db, db_org_id):
    """Senza il DB (post padre) contano le sole risposte abbinate alle interlocuzioni."""
    pid, rows, inter = _data(db, db_org_id)
    e = social(rows, inter)["entity_posts"]
    assert e["replies_to_private"] == 1


def test_risposte_a_privati_interrogate_a_blocchi_di_500(db, db_org_id):
    """Con molti post dell'ente le liste `IN (...)` vanno a blocchi di 500 (limite dei parametri dei
    database), senza cambiare il risultato: i post veri stanno dopo i primi 1200."""
    from types import SimpleNamespace

    from sqlalchemy import event

    pid, rows, inter = _data(db, db_org_id)
    finti = [SimpleNamespace(id=10_000_000 + i, author_role="ente", parent_external_id=f"X{i}", is_private_user=False)
             for i in range(1200)]
    attesi = entity_replies_to_private(db, pid, rows, inter)
    assert len(attesi) == 1
    parametri = []

    def conta(conn, cursor, statement, params, context, executemany):
        parametri.append(len(params) if isinstance(params, (list, tuple, dict)) else 0)
    engine = db.get_bind()
    event.listen(engine, "before_cursor_execute", conta)
    try:
        assert entity_replies_to_private(db, pid, finti + list(rows), {}) == attesi
    finally:
        event.remove(engine, "before_cursor_execute", conta)
    assert parametri and max(parametri) <= 502


# --- coppie contenuto + ente (I4, D3, D8, D12) ----------------------------------------------------

def test_due_enti_risposte_e_autori(db, db_org_id):
    """Risposta di un ente a un'interlocuzione per coppia (chiave contenuto + ente) e utente che nomina
    due enti nello stesso post (D12), contato una volta come autore (D8)."""
    from tests.reptech_due_enti import progetto_due_enti
    pid, ids = progetto_due_enti(db, db_org_id)
    rows = fetch_rows(db, pid, ReptechFilters(), entity_meta(db, pid))
    inter = fetch_interlocutions(db, pid, {(r.id, r.target_entity) for r in rows})
    assert set(inter) == {(ids["u1"], "b")}
    assert entity_replies_to_private(db, pid, rows, inter) == {ids["risposta_b"]}
    s = social(rows, inter)
    assert s["entity_posts"]["replies_to_private"] == 1      # ripiego senza DB: chiavi per coppia
    a = s["posts"]["authors"]
    assert (a["users"], a["multi_post_users"], a["multi_entity_users"], a["avg_posts_per_user"]) == (2, 0, 1, 1.0)
    i = s["interlocutions"]["authors"]
    assert (i["users"], i["top"][0]["posts"], i["top"][0]["entities"]) == (1, 1, ["b"])


def test_due_enti_esito_dopo_reiterazione_per_coppia():
    """`positive_after_reiteration` restituisce le chiavi (contenuto, ente): due interlocuzioni sullo
    stesso post per enti diversi restano distinte."""
    from types import SimpleNamespace

    from app.reptech.analytics import positive_after_reiteration
    lun, mer, ven = datetime(2026, 5, 4, 9), datetime(2026, 5, 6, 9), datetime(2026, 5, 8, 9)

    def il(i, mention, ente, quando, esito=None, esito_il=None, reiterazione_di=None):
        return SimpleNamespace(id=i, mention_id=mention, entity_key=ente, opened_at=quando, outcome=esito,
                               outcome_at=esito_il, reiteration_of=reiterazione_di, reiteration_same_topic=False)
    righe = [il(1, 101, "a", lun, "positivo", ven), il(2, 101, "b", lun, "positivo", ven),
             il(3, 102, "b", mer, reiterazione_di=2)]
    assert positive_after_reiteration(righe) == {(101, "b")}
