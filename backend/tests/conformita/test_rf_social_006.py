"""Reiterazioni: stesso utente, stesso ente, entro 7 giorni da ciascun invio. L'argomento non entra
nella regola; a parte si conta quante reiterazioni sono sullo stesso argomento."""
import pytest

from app.reptech.interlocutions import find_reiterations
from tests.conformita.scenari import G, MIN, T0, il

pytestmark = pytest.mark.requisito("RF-SOCIAL-OBB-006")


def test_argomento_diverso_e_comunque_reiterazione():
    casi = [il(1), il(2, quando=T0 + G, argomento="truffe")]
    assert find_reiterations(casi) == {2: 1}
    assert find_reiterations(casi, same_topic=True) == {}


def test_sette_giorni_esatti_dentro_un_minuto_dopo_fuori():
    assert find_reiterations([il(1), il(2, quando=T0 + 7 * G)]) == {2: 1}
    assert find_reiterations([il(1), il(2, quando=T0 + 7 * G + MIN)]) == {}


def test_la_finestra_riparte_da_ciascun_invio():
    casi = [il(1), il(2, quando=T0 + 6 * G), il(3, quando=T0 + 12 * G), il(4, quando=T0 + 30 * G)]
    assert find_reiterations(casi) == {2: 1, 3: 2}          # 3 è a 12 giorni da 1 ma a 6 da 2


def test_altro_utente_o_altro_ente_non_contano():
    casi = [il(1), il(2, quando=T0 + G, ente="abc"), il(3, quando=T0 + G, autore="bruno")]
    assert find_reiterations(casi) == {}


def test_ogni_reiterazione_punta_alla_piu_recente_precedente():
    casi = [il(1), il(2, quando=T0 + G, argomento="truffe"), il(3, quando=T0 + 2 * G)]
    assert find_reiterations(casi) == {2: 1, 3: 2}
    assert find_reiterations(casi, same_topic=True) == {3: 1}   # stesso argomento di 1, non di 2


def test_stesso_argomento_e_sempre_un_sottoinsieme():
    casi = [il(1), il(2, quando=T0 + G, argomento="truffe"), il(3, quando=T0 + 2 * G),
            il(4, quando=T0 + 3 * G, argomento="app")]
    assert set(find_reiterations(casi, same_topic=True)) <= set(find_reiterations(casi))


def test_stesso_istante_o_senza_data_o_senza_autore_non_contano():
    assert find_reiterations([il(1), il(2)]) == {}
    assert find_reiterations([il(1), il(2, quando=None)]) == {}
    assert find_reiterations([il(1, autore=""), il(2, autore="", quando=T0 + G)]) == {}
