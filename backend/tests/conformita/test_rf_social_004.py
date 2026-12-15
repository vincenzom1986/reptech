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


# --- prima risposta = la prima in ordine di tempo tra i candidati validi (decisione Q16) ---

def test_la_citazione_piu_vicina_precede_la_risposta_diretta_successiva():
    # citazione per vicinanza a +2h, risposta diretta dichiarata dalla fonte a +5h: vale la prima nel tempo
    risposte = [ep(10, quando=T0 + 2 * H), ep(11, padre="E1", quando=T0 + 5 * H, cita=())]
    assert match_responses([il(1, ext="E1")], risposte) == {1: (10, "heuristic")}
    assert match_responses([il(1, ext="E1")], risposte[::-1]) == {1: (10, "heuristic")}


def test_il_legame_dichiarato_vale_a_qualunque_distanza_senza_candidati_per_vicinanza():
    assert match_responses([il(1, ext="E1")], [ep(11, padre="E1", quando=T0 + 10 * G, cita=())]) == \
        {1: (11, "metadata")}


def test_la_vicinanza_fuori_finestra_non_e_candidata_e_vale_il_legame_dichiarato_successivo():
    # citazione a +8 giorni (fuori dalla finestra di 7), risposta diretta a +9 giorni: vale la diretta
    risposte = [ep(10, quando=T0 + 8 * G), ep(11, padre="E1", quando=T0 + 9 * G, cita=())]
    assert match_responses([il(1, ext="E1")], risposte) == {1: (11, "metadata")}


def test_a_parita_di_istante_prevale_il_legame_dichiarato_poi_lid_piu_basso():
    stesso = T0 + 3 * H
    # vicinanza (id più basso) e legame dichiarato nello stesso istante: il legame dichiarato
    assert match_responses([il(1, ext="E1")], [ep(10, quando=stesso), ep(11, padre="E1", quando=stesso)]) == \
        {1: (11, "metadata")}
    assert match_responses([il(1, ext="E1")], [ep(11, padre="E1", quando=stesso), ep(10, quando=stesso)]) == \
        {1: (11, "metadata")}
    # stesso metodo e stesso istante: l'id più basso
    assert match_responses([il(1)], [ep(12, quando=stesso), ep(10, quando=stesso)]) == {1: (10, "heuristic")}
    assert match_responses([il(1, ext="E1")], [ep(12, padre="E1", quando=stesso), ep(11, padre="E1", quando=stesso)]) == \
        {1: (11, "metadata")}


def test_prima_risposta_in_ordine_di_tempo_dalla_tabella_al_file_degli_indicatori(db, db_org_id):
    """Dall'arricchimento al foglio Excel: anna scrive lunedì alle 9; l'ente la cita alle 11 e le
    risponde in modo diretto alle 14. La prima risposta è quella delle 11, per vicinanza, dopo 2 ore."""
    from datetime import datetime, timezone
    from io import BytesIO

    from openpyxl import load_workbook

    from app.models import Interlocution
    from app.reptech import indicators as ind
    from app.reptech.classifier import FakeReptechClassifier, run_classification
    from app.reptech.enrich import run_entities
    from app.reptech.interlocutions import run_interlocutions
    from tests.conformita import ricalcolo
    from tests.reptech_helpers import add, make_project, upload

    def ore(h):
        return datetime(2026, 5, 4, h, tzinfo=timezone.utc)

    pid, ds = make_project(db, db_org_id)
    upload(db, pid)
    anna = add(db, pid, ds, "@bancaxyz conto bloccato KO", author="anna", at=ore(9), external_id="E1")
    citazione = add(db, pid, ds, "@anna verifichiamo", author="bancaxyz", at=ore(11))
    add(db, pid, ds, "ci scriva in privato", author="bancaxyz", at=ore(14), parent_external_id="E1")
    run_entities(db, pid)
    run_classification(db, pid, FakeReptechClassifier(
        lambda it: ("negativo", (), True) if "KO" in it.text_masked else ("neutro", (), False)))
    run_interlocutions(db, pid)
    riga = db.query(Interlocution).filter_by(project_id=pid, mention_id=anna).one()
    assert (riga.response_mention_id, riga.match_method, riga.response_minutes) == (citazione, "heuristic", 120.0)
    assert ricalcolo.controlla_risposte(db, pid) == []
    cols, righe, info = ind.build(db, pid, "social", "2026-05")
    sistema = next(r for r in righe if r["ente"] == ind.SYSTEM_KEY)
    assert (sistema["tempo_medio_prima_risposta_min"], sistema["tempo_medio_prima_risposta_tutte_min"]) == (120.0, 120.0)
    foglio = load_workbook(BytesIO(ind.to_xlsx(cols, righe, info)))["Indicatori"]
    intestazione = [c.value for c in foglio[1]]
    excel = next(dict(zip(intestazione, (c.value for c in r))) for r in foglio.iter_rows(min_row=2)
                 if r[0].value == ind.SYSTEM_KEY)
    assert excel["tempo_medio_prima_risposta_tutte_min"] == 120.0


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
