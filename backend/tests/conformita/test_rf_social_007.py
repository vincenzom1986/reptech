"""Riconoscimento del trasferimento dell'interlocuzione su un canale privato."""
import pytest

from app.reptech.core.outcome import is_private_handoff
from app.reptech.interlocutions import detect_outcomes
from tests.conformita.scenari import ep, il

pytestmark = pytest.mark.requisito("RF-SOCIAL-OBB-007")


@pytest.mark.parametrize("testo", [
    "@anna ci scriva in DM", "@anna le abbiamo scritto in privato", "@anna ci mandi un messaggio privato",
    "@anna scriva una e-mail a assistenza@bancaxyz.example", "@anna chiami il numero verde 800 000 000",
])
def test_formule_di_trasferimento_riconosciute(testo):
    assert is_private_handoff(testo)


@pytest.mark.parametrize("testo", [
    "@anna verifichiamo e le rispondiamo qui", "@anna ci dispiace per il disagio", "", None,
])
def test_risposte_pubbliche_non_sono_trasferimenti(testo):
    assert not is_private_handoff(testo)


def test_trasferimento_senza_seguito_pubblico_da_esito_in_privato():
    o = detect_outcomes([il(1, ext="E1")], {1: (10, "metadata")}, [ep(10, testo="@anna ci scriva in DM")], [], {})
    assert o[1]["outcome"] == "in_privato" and o[1]["private_handoff"] is True


def test_la_colonna_conta_interlocuzioni_non_risposte():
    # una risposta dell'ente può valere per più interlocuzioni: l'indicatore conta le interlocuzioni
    from app.reptech.indicators import SOCIAL_COLUMNS
    descrizione = dict(SOCIAL_COLUMNS)["passate_in_privato"]
    assert descrizione.startswith("Interlocuzioni") and "Risposte che" not in descrizione
