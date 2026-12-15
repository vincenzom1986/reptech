"""Indicatori sui post pubblicati dall'ente."""
import pytest

from app.reptech import analytics as ra
from tests.conformita.scenari import interloc, per_coppia, riga

pytestmark = pytest.mark.requisito("RF-SOCIAL-OBB-014")


def test_post_dellente_verso_utenti_risposte_a_privati_repost_e_citazioni():
    righe = [riga(1, privato=True, interlocuzione=True),
             riga(10, ruolo="ente"),                                   # comunicazione generale
             riga(11, ruolo="ente", padre="E1"),                       # risposta a un post
             riga(12, ruolo="ente", cita_utente=True),                 # cita un utente
             riga(13, ruolo="ente", e_repost=True),                    # repost
             riga(14, ruolo="ente")]                                   # risposta abbinata al post 1
    e = ra.social(righe, per_coppia(interloc(1, risposta=14, minuti=10.0)))["entity_posts"]
    assert e["total"] == 5
    assert (e["to_users"], e["to_users_pct"]) == (3, 60.0)            # 11, 12, 14
    assert e["replies_to_private"] == 1                               # 14
    assert (e["no_repost"], e["reposts"]) == (4, 1)
    assert e["citing_users"] == 1


def test_la_risposta_a_uninterlocuzione_del_mese_precedente_conta_nel_mese_della_risposta(db, db_org_id):
    """Interlocuzione di un utente privato il 31 maggio alle 23:00 UTC; l'ente risponde il 1° giugno citandolo,
    senza riferimento al post (abbinamento per vicinanza). Il file di giugno conta la risposta."""
    from datetime import datetime, timezone

    from app.models import Interlocution, MentionEnrichment
    from app.reptech import indicators
    from app.reptech.classifier import FakeReptechClassifier, run_classification
    from app.reptech.enrich import run_entities
    from app.reptech.interlocutions import run_interlocutions
    from tests.reptech_helpers import TEMATICO, add, make_project, upload

    utc = timezone.utc
    pid, ds = make_project(db, db_org_id)
    upload(db, pid)
    upload(db, pid, TEMATICO, kind="tematico")
    domanda = add(db, pid, ds, "@bancaxyz conto bloccato, aiuto", author="anna",
                  at=datetime(2026, 5, 31, 23, tzinfo=utc))
    risposta = add(db, pid, ds, "@anna verifichiamo subito", author="bancaxyz",
                   at=datetime(2026, 6, 1, 8, tzinfo=utc))
    run_entities(db, pid)
    run_classification(db, pid, FakeReptechClassifier(lambda it: ("neutro", (), True)))
    assert run_interlocutions(db, pid) == 1
    il = db.query(Interlocution).filter_by(project_id=pid).one()
    assert (il.mention_id, il.response_mention_id, il.match_method) == (domanda, risposta, "heuristic")
    assert db.query(MentionEnrichment).filter_by(mention_id=domanda).one().is_private_user is True

    _, righe, _ = indicators.build(db, pid, "social", "2026-06")
    for chiave in ("xyz", indicators.SYSTEM_KEY):
        r = next(x for x in righe if x["ente"] == chiave)
        assert r["post_ente"] == 1
        assert r["post_ente_verso_utenti"] == 1
        assert r["post_ente_risposte_privati"] == 1
    _, maggio, _ = indicators.build(db, pid, "social", "2026-05")
    assert next(x for x in maggio if x["ente"] == "xyz")["post_ente_risposte_privati"] == 0
