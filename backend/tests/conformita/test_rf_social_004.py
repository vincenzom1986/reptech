"""Ricostruzione della coppia domanda/risposta: al più una prima risposta per interlocuzione."""
from datetime import timedelta

import pytest

from app.reptech.interlocutions import match_responses
from tests.conformita.scenari import G, MIN, T0, ep, il

pytestmark = pytest.mark.requisito("RF-SOCIAL-OBB-004")
H = timedelta(hours=1)


def test_una_risposta_vale_per_le_interlocuzioni_precedenti_dello_stesso_utente():
    # RF-SOCIAL-OBB-015: il post dell'ente non è riservato a una sola interlocuzione
    casi = [il(1), il(2, quando=T0 + 3 * H)]
    assert match_responses(casi, [ep(10, quando=T0 + 4 * H)]) == {1: (10, "heuristic"), 2: (10, "heuristic")}


def test_due_risposte_alla_stessa_interlocuzione_vale_la_prima():
    assert match_responses([il(1)], [ep(10, quando=T0 + 5 * H), ep(11, quando=T0 + H)]) == {1: (11, "heuristic")}


def test_il_legame_dichiarato_dalla_fonte_prevale_sulla_vicinanza():
    risposte = [ep(10, quando=T0 + H), ep(11, padre="E1", quando=T0 + 5 * H, cita=())]
    assert match_responses([il(1, ext="E1")], risposte) == {1: (11, "metadata")}


def test_risposta_precedente_al_post_o_di_altro_ente_non_vale():
    assert match_responses([il(1)], [ep(10, quando=T0 - MIN)]) == {}
    assert match_responses([il(1)], [ep(10, ente="abc")]) == {}


def test_senza_legame_dichiarato_servono_stesso_canale_citazione_e_sette_giorni():
    assert match_responses([il(1)], [ep(10, quando=T0 + 7 * G)]) == {1: (10, "heuristic")}
    assert match_responses([il(1)], [ep(10, quando=T0 + 7 * G + MIN)]) == {}
    assert match_responses([il(1)], [ep(10, canale="Facebook")]) == {}
    assert match_responses([il(1)], [ep(10, cita=("bruno",))]) == {}


def test_risultato_indipendente_dallordine_dei_dati():
    casi = [il(1), il(2, quando=T0 + 3 * H)]
    risposte = [ep(10, quando=T0 + 4 * H), ep(11, quando=T0 + H)]
    atteso = {1: (11, "heuristic"), 2: (10, "heuristic")}
    assert match_responses(casi, risposte) == atteso
    assert match_responses(casi[::-1], risposte[::-1]) == atteso


# --- l'utente è fonte + account: la citazione vale solo sulla fonte dell'interlocuzione ---

def test_stesso_thread_e_citazione_valgono_solo_sulla_stessa_fonte():
    caso = [il(1, thread="T1")]
    # stessa fonte: collegamento dichiarato, vale anche oltre i sette giorni
    assert match_responses(caso, [ep(10, thread="T1", quando=T0 + 8 * G)]) == {1: (10, "metadata")}
    assert match_responses(caso, [ep(10, thread="T1", canale=" twitter", quando=T0 + 8 * G)]) == {1: (10, "metadata")}
    # altra fonte: «@anna» lì è un altro utente, e lo stesso identificativo di thread non basta
    assert match_responses(caso, [ep(10, thread="T1", canale="Facebook", quando=T0 + H)]) == {}


def test_la_risposta_diretta_dichiarata_dalla_fonte_non_dipende_dalla_citazione():
    assert match_responses([il(1, ext="E1")], [ep(10, padre="E1", cita=())]) == {1: (10, "metadata")}
