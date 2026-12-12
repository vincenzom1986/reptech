"""Interlocuzioni esplicite (rivolte all'account dell'ente) e implicite (l'ente è solo nominato)."""
from datetime import datetime, timezone

import pytest

pytestmark = pytest.mark.requisito("RF-SOCIAL-OBB-003")
U = timezone.utc
SEMPRE = lambda it: ("neutro", (), True)      # noqa: E731 — ogni post etichettato come interlocuzione
MAI = lambda it: ("neutro", (), False)        # noqa: E731


def _stadi(db, db_org_id, post, etichetta=SEMPRE):
    """Un progetto con i dizionari di prova e i post dati (testo, autore); esegue i tre stadi.
    Ritorna (id dei post, interlocuzioni per id del post, indicatori social)."""
    from app.models import Interlocution
    from app.reptech import analytics as ra
    from app.reptech.classifier import FakeReptechClassifier, run_classification
    from app.reptech.enrich import run_entities
    from app.reptech.interlocutions import run_interlocutions
    from tests.reptech_helpers import TEMATICO, add, make_project, upload

    pid, ds = make_project(db, db_org_id)
    upload(db, pid)
    upload(db, pid, TEMATICO, kind="tematico")
    ids = [add(db, pid, ds, testo, author=autore, at=datetime(2026, 5, 4, 9 + i, tzinfo=U))
           for i, (testo, autore) in enumerate(post)]
    run_entities(db, pid)
    run_classification(db, pid, FakeReptechClassifier(etichetta))
    run_interlocutions(db, pid)
    inter = {x.mention_id: x for x in db.query(Interlocution).filter_by(project_id=pid)}
    meta = ra.entity_meta(db, pid)
    righe = ra.fetch_rows(db, pid, ra.ReptechFilters(), meta)
    return ids, inter, ra.social(righe, ra.fetch_interlocutions(db, pid, {r.id for r in righe}))


def test_rivolta_all_account_dell_ente_e_esplicita(db, db_org_id):
    (q,), inter, s = _stadi(db, db_org_id, [("@bancaxyz conto bloccato, aiuto", "anna")])
    assert inter[q].kind == "explicit" and inter[q].entity_key == "xyz"
    assert (s["interlocutions"]["explicit"], s["interlocutions"]["implicit"]) == (1, 0)


def test_con_il_solo_nome_dell_ente_e_implicita(db, db_org_id):
    (q,), inter, s = _stadi(db, db_org_id, [("Banca XYZ mi ha bloccato il conto, qualcuno sa perché?", "anna")])
    assert inter[q].kind == "implicit" and inter[q].entity_key == "xyz"
    assert (s["interlocutions"]["explicit"], s["interlocutions"]["implicit"]) == (0, 1)


def test_post_esplicito_non_etichettato_non_e_interlocuzione_ma_resta_tra_gli_espliciti(db, db_org_id):
    _, inter, s = _stadi(db, db_org_id, [("@bancaxyz bella la nuova campagna", "anna")], etichetta=MAI)
    assert inter == {}
    assert s["interlocutions"]["total"] == 0
    assert (s["posts"]["total"], s["posts"]["explicit"], s["posts"]["implicit"]) == (1, 1, 0)


def test_account_e_nome_insieme_e_esplicita(db, db_org_id):
    (q,), inter, s = _stadi(db, db_org_id, [("Banca XYZ non risponde, @bancaxyz il conto è bloccato", "anna")])
    assert inter[q].kind == "explicit"
    assert (s["interlocutions"]["explicit"], s["interlocutions"]["implicit"]) == (1, 0)


def test_il_post_dell_ente_non_e_mai_interlocuzione(db, db_org_id):
    """Il post dell'account dell'ente nomina e cita l'ente stesso; il classificatore di prova
    etichetta tutto come interlocuzione. Resta un post dell'ente."""
    (p,), inter, s = _stadi(db, db_org_id, [("Banca XYZ: nuovi orari, scrivete a @bancaxyz", "bancaxyz")])
    assert inter == {}
    assert s["interlocutions"]["total"] == 0
    assert s["entity_posts"]["total"] == 1 and s["posts"]["total"] == 0


@pytest.mark.xfail(strict=True, reason="differenza aperta: il post di un account diventato dell'ente con un "
                                       "nuovo dizionario resta nella tabella delle interlocuzioni")
def test_il_post_di_un_account_riconosciuto_dopo_come_dell_ente_non_resta_interlocuzione(db, db_org_id):
    """Un account scrive all'ente ed è etichettato come interlocuzione; una versione successiva del
    Dizionario Enti lo dichiara account dell'ente stesso. Rifatti gli stadi, quel post è dell'ente:
    non deve più comparire tra le interlocuzioni."""
    from app.models import Interlocution
    from app.reptech import analytics as ra
    from app.reptech.classifier import FakeReptechClassifier, run_classification
    from app.reptech.enrich import run_entities
    from app.reptech.interlocutions import run_interlocutions
    from tests.reptech_helpers import ENTI, add, make_project, upload

    pid, ds = make_project(db, db_org_id)
    upload(db, pid)
    p = add(db, pid, ds, "@bancaxyz qui è tutto fermo", author="xyz_assistenza", at=datetime(2026, 5, 4, 9, tzinfo=U))
    run_entities(db, pid)
    run_classification(db, pid, FakeReptechClassifier(SEMPRE))
    assert run_interlocutions(db, pid) == 1                     # finché è un utente, è un'interlocuzione

    nuovo = {"entities": [dict(e, account={"x": ["bancaxyz", "xyz_assistenza"]}) if e["id"] == "xyz" else e
                          for e in ENTI["entities"]]}
    upload(db, pid, nuovo, when=datetime(2026, 3, 5, tzinfo=U))
    run_entities(db, pid)
    run_classification(db, pid, FakeReptechClassifier(SEMPRE))
    run_interlocutions(db, pid)
    meta = ra.entity_meta(db, pid)
    righe = ra.fetch_rows(db, pid, ra.ReptechFilters(), meta)
    assert [r.author_role for r in righe if r.id == p] == ["ente"]
    s = ra.social(righe, ra.fetch_interlocutions(db, pid, {r.id for r in righe}))
    assert s["interlocutions"]["total"] == 0
    assert db.query(Interlocution).filter_by(project_id=pid).count() == 0
