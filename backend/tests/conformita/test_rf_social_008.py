"""Intento risolutivo dell'ente e soddisfazione dell'utente dopo la risposta."""
from datetime import timedelta

import pytest

from app.reptech.core.outcome import entity_signal, user_signal
from app.reptech.interlocutions import detect_outcomes
from tests.conformita.scenari import G, MIN, T0, ep, il, up

pytestmark = pytest.mark.requisito("RF-SOCIAL-OBB-008")
RISP = T0 + timedelta(hours=2)


def _esito(successivi, risposte=None, reiterazioni=None):
    return detect_outcomes([il(1, ext="E1")], {1: (10, "metadata")},
                           risposte or [ep(10, ext="R10")], successivi, reiterazioni or {})[1]


def test_soddisfazione_dichiarata_dallutente():
    assert user_signal("grazie mille, tutto risolto", None) == "positivo"
    assert _esito([up(20, padre="R10")])["outcome"] == "positivo"


def test_la_negazione_prevale_sulla_parola_di_risoluzione():
    assert user_signal("non è stato risolto niente", "neutro") == "negativo"
    assert _esito([up(20, testo="ancora nulla, non è risolto", padre="R10")])["outcome"] == "negativo"


def test_conferma_dellente_vale_le_scuse_no():
    assert entity_signal("@anna siamo lieti che sia tutto risolto") == "positivo"
    assert entity_signal("@anna grazie per la segnalazione, ci scusiamo") is None


def test_vale_il_primo_segnale_decisivo_dopo_la_risposta():
    seguiti = [up(20, testo="ok", quando=RISP + timedelta(hours=1)),
               up(21, testo="ancora nulla", quando=RISP + timedelta(hours=2)),
               up(22, quando=RISP + timedelta(hours=3))]
    assert _esito(seguiti)["mention_id"] == 21


def test_finestra_di_quattordici_giorni_dalla_risposta():
    assert _esito([up(20, quando=RISP + 14 * G)])["outcome"] == "positivo"
    assert _esito([up(20, quando=RISP + 14 * G + MIN)])["outcome"] == "non_determinato"
    assert _esito([up(20, quando=RISP - MIN)])["outcome"] == "non_determinato"      # prima della risposta


def test_riapertura_sullo_stesso_argomento_e_negativa():
    assert _esito([up(20, testo="conto", giudizio="neutro")], reiterazioni={20: 1})["outcome"] == "negativo"


def test_grazie_dello_stesso_nome_su_unaltra_fonte_non_da_esito():
    # l'utente è fonte + account: «anna» su Facebook non è «anna» di Twitter, nemmeno se il suo post
    # porta lo stesso identificativo di padre o di thread (gli identificativi valgono dentro la fonte)
    assert _esito([up(20, canale="Facebook")])["outcome"] == "non_determinato"
    assert _esito([up(20, canale="Facebook", padre="R10")])["outcome"] == "non_determinato"
    o = detect_outcomes([il(1, ext="E1", thread="T1")], {1: (10, "metadata")}, [ep(10, ext="R10")],
                        [up(20, canale="Facebook", thread="T1")], {})
    assert o[1]["outcome"] == "non_determinato"
    # sulla stessa fonte lo stesso post chiude in positivo
    assert _esito([up(20, canale="twitter", padre="R10")])["outcome"] == "positivo"


def test_senza_risposta_non_ce_esito():
    assert detect_outcomes([il(1)], {}, [ep(10)], [up(20)], {}) == {}


_LAMENTELA = dict(testo="conto ancora bloccato, vergogna", giudizio="negativo")


def _esito_altro_argomento(successivi, **kw):
    return detect_outcomes([il(1, ext="E1")], {1: (10, "metadata")}, [ep(10, ext="R10")], successivi, {}, **kw)[1]


def test_interlocuzione_su_altro_argomento_non_e_un_segnale_di_esito():
    assert _esito_altro_argomento([up(20, **_LAMENTELA)], off_topic={20})["outcome"] == "non_determinato"


def test_altro_argomento_ma_in_risposta_diretta_si_valuta_normalmente():
    assert _esito_altro_argomento([up(20, padre="R10", **_LAMENTELA)], off_topic={20})["outcome"] == "negativo"


def test_senza_altro_argomento_il_post_negativo_verso_lente_resta_negativo():
    assert _esito_altro_argomento([up(20, **_LAMENTELA)])["outcome"] == "negativo"
