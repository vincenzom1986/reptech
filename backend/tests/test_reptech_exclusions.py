from datetime import datetime, timezone

from app.models import MentionEnrichment
from app.reptech.classifier import FakeReptechClassifier, run_classification
from app.reptech.core.sources import EXCLUSION_LABELS, exclusion_reason
from app.reptech.enrich import run_entities
from app.reptech.exclusions import news_dup_key, pick_duplicates, run_exclusions
from tests.reptech_helpers import ENTI, add, make_project, upload

U = timezone.utc
BODY = "Banca XYZ ha annunciato nuove condizioni per i conti correnti dei propri clienti."


def test_exclusion_reason_news_and_posts():
    assert exclusion_reason("post", None, "Fantastico conto! #adv @bancaxyz", 1) == "sponsor"
    assert exclusion_reason("post", None, "@bancaxyz conto bloccato", 1) is None
    assert exclusion_reason("news", "Titolo valido", "  ab ", 1) == "empty_body"
    assert exclusion_reason("news", "Titolo valido", None, 1) == "empty_body"
    assert exclusion_reason("news", "XY", BODY, 1) == "short_title"
    # titolo ASSENTE esclude (I18)
    assert exclusion_reason("news", None, BODY, 1) == "no_title"
    assert exclusion_reason("news", "", BODY, 1) == "no_title"
    # corpo che ripete il solo titolo (I19)
    assert exclusion_reason("news", "Banca XYZ, nuove condizioni", "banca xyz nuove condizioni.", 1) == "title_only"
    assert exclusion_reason("news", "Rassegna stampa del 4 maggio", BODY, 1) == "roundup"
    assert exclusion_reason("news", "Titolo", "Rassegna: le banche oggi. " + BODY, 1) == "roundup"
    # espressioni di mercato solo nel titolo (I17): nel corpo non escludono
    assert exclusion_reason("news", "Borsa: Ftse Mib in rialzo", BODY, 1) == "roundup"
    assert exclusion_reason("news", "Titolo", "Borsa: Ftse Mib in rialzo, bene le banche. " + BODY, 1) is None
    # "rassegna stampa" in fondo a un articolo lungo non basta: si guarda solo l'inizio del corpo
    assert exclusion_reason("news", "Titolo", BODY + " x" * 400 + " rassegna stampa", 1) is None
    assert exclusion_reason("news", "Titolo", BODY, 5) == "multi_entity"
    assert exclusion_reason("news", "Titolo", BODY, 5, has_topic=True) is None        # tocca un ambito (I17)
    assert exclusion_reason("news", "Titolo", BODY, 4) is None
    assert set(EXCLUSION_LABELS) >= {"sponsor", "empty_body", "no_title", "short_title", "title_only", "roundup",
                                     "multi_entity", "duplicate"}


def test_dup_key_normalises_and_oldest_wins():
    assert news_dup_key("Titolo!", "Corpo  dell'articolo https://x.it") == news_dup_key("titolo", "corpo dell articolo")
    t1, t2 = datetime(2026, 5, 1), datetime(2026, 5, 2)
    items = [("k", t2, 1), ("k", t1, 2), ("k", None, 3), ("z", t1, 4)]
    assert pick_duplicates(items) == {1, 3}


def test_run_exclusions_marks_rows_and_skips_classification(db, db_org_id):
    pid, ds = make_project(db, db_org_id)
    upload(db, pid, ENTI)
    A = lambda text, **kw: add(db, pid, ds, text, **kw)
    ok = A(BODY, author="Il Giornale", channel="News", title="Banca XYZ, nuove condizioni",
           at=datetime(2026, 5, 1, tzinfo=U))
    dup = A(BODY, author="Altra Testata", channel="News", title="Banca XYZ, nuove condizioni",
            at=datetime(2026, 5, 2, tzinfo=U))
    short = A("Banca XYZ", author="Il Giornale", channel="News", title="Banca XYZ ok")
    roundup = A(BODY, author="Il Giornale", channel="News", title="Rassegna stampa: le banche")
    sponsor = A("@bancaxyz conto top #adv", author="influencer")
    post = A("@bancaxyz conto bloccato", author="anna")
    run_entities(db, pid)
    counts = run_exclusions(db, pid)
    assert counts == {"duplicate": 1, "roundup": 1, "sponsor": 1}
    reason = {e.mention_id: e.excluded_reason for e in db.query(MentionEnrichment)}
    assert (reason[ok], reason[dup], reason[roundup], reason[sponsor], reason[post]) == \
        (None, "duplicate", "roundup", "sponsor", None)
    assert reason[short] is None           # corpo "Banca XYZ" = 9 caratteri: valido
    fake = FakeReptechClassifier()
    run_classification(db, pid, fake)
    assert {int(i.uid) for i in fake.seen} == {ok, short, post}
    # idempotente: un secondo run dà lo stesso risultato
    assert run_exclusions(db, pid) == counts


def test_articles_are_analysed_with_their_title(db, db_org_id):
    from app.reptech.core.sources import content_of
    assert content_of("Titolo", "Corpo", "news") == "Titolo. Corpo"
    assert content_of("Titolo", "Titolo e poi corpo", "news") == "Titolo e poi corpo"      # non si ripete
    assert content_of("Titolo", None, "news") == "Titolo"
    assert content_of("Titolo", "Corpo", "post") == "Corpo"
    pid, ds = make_project(db, db_org_id)
    upload(db, pid, ENTI)
    mid = add(db, pid, ds, "L'istituto invita alla prudenza dopo le segnalazioni.", author="Il Giornale",
              channel="News", title="Banca XYZ, clienti truffati con sms falsi")
    run_entities(db, pid)
    assert db.get(MentionEnrichment, mid).target_entity == "xyz"                        # ente solo nel titolo
    fake = FakeReptechClassifier()
    run_classification(db, pid, fake)
    assert fake.seen[0].text_masked.startswith("[ENTE_TARGET], clienti truffati")
