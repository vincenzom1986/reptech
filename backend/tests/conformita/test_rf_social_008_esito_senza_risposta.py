"""Esito positivo senza risposta dell'ente, dato da un post dell'ente (decisione Q17).

Senza risposta abbinata l'esito si cerca nella finestra dell'esito dall'interlocuzione; un post
dell'ente collegato (che cita l'utente sulla stessa fonte, sta nello stesso thread o risponde a un
post collegato dell'utente) può dare l'esito positivo. La regola non cambia: si aggiunge la
spiegazione, ricavata dai dati già salvati (nessuna risposta, esito positivo, contenuto dell'esito
pubblicato da un account dell'ente), nel lettore dei contenuti e nel file degli indicatori.
Un esito positivo senza risposta dato da un post dell'utente non ha questa spiegazione.
Risultati attesi calcolati a mano (lunedì è il 4 maggio 2026)."""
from datetime import datetime, timezone
from io import BytesIO
from types import SimpleNamespace

import pytest
from sqlalchemy.orm import sessionmaker

from app.reptech import analytics as ra

pytestmark = pytest.mark.requisito("RF-SOCIAL-OBB-008")
U = timezone.utc
OLTRE = "Esito positivo senza risposta: risoluzione dichiarata dall'ente il 12/05/2026, oltre la finestra di risposta"
ENTRO = ("Esito positivo senza risposta: risoluzione dichiarata dall'ente il 04/05/2026, in un post collegato "
         "all'interlocuzione ma non abbinato come risposta")


def _g(giorno, ora=9):
    return datetime(2026, 5, giorno, ora, tzinfo=U)


def _il(esito="positivo", risposta=None, esito_il=datetime(2026, 5, 12, 9), aperta=datetime(2026, 5, 4, 9),
        contenuto=99):
    return SimpleNamespace(response_mention_id=risposta, outcome=esito, outcome_at=esito_il, opened_at=aperta,
                           outcome_mention_id=contenuto)


def test_regola_della_spiegazione_sulle_righe_della_tabella():
    # senza risposta, positivo, contenuto dell'ente oltre la finestra di risposta (8 giorni > 7)
    assert ra.positive_without_response_by_entity(_il(), "ente")
    assert ra.outcome_note(_il(), "ente", 7) == OLTRE
    # stesso caso con una finestra di risposta di 10 giorni: l'ente è entro la finestra
    assert ra.outcome_note(_il(), "ente", 10) == ENTRO.replace("04/05/2026", "12/05/2026")
    # esattamente alla fine della finestra: non è «oltre»
    assert ra.outcome_note(_il(esito_il=datetime(2026, 5, 11, 9)), "ente", 7) == \
        ENTRO.replace("04/05/2026", "11/05/2026")
    # contenuto dell'utente, con risposta, esito non positivo o senza contenuto: nessuna spiegazione
    for il, ruolo in ((_il(), "utente"), (_il(risposta=10), "ente"), (_il(esito="negativo"), "ente"),
                      (_il(contenuto=None), None), (_il(esito_il=None), "ente")):
        assert ra.outcome_note(il, ruolo, 7) is None
    assert not ra.positive_without_response_by_entity(_il(), "utente")
    assert not ra.positive_without_response_by_entity(_il(risposta=10), "ente")


@pytest.fixture
def progetto(client, db_engine):
    """anna: nessuna risposta, l'ente la cita dopo 8 giorni dichiarando la risoluzione (oltre la finestra
    di risposta); carla: l'ente scrive nel suo thread senza citarla, 3 ore dopo, dichiarando la
    risoluzione; bruno: nessuna risposta, ringrazia lui il giorno dopo."""
    from app.models import Dataset
    from app.reptech.classifier import FakeReptechClassifier, run_classification
    from app.reptech.enrich import run_entities
    from app.reptech.interlocutions import run_interlocutions
    from tests.reptech_helpers import add, upload
    pid = client.post("/projects", json={"name": "RT", "kind": "reptech"}).json()["id"]
    with sessionmaker(bind=db_engine)() as db:
        ds = Dataset(project_id=pid, filename="s.csv")
        db.add(ds)
        db.commit()
        upload(db, pid)
        ids = {
            "anna": add(db, pid, ds.id, "@bancaxyz conto bloccato KO", author="anna", at=_g(4), external_id="A1"),
            "ente_anna": add(db, pid, ds.id, "@anna il problema è stato risolto", author="bancaxyz", at=_g(12)),
            "carla": add(db, pid, ds.id, "@bancaxyz bonifico KO", author="carla", at=_g(4), thread_id="T9"),
            "ente_carla": add(db, pid, ds.id, "problema risolto per tutti", author="bancaxyz", at=_g(4, 12),
                              thread_id="T9"),
            "bruno": add(db, pid, ds.id, "@bancaxyz app KO", author="bruno", at=_g(5)),
            "grazie_bruno": add(db, pid, ds.id, "@bancaxyz grazie, risolto", author="bruno", at=_g(6)),
        }
        run_entities(db, pid)
        run_classification(db, pid, FakeReptechClassifier(
            lambda it: ("negativo", (), True) if "KO" in it.text_masked else ("neutro", (), False)))
        run_interlocutions(db, pid)
    return pid, ids


def test_tabella_del_motore(progetto, db):
    from app.models import Interlocution
    pid, ids = progetto
    tab = {i.mention_id: i for i in db.query(Interlocution).filter_by(project_id=pid)}
    assert set(tab) == {ids["anna"], ids["carla"], ids["bruno"]}
    for chi, contenuto in (("anna", "ente_anna"), ("carla", "ente_carla"), ("bruno", "grazie_bruno")):
        assert (tab[ids[chi]].response_mention_id, tab[ids[chi]].outcome, tab[ids[chi]].outcome_mention_id) == \
            (None, "positivo", ids[contenuto])


def test_lettore_dei_contenuti(progetto, client):
    pid, ids = progetto
    righe = {m["id"]: m["interlocution"]
             for m in client.get(f"/projects/{pid}/reptech/mentions", params={"kind": "interlocutions"}).json()}
    anna, carla, bruno = righe[ids["anna"]], righe[ids["carla"]], righe[ids["bruno"]]
    assert (anna["outcome_by"], anna["outcome_at"], anna["outcome_note"]) == ("ente", "2026-05-12T09:00:00", OLTRE)
    assert (carla["outcome_by"], carla["outcome_note"]) == ("ente", ENTRO)
    # esito dato dal post dell'utente: nessuna «risoluzione dichiarata dall'ente»
    assert (bruno["outcome_by"], bruno["outcome_note"]) == ("utente", None)
    assert anna["response_text"] is None and anna["outcome_text"] == "@anna il problema è stato risolto"


def test_file_degli_indicatori(progetto, db):
    from openpyxl import load_workbook

    from app.reptech import indicators as ind
    pid, _ = progetto
    cols, righe, info = ind.build(db, pid, "social", "2026-05")
    assert "post dell'ente" in dict(cols)["esito_positivo"]
    nota = info["esito_positivo_senza_risposta"]
    assert nota.startswith("2 interlocuzioni del mese")
    assert "risoluzione dichiarata dall'ente" in nota and "oltre la finestra di risposta" in nota
    foglio = load_workbook(BytesIO(ind.to_xlsx(cols, righe, info)))["Informazioni"]
    assert dict((r[0].value, r[1].value) for r in foglio.iter_rows())["esito_positivo_senza_risposta"] == nota
    # mese senza interlocuzioni: la spiegazione resta, con zero
    assert ind.build(db, pid, "social", "2026-06")[2]["esito_positivo_senza_risposta"].startswith("0 interlocuzioni")


def test_conteggio_per_ruolo_dellautore(progetto, db):
    from app.models import Interlocution
    pid, ids = progetto
    ils = db.query(Interlocution).filter_by(project_id=pid).all()
    ruoli = ra.outcome_roles(db, pid, ils)
    assert ruoli == {ids["ente_anna"]: "ente", ids["ente_carla"]: "ente", ids["grazie_bruno"]: "utente"}
    assert sum(ra.positive_without_response_by_entity(i, ruoli.get(i.outcome_mention_id)) for i in ils) == 2
