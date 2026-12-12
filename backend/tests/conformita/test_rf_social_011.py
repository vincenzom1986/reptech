"""Dimensioni di ogni post: ente, giudizio e score, argomento, fonte e lingua."""
from datetime import datetime, timezone

import pytest

pytestmark = pytest.mark.requisito("RF-SOCIAL-OBB-011")
U = timezone.utc
GIUDIZI = {"molto_negativo", "negativo", "neutro", "positivo", "molto_positivo"}


def _righe(db, db_org_id, post):
    """Esegue i tre stadi sui post dati (testo, è un'interlocuzione, altri campi) e ritorna le righe
    degli indicatori nell'ordine di inserimento."""
    from app.reptech import analytics as ra
    from app.reptech.classifier import FakeReptechClassifier, run_classification
    from app.reptech.enrich import run_entities
    from app.reptech.interlocutions import run_interlocutions
    from tests.reptech_helpers import TEMATICO, add, make_project, upload

    pid, ds = make_project(db, db_org_id)
    upload(db, pid)
    upload(db, pid, TEMATICO, kind="tematico")
    ids = [add(db, pid, ds, testo, author="anna", at=datetime(2026, 5, 4, 9 + i, tzinfo=U), **campi)
           for i, (testo, _, campi) in enumerate(post)]
    domande = {testo for testo, e_domanda, _ in post if e_domanda}
    run_entities(db, pid)
    run_classification(db, pid, FakeReptechClassifier(
        lambda it: ("negativo", (), any(it.text_masked.endswith(t.split(" ", 1)[1]) for t in domande))))
    run_interlocutions(db, pid)
    by_id = {r.id: r for r in ra.fetch_rows(db, pid, ra.ReptechFilters(), ra.entity_meta(db, pid))}
    return pid, [by_id[i] for i in ids]


def test_post_e_interlocuzione_espongono_tutte_le_dimensioni(db, db_org_id):
    _, (semplice, domanda) = _righe(db, db_org_id, [
        ("@bancaxyz che fatica aprire un conto da voi", False, {"language": "it"}),
        ("@bancaxyz ho ricevuto un sms falso, cosa devo fare?", True, {"language": "it", "channel": "Facebook"}),
    ])
    assert (semplice.is_interlocution, domanda.is_interlocution) == (False, True)
    for r, argomento, canale in ((semplice, "conti", "Twitter"), (domanda, "truffe", "Facebook")):
        assert r.target_entity == "xyz"
        assert r.sentiment_class == "negativo" and r.sentiment_class in GIUDIZI
        assert r.sentiment_score is not None and -1 <= r.sentiment_score < 0
        assert r.topic_primary == argomento
        assert r.channel == canale
        assert r.language == "it"


def test_un_post_senza_lingua_resta_negli_indicatori_ma_senza_la_dimensione_lingua(db, db_org_id):
    """Stato di fatto, non regola: la lingua è quella fornita dalla fonte; se manca non viene dedotta.
    Il post conta negli indicatori generali ma sparisce appena si filtra per lingua."""
    from app.reptech import analytics as ra

    pid, (senza, con) = _righe(db, db_org_id, [
        ("@bancaxyz conto bloccato da ieri", True, {}),
        ("@bancaxyz conto bloccato anche a me", True, {"language": "it"}),
    ])
    assert senza.language is None and con.language == "it"
    assert senza.target_entity == "xyz" and senza.sentiment_class == "negativo" and senza.topic_primary == "conti"
    meta = ra.entity_meta(db, pid)
    assert {r.id for r in ra.fetch_rows(db, pid, ra.ReptechFilters(langs=("it",)), meta)} == {con.id}
    assert "it" in ra.filters_meta(db, pid, meta)["langs"]
