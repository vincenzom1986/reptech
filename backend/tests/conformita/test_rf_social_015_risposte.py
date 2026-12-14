"""Una risposta dell'ente vale per più interlocuzioni: di utenti diversi tutti citati nel post e
dello stesso utente per le sue interlocuzioni precedenti che ricadono nei criteri. Ogni
interlocuzione ha al più una prima risposta, la più vicina; il tempo si misura da ciascuna.
Risultati attesi calcolati a mano (T0 è lunedì 4 maggio 2026, ore 9:00)."""
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy.orm import sessionmaker

from app.reptech import analytics as ra
from app.reptech import indicators as ind
from app.reptech.interlocutions import match_responses
from tests.conformita import ricalcolo
from tests.conformita.scenari import G, MIN, T0, ep, il, interloc, per_coppia, riga

pytestmark = pytest.mark.requisito("RF-SOCIAL-OBB-015")
H = timedelta(hours=1)


def test_lunedi_e_mercoledi_risposta_giovedi_vale_per_entrambe():
    casi = [il(1), il(2, quando=T0 + 2 * G)]                       # anna, lunedì e mercoledì
    giovedi = [ep(10, quando=T0 + 3 * G)]                          # «@anna verifichiamo»
    assert match_responses(casi, giovedi) == {1: (10, "heuristic"), 2: (10, "heuristic")}


def test_risposta_che_cita_due_utenti_vale_per_entrambi():
    casi = [il(1, autore="anna"), il(2, autore="bruno", quando=T0 + H)]
    risposta = [ep(10, quando=T0 + 2 * H, cita=("anna", "bruno"), testo="@anna @bruno verifichiamo")]
    assert match_responses(casi, risposta) == {1: (10, "heuristic"), 2: (10, "heuristic")}
    # chi non è citato resta senza risposta
    assert match_responses(casi + [il(3, autore="carla")], risposta) == {1: (10, "heuristic"), 2: (10, "heuristic")}


def test_interlocuzione_fuori_finestra_resta_senza_risposta():
    casi = [il(1), il(2, quando=T0 + 5 * G)]
    # 8 giorni dalla prima (fuori), 3 dalla seconda (dentro): la finestra si misura da ciascuna
    assert match_responses(casi, [ep(10, quando=T0 + 8 * G)]) == {2: (10, "heuristic")}
    # esattamente 7 giorni dalla prima: dentro; un minuto dopo: fuori
    assert match_responses(casi, [ep(10, quando=T0 + 7 * G)]) == {1: (10, "heuristic"), 2: (10, "heuristic")}
    assert match_responses(casi, [ep(10, quando=T0 + 7 * G + MIN)]) == {2: (10, "heuristic")}


def test_ogni_interlocuzione_ha_una_sola_prima_risposta_la_piu_vicina():
    casi = [il(1), il(2, quando=T0 + 2 * G)]
    risposte = [ep(10, quando=T0 + 3 * G), ep(11, quando=T0 + G), ep(12, quando=T0 + 4 * G)]
    # lunedì → martedì (11); mercoledì → giovedì (10): il post di martedì la precede e non vale, quello di
    # venerdì (12) è più lontano
    assert match_responses(casi, risposte) == {1: (11, "heuristic"), 2: (10, "heuristic")}
    assert match_responses(casi[::-1], risposte[::-1]) == {1: (11, "heuristic"), 2: (10, "heuristic")}


def test_post_dellente_precedente_allinterlocuzione_non_e_mai_una_risposta():
    casi = [il(1), il(2, quando=T0 + 2 * G)]
    assert match_responses(casi, [ep(10, quando=T0 + G)]) == {1: (10, "heuristic")}     # martedì: solo il lunedì
    assert match_responses(casi, [ep(10, quando=T0 + 2 * G)]) == {1: (10, "heuristic")}  # stesso istante: non segue


def test_lo_stesso_post_vale_per_legame_dichiarato_e_per_vicinanza_e_vale_il_primo_nel_tempo():
    casi = [il(1, ext="E1"), il(2, quando=T0 + H)]
    diretta = ep(11, padre="E1", quando=T0 + 5 * H)                # risposta diretta al primo post, cita @anna
    # per la prima vale il legame dichiarato; per la seconda lo stesso post vale per vicinanza
    assert match_responses(casi, [diretta]) == {1: (11, "metadata"), 2: (11, "heuristic")}
    # una citazione più vicina è la prima risposta di entrambe (decisione Q16: la prima nel tempo)
    vicina = ep(10, quando=T0 + 2 * H)
    assert match_responses(casi, [vicina, diretta]) == {1: (10, "heuristic"), 2: (10, "heuristic")}


def test_altra_fonte_altro_ente_o_utente_non_citato_restano_senza_risposta():
    risposta = [ep(10, quando=T0 + 3 * G)]
    casi = [il(1), il(2, canale="Facebook"), il(3, ente="abc"), il(4, autore="bruno")]
    assert match_responses(casi, risposta) == {1: (10, "heuristic")}


# --- indicatori: il post dell'ente si conta una volta, le interlocuzioni ciascuna per sé ---

def _caso_una_risposta_due_privati():
    """Due utenti privati aprono un'interlocuzione; un solo post dell'ente (5) risponde a entrambi,
    dopo 60 e dopo 30 minuti. Il post 6 è una comunicazione generale."""
    righe = [riga(1, privato=True, interlocuzione=True, autore="anna"),
             riga(2, privato=True, interlocuzione=True, autore="bruno"),
             riga(5, ruolo="ente"), riga(6, ruolo="ente")]
    inter = per_coppia(interloc(1, risposta=5, minuti=60.0, metodo="heuristic"),
                       interloc(2, risposta=5, minuti=30.0, metodo="heuristic"))
    return righe, inter


def test_post_dellente_in_risposta_a_due_privati_conta_una_volta():
    s = ra.social(*_caso_una_risposta_due_privati())
    e, i = s["entity_posts"], s["interlocutions"]
    assert (e["total"], e["replies_to_private"], e["to_users"], e["to_users_pct"]) == (2, 1, 1, 50.0)
    # le interlocuzioni con risposta sono due, ciascuna col suo tempo: (60 + 30) / 2
    assert (i["answered"], i["answered_pct"], i["explicit_answered"]) == (2, 100.0, 2)
    assert i["avg_first_response_minutes"] == 45.0 and i["avg_first_response_minutes_all"] == 45.0
    assert i["response_methods"] == {"heuristic": 2}
    assert i["outcomes"]["non_determinato"] == 2                    # esito per interlocuzione, non per post


def test_riga_del_file_con_una_risposta_per_due_interlocuzioni():
    r = ind.social_row(*_caso_una_risposta_due_privati(), "xyz", {}, {})
    assert (r["post_ente"], r["post_ente_risposte_privati"], r["post_ente_verso_utenti"]) == (2, 1, 1)
    assert (r["interlocuzioni_con_risposta"], r["esplicite_con_risposta"]) == (2, 2)
    assert r["tempo_medio_prima_risposta_tutte_min"] == 45.0


# --- catena su database: tabella, indicatori, lettore dei contenuti, secondo calcolo ---

@pytest.fixture
def scambio(client, db_engine):
    """anna scrive il 29 aprile, lunedì 4 e mercoledì 6 maggio; bruno mercoledì 6 alle 12.
    L'ente risponde una volta sola, giovedì 7 alle 9, citando entrambi."""
    from app.models import Dataset
    from app.reptech.classifier import FakeReptechClassifier, run_classification
    from app.reptech.enrich import run_entities
    from app.reptech.interlocutions import run_interlocutions
    from tests.reptech_helpers import TEMATICO, add, upload

    U = timezone.utc
    pid = client.post("/projects", json={"name": "RT", "kind": "reptech"}).json()["id"]
    with sessionmaker(bind=db_engine)() as db:
        ds = Dataset(project_id=pid, filename="s.csv")
        db.add(ds)
        db.commit()
        upload(db, pid)
        upload(db, pid, TEMATICO, kind="tematico")
        A = lambda testo, autore, quando: add(db, pid, ds.id, testo, author=autore, at=quando)  # noqa: E731
        ids = {"vecchia": A("@bancaxyz conto bloccato KO", "anna", datetime(2026, 4, 29, 9, tzinfo=U)),
               "lunedi": A("@bancaxyz conto bloccato KO da giorni", "anna", datetime(2026, 5, 4, 9, tzinfo=U)),
               "mercoledi": A("@bancaxyz conto ancora bloccato KO", "anna", datetime(2026, 5, 6, 9, tzinfo=U)),
               "bruno": A("@bancaxyz conto bloccato KO anche a me", "bruno", datetime(2026, 5, 6, 12, tzinfo=U)),
               "risposta": A("@anna @bruno verifichiamo subito", "bancaxyz", datetime(2026, 5, 7, 9, tzinfo=U))}
        run_entities(db, pid)
        run_classification(db, pid, FakeReptechClassifier(
            lambda it: ("negativo", (), True) if "KO" in it.text_masked else ("neutro", (), False)))
        assert run_interlocutions(db, pid) == 4
    return pid, ids


def test_catena_su_database_stessa_risposta_tempi_misurati_da_ciascuna(scambio, db):
    from app.models import Interlocution
    pid, ids = scambio
    r = {x.mention_id: x for x in db.query(Interlocution).filter_by(project_id=pid)}
    # 8 giorni prima della risposta: fuori finestra
    assert (r[ids["vecchia"]].response_mention_id, r[ids["vecchia"]].match_method) == (None, "none")
    assert r[ids["vecchia"]].response_minutes is None
    # lunedì → giovedì: 3 giorni; mercoledì → giovedì: 1 giorno; bruno, mercoledì alle 12 → 21 ore
    for chi, minuti in (("lunedi", 4320.0), ("mercoledi", 1440.0), ("bruno", 1260.0)):
        x = r[ids[chi]]
        assert (x.response_mention_id, x.match_method, x.response_minutes) == (ids["risposta"], "heuristic", minuti)
        assert x.response_at.replace(tzinfo=None) == datetime(2026, 5, 7, 9)
    assert ricalcolo.controlla_risposte(db, pid) == []


def test_catena_su_database_il_post_dellente_non_raddoppia_negli_indicatori(scambio, db):
    pid, _ = scambio
    _, righe, _ = ind.build(db, pid, "social", "2026-05")
    for chiave in ("xyz", ind.SYSTEM_KEY):
        x = next(y for y in righe if y["ente"] == chiave)
        assert (x["post_ente"], x["post_ente_risposte_privati"], x["post_ente_verso_utenti"]) == (1, 1, 1)
        assert (x["interlocuzioni"], x["interlocuzioni_con_risposta"]) == (3, 3)      # la quarta è di aprile
        assert x["tempo_medio_prima_risposta_tutte_min"] == 2340.0                    # (4320 + 1440 + 1260) / 3
        atteso = ricalcolo.social(db, pid, "2026-05", None if chiave == ind.SYSTEM_KEY else chiave)
        assert {k: x[k] for k in atteso} == atteso


def test_lettore_dei_contenuti_mostra_la_stessa_risposta_su_ogni_interlocuzione(scambio, client):
    pid, ids = scambio
    voci = client.get(f"/projects/{pid}/reptech/mentions", params={"kind": "interlocutions"}).json()
    per_id = {v["id"]: v["interlocution"] for v in voci}
    assert len(per_id) == 4
    for chi, minuti in (("lunedi", 4320.0), ("mercoledi", 1440.0), ("bruno", 1260.0)):
        assert per_id[ids[chi]]["response_text"] == "@anna @bruno verifichiamo subito"
        assert per_id[ids[chi]]["response_minutes"] == minuti
    assert per_id[ids["vecchia"]]["response_text"] is None
    # il post dell'ente compare una volta sola tra i post dell'ente
    ente = client.get(f"/projects/{pid}/reptech/mentions", params={"kind": "entity_posts"}).json()
    assert [v["id"] for v in ente] == [ids["risposta"]]
