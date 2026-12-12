"""Finestre di tempo come parametri del Supervisore: risposta per vicinanza, reiterazione, esito.

Le regole restano quelle di sempre; cambiano solo le durate, per progetto. Senza parametri valgono
7, 7 e 14 giorni. Risultati attesi calcolati a mano (T0 è lunedì 4 maggio 2026, ore 9:00)."""
from datetime import timedelta, timezone

import pytest

from app.reptech.interlocutions import detect_outcomes, find_reiterations, match_responses
from tests.conformita.scenari import G, MIN, T0, ep, il, up

RISP = T0 + timedelta(hours=2)


# --- reiterazione ---------------------------------------------------------------------------------

@pytest.mark.requisito("RF-SOCIAL-OBB-006")
def test_finestra_di_reiterazione_a_tre_giorni_il_quinto_giorno_non_e_reiterazione():
    casi = [il(1), il(2, quando=T0 + 4 * G)]                        # lunedì e venerdì (quinto giorno)
    assert find_reiterations(casi) == {2: 1}                         # predefinito: 7 giorni
    assert find_reiterations(casi, reiteration_window=3 * G) == {}
    assert find_reiterations(casi, same_topic=True, reiteration_window=3 * G) == {}
    cinque_dopo = [il(1), il(2, quando=T0 + 5 * G)]                  # cinque giorni dopo
    assert find_reiterations(cinque_dopo) == {2: 1}
    assert find_reiterations(cinque_dopo, reiteration_window=3 * G) == {}


@pytest.mark.requisito("RF-SOCIAL-OBB-006")
def test_finestra_di_reiterazione_estremo_compreso():
    assert find_reiterations([il(1), il(2, quando=T0 + 3 * G)], reiteration_window=3 * G) == {2: 1}
    assert find_reiterations([il(1), il(2, quando=T0 + 3 * G + MIN)], reiteration_window=3 * G) == {}
    # una finestra più lunga del predefinito riconosce ciò che prima sfuggiva: 10 giorni dopo
    assert find_reiterations([il(1), il(2, quando=T0 + 10 * G)]) == {}
    assert find_reiterations([il(1), il(2, quando=T0 + 10 * G)], reiteration_window=10 * G) == {2: 1}


# --- esito ----------------------------------------------------------------------------------------

def _esito(successivi, **kw):
    return detect_outcomes([il(1, ext="E1")], {1: (10, "metadata")}, [ep(10, ext="R10")], successivi, {}, **kw)[1]


@pytest.mark.requisito("RF-SOCIAL-OBB-008")
def test_finestra_dellesito_a_due_giorni_il_grazie_al_terzo_giorno_non_da_esito():
    grazie = [up(20, padre="R10", quando=RISP + 3 * G)]              # tre giorni dopo la risposta
    assert _esito(grazie)["outcome"] == "positivo"                   # predefinito: 14 giorni
    o = _esito(grazie, resolution_window=2 * G)
    assert (o["outcome"], o["mention_id"], o["at"]) == ("non_determinato", None, None)
    assert o["user_confirmation_at"] is None                         # nemmeno la conferma dell'utente


@pytest.mark.requisito("RF-SOCIAL-OBB-008")
def test_finestra_dellesito_estremo_compreso_e_senza_risposta():
    assert _esito([up(20, padre="R10", quando=RISP + 2 * G)], resolution_window=2 * G)["outcome"] == "positivo"
    assert _esito([up(20, padre="R10", quando=RISP + 2 * G + MIN)], resolution_window=2 * G)["outcome"] == "non_determinato"
    # senza risposta la finestra parte dall'interlocuzione: il «grazie» al terzo giorno non dà esito
    senza = detect_outcomes([il(1)], {}, [], [up(20, quando=T0 + 3 * G)], {}, resolution_window=2 * G)
    assert senza == {}
    assert detect_outcomes([il(1)], {}, [], [up(20, quando=T0 + 3 * G)], {})[1]["outcome"] == "positivo"


# --- risposta -------------------------------------------------------------------------------------

@pytest.mark.requisito("RF-SOCIAL-OBB-004")
def test_finestra_di_risposta_a_un_giorno_la_vicinanza_al_secondo_giorno_non_vale():
    vicina = [ep(10, quando=T0 + 2 * G)]                             # «@anna verifichiamo», due giorni dopo
    assert match_responses([il(1)], vicina) == {1: (10, "heuristic")}          # predefinito: 7 giorni
    assert match_responses([il(1)], vicina, response_window=G) == {}
    assert match_responses([il(1)], [ep(10, quando=T0 + G)], response_window=G) == {1: (10, "heuristic")}
    assert match_responses([il(1)], [ep(10, quando=T0 + G + MIN)], response_window=G) == {}


@pytest.mark.requisito("RF-SOCIAL-OBB-004")
def test_la_risposta_diretta_dichiarata_dalla_fonte_vale_sempre():
    diretta = [ep(10, padre="E1", quando=T0 + 2 * G)]
    assert match_responses([il(1, ext="E1")], diretta, response_window=G) == {1: (10, "metadata")}
    # anche molto oltre la finestra, e anche nello stesso thread con citazione
    assert match_responses([il(1, ext="E1")], [ep(10, padre="E1", quando=T0 + 30 * G)], response_window=G) == \
        {1: (10, "metadata")}
    assert match_responses([il(1, thread="T1")], [ep(10, thread="T1", quando=T0 + 2 * G)], response_window=G) == \
        {1: (10, "metadata")}


# --- su database: la riga dei parametri guida la ricostruzione ----------------------------------------

def _progetto(db, db_org_id, post, parametri=None):
    from app.models import Interlocution
    from app.reptech import params as rp
    from app.reptech.classifier import FakeReptechClassifier, run_classification
    from app.reptech.enrich import run_entities
    from app.reptech.interlocutions import run_interlocutions
    from tests.reptech_helpers import add, make_project, upload

    pid, ds = make_project(db, db_org_id)
    upload(db, pid)
    if parametri:
        rp.save(db, pid, parametri, "Supervisore")
    ids = {k: add(db, pid, ds, testo, author=autore, at=quando.replace(tzinfo=timezone.utc), **campi)
           for k, testo, autore, quando, campi in post}
    run_entities(db, pid)
    run_classification(db, pid, FakeReptechClassifier(
        lambda it: ("negativo", (), True) if "KO" in it.text_masked else ("neutro", (), False)))
    run_interlocutions(db, pid)
    return ids, {x.mention_id: x for x in db.query(Interlocution).filter_by(project_id=pid)}


POST = [("lunedi", "@bancaxyz conto bloccato KO", "anna", T0, {"external_id": "A1"}),
        ("venerdi", "@bancaxyz conto ancora bloccato KO", "anna", T0 + 4 * G, {}),
        ("risposta", "@anna verifichiamo", "bancaxyz", T0 + 5 * G, {}),             # sabato, cita anna
        ("grazie", "@bancaxyz grazie, risolto", "anna", T0 + 8 * G, {})]             # tre giorni dopo la risposta


@pytest.mark.requisito("RF-SOCIAL-OBB-006")
def test_progetto_senza_riga_usa_sette_sette_e_quattordici_giorni(db, db_org_id):
    ids, inter = _progetto(db, db_org_id, POST)
    lun, ven = inter[ids["lunedi"]], inter[ids["venerdi"]]
    assert ven.reiteration_of == lun.id                              # 4 giorni: entro 7
    assert (lun.response_mention_id, lun.match_method) == (ids["risposta"], "heuristic")   # 5 giorni: entro 7
    assert (lun.outcome, ven.outcome) == ("positivo", "positivo")    # 3 giorni dalla risposta: entro 14


@pytest.mark.requisito("RF-SOCIAL-OBB-006")
def test_la_riga_dei_parametri_guida_tutte_e_tre_le_finestre(db, db_org_id):
    ids, inter = _progetto(db, db_org_id, POST, {"reiteration_window_days": 3, "response_window_days": 1,
                                                 "resolution_window_days": 2})
    lun, ven = inter[ids["lunedi"]], inter[ids["venerdi"]]
    assert ven.reiteration_of is None                                # 4 giorni: oltre 3
    assert (lun.response_mention_id, lun.match_method) == (None, "none")         # 5 giorni: oltre 1
    assert (ven.response_mention_id, ven.match_method) == (ids["risposta"], "heuristic")   # 1 giorno esatto
    assert ven.outcome == "non_determinato"                          # «grazie» 3 giorni dopo la risposta: oltre 2
    # il lunedì è senza risposta: la finestra dell'esito parte dall'interlocuzione, due giorni → nessun esito
    assert lun.outcome is None
