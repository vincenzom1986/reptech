"""Il secondo calcolo ricostruisce da sé l'abbinamento delle risposte e le regole strutturali degli
esiti: prima lo si prova su casi scritti a mano (valori attesi calcolati a mano), poi lo si confronta
con il motore (`test_ricalcolo_demo.py`)."""
from datetime import datetime, timezone

import pytest

from tests.conformita import ricalcolo

pytestmark = pytest.mark.requisito("RF-SOCIAL-OBB-004")
U = timezone.utc


def _g(giorno, ora=9, minuto=0):
    return datetime(2026, 5, giorno, ora, minuto, tzinfo=U)


def _progetto(db, db_org_id, post, interlocuzione=lambda testo: "KO" in testo):
    from app.reptech.classifier import FakeReptechClassifier, run_classification
    from app.reptech.enrich import run_entities
    from app.reptech.interlocutions import run_interlocutions
    from tests.reptech_helpers import TEMATICO, add, make_project, upload
    pid, ds = make_project(db, db_org_id)
    upload(db, pid)
    upload(db, pid, TEMATICO, kind="tematico")
    ids = {k: add(db, pid, ds, testo, author=autore, at=quando, **kw) for k, (testo, autore, quando, kw) in post.items()}
    run_entities(db, pid)
    run_classification(db, pid, FakeReptechClassifier(
        lambda it: ("negativo", (), interlocuzione(it.text_masked))))
    run_interlocutions(db, pid)
    return pid, ids


def test_citazione_come_parola_intera():
    assert ricalcolo._cita("@anna verifichiamo", "anna")
    assert ricalcolo._cita("Ciao @Anna.", "anna")
    assert not ricalcolo._cita("@annamaria verifichiamo", "anna")
    assert not ricalcolo._cita("@anna.rossi verifichiamo", "anna")
    assert not ricalcolo._cita("scriva a info@anna", "anna")
    assert not ricalcolo._cita("@anna", "")                       # autore vuoto: nessuna citazione


def test_abbinamento_ricalcolato_su_casi_scritti_a_mano(db, db_org_id):
    pid, ids = _progetto(db, db_org_id, {
        # anna: risposta diretta dopo 9 giorni (vale a qualunque distanza) e una citazione dopo 8 giorni,
        # prima nel tempo ma fuori dalla finestra di risposta: non è candidata
        "anna": ("@bancaxyz conto bloccato KO", "anna", _g(4), {"external_id": "A1"}),
        "cit_anna": ("@anna verifichiamo", "bancaxyz", _g(12), {}),
        "dir_anna": ("risolviamo", "bancaxyz", _g(13), {"parent_external_id": "A1"}),
        # dario: citazione dopo 1 ora e risposta diretta dopo 1 giorno: vale la citazione, prima nel tempo
        "dario": ("@bancaxyz carta KO", "dario", _g(6), {"external_id": "D1"}),
        "cit_dario": ("@dario verifichiamo", "bancaxyz", _g(6, 10), {}),
        "dir_dario": ("risolviamo", "bancaxyz", _g(7), {"parent_external_id": "D1"}),
        # annamaria: la citazione di @anna non è sua; @annamaria dopo 8 giorni è fuori finestra
        "annamaria": ("@bancaxyz app KO", "annamaria", _g(4), {}),
        "tardi": ("@annamaria eccoci", "bancaxyz", _g(12, 9, 1), {}),
        # bruno e carla citati nello stesso post: la stessa risposta vale per entrambi
        "bruno": ("@bancaxyz bonifico KO", "bruno", _g(5), {}),
        "carla": ("@bancaxyz bonifico KO", "carla", _g(5, 10), {}),
        "entrambi": ("@bruno @carla ci scrivete in DM?", "bancaxyz", _g(5, 12), {}),
    })
    attese = ricalcolo.risposte_attese(db, pid)
    # una interlocuzione per coppia contenuto + ente (D3): chiave (id del post, ente)
    assert attese == {
        (ids["anna"], "xyz"): (ids["dir_anna"], "metadata", 12960.0),      # 9 giorni
        (ids["dario"], "xyz"): (ids["cit_dario"], "heuristic", 60.0),
        (ids["annamaria"], "xyz"): (None, "none", None),
        (ids["bruno"], "xyz"): (ids["entrambi"], "heuristic", 180.0),
        (ids["carla"], "xyz"): (ids["entrambi"], "heuristic", 120.0),
    }
    assert ricalcolo.controlla_risposte(db, pid) == []           # il motore fa lo stesso
    assert ricalcolo.controlla_esiti(db, pid) == []


def test_controlla_risposte_segnala_una_differenza(db, db_org_id):
    from app.models import Interlocution
    pid, ids = _progetto(db, db_org_id, {
        "anna": ("@bancaxyz conto bloccato KO", "anna", _g(4), {}),
        "r": ("@anna verifichiamo", "bancaxyz", _g(4, 10), {}),
    })
    riga = db.query(Interlocution).filter_by(project_id=pid).one()
    riga.response_minutes = 61.0
    db.commit()
    assert ricalcolo.controlla_risposte(db, pid) == [
        ((ids["anna"], "xyz"), f"motore ({ids['r']}, 'heuristic', 61.0) ricalcolo ({ids['r']}, 'heuristic', 60.0)")]


def test_controlla_esiti_segnala_le_violazioni(db, db_org_id):
    from app.models import Interlocution
    pid, ids = _progetto(db, db_org_id, {
        "lun": ("@bancaxyz conto bloccato KO", "anna", _g(4), {}),
        "mer": ("@bancaxyz conto ancora bloccato KO", "anna", _g(6), {}),
        "solo": ("@bancaxyz app KO", "bruno", _g(4), {}),
    })
    r = {x.mention_id: x for x in db.query(Interlocution).filter_by(project_id=pid)}    # un ente per post
    assert r[ids["lun"]].outcome == "negativo" and ricalcolo.controlla_esiti(db, pid) == []
    r[ids["lun"]].outcome = "positivo"                       # come se la reiterazione non contasse
    r[ids["solo"]].outcome, r[ids["solo"]].resolution_minutes = "non_determinato", 5.0
    db.commit()
    assert sorted(ricalcolo.controlla_esiti(db, pid)) == sorted([
        ((ids["solo"], "xyz"), "esito «non_determinato» senza risposta"),
        ((ids["solo"], "xyz"), "resolution_minutes senza risposta"),
        ((ids["lun"], "xyz"),
         f"esito «positivo» nonostante la reiterazione sullo stesso argomento {(ids['mer'], 'xyz')}")])
