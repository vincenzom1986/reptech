"""Perimetro dei contenuti: ciò che è escluso dagli indicatori non partecipa alle interlocuzioni."""
from datetime import datetime, timezone

import pytest

pytestmark = pytest.mark.requisito("RF-SOCIAL-OBB-002")
U = timezone.utc


def _catena(db, db_org_id, **escluso):
    """Due post di anna verso l'ente a un'ora di distanza (il primo escluso dagli indicatori), poi la
    risposta dell'ente che la cita: l'abbinamento è per vicinanza."""
    from app.models import Interlocution
    from app.reptech.classifier import FakeReptechClassifier, run_classification
    from app.reptech.enrich import run_entities
    from app.reptech.interlocutions import run_interlocutions
    from tests.reptech_helpers import TEMATICO, add, make_project, upload

    pid, ds = make_project(db, db_org_id)
    upload(db, pid)
    upload(db, pid, TEMATICO, kind="tematico")
    add(db, pid, ds, "@bancaxyz conto bloccato, aiuto", author="anna", at=datetime(2026, 5, 4, 9, tzinfo=U),
        **escluso)
    buono = add(db, pid, ds, "@bancaxyz conto bloccato da stamattina", author="anna",
                at=datetime(2026, 5, 4, 10, tzinfo=U))
    risposta = add(db, pid, ds, "@anna verifichiamo subito", author="bancaxyz",
                   at=datetime(2026, 5, 4, 11, tzinfo=U))
    run_entities(db, pid)
    run_classification(db, pid, FakeReptechClassifier(lambda it: ("neutro", (), True)))
    n = run_interlocutions(db, pid)
    return n, db.query(Interlocution).filter_by(project_id=pid).all(), buono, risposta


def _verifica(n, righe, buono, risposta):
    assert n == 1 and len(righe) == 1
    assert righe[0].mention_id == buono
    assert righe[0].response_mention_id == risposta and righe[0].match_method == "heuristic"
    assert righe[0].reiteration_of is None


def test_lo_spam_non_apre_interlocuzioni_ne_fa_da_precedente(db, db_org_id):
    _verifica(*_catena(db, db_org_id, spam=True))


def test_il_duplicato_non_apre_interlocuzioni_ne_fa_da_precedente(db, db_org_id):
    _verifica(*_catena(db, db_org_id, is_duplicate=True))


def test_un_post_escluso_non_sottrae_la_risposta_dell_ente(db, db_org_id):
    """Due post di anna verso l'ente; il secondo, più vicino alla risposta, è spam. La risposta cita
    anna senza riferimento al post: va abbinata al primo, non consumata da quello escluso."""
    from app.models import Interlocution
    from app.reptech.classifier import FakeReptechClassifier, run_classification
    from app.reptech.enrich import run_entities
    from app.reptech.interlocutions import run_interlocutions
    from tests.reptech_helpers import TEMATICO, add, make_project, upload

    pid, ds = make_project(db, db_org_id)
    upload(db, pid)
    upload(db, pid, TEMATICO, kind="tematico")
    buono = add(db, pid, ds, "@bancaxyz conto bloccato, aiuto", author="anna", at=datetime(2026, 5, 4, 9, tzinfo=U))
    add(db, pid, ds, "@bancaxyz conto bloccato da stamattina", author="anna",
        at=datetime(2026, 5, 4, 10, tzinfo=U), spam=True)
    risposta = add(db, pid, ds, "@anna verifichiamo subito", author="bancaxyz",
                   at=datetime(2026, 5, 4, 11, tzinfo=U))
    run_entities(db, pid)
    run_classification(db, pid, FakeReptechClassifier(lambda it: ("neutro", (), True)))
    n = run_interlocutions(db, pid)
    _verifica(n, db.query(Interlocution).filter_by(project_id=pid).all(), buono, risposta)
