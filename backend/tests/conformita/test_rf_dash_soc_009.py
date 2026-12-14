"""Quota di esplicite con risposta e quota di esiti positivi sulle interlocuzioni con risposta."""
import pytest

from app.reptech import analytics as ra
from tests.conformita.scenari import interloc, per_coppia, riga

pytestmark = pytest.mark.requisito("RF-WEB-DASH-SOC-OBB-009")


def _caso():
    righe = [riga(n, interlocuzione=True) for n in (1, 2, 3, 4)] + \
            [riga(5, menzione="implicit", interlocuzione=True)]
    inter = per_coppia(interloc(1, risposta=11, minuti=60.0, esito="positivo", minuti_risoluzione=120.0),
                       interloc(2, risposta=12, minuti=180.0, esito="negativo"),
                       interloc(3, risposta=13, minuti=30.0, esito="in_privato", privato=True),
                       interloc(4),
                       interloc(5, risposta=15, minuti=600.0, esito="positivo", minuti_risoluzione=480.0))
    return righe, inter


def test_quota_di_esplicite_con_risposta_e_tempo_medio():
    i = ra.social(*_caso())["interlocutions"]
    assert (i["explicit"], i["explicit_answered"], i["explicit_answered_pct"]) == (4, 3, 75.0)
    assert i["avg_first_response_minutes"] == 90.0               # (60 + 180 + 30) / 3, sole esplicite


def test_quota_di_esito_positivo_sulle_interlocuzioni_con_risposta():
    i = ra.social(*_caso())["interlocutions"]
    assert (i["answered"], i["resolved"], i["resolved_pct"]) == (4, 2, 50.0)
    assert i["avg_resolution_minutes"] == 300.0                  # (120 + 480) / 2
    assert i["outcomes"] == {"positivo": 2, "negativo": 1, "in_privato": 1, "non_determinato": 0}


def test_nessuna_interlocuzione_nessuna_divisione_per_zero():
    i = ra.social([], {})["interlocutions"]
    assert (i["explicit_answered_pct"], i["resolved_pct"], i["avg_first_response_minutes"]) == (None, None, None)


# --- esiti delle interlocuzioni senza risposta: le quote della dashboard non cambiano ---

def _caso_con_esiti_senza_risposta():
    """Il caso sopra più tre interlocuzioni senza risposta: una con esito positivo, una con esito
    negativo, una senza esito (la 4 era già senza risposta e senza esito)."""
    righe, inter = _caso()
    righe += [riga(6, interlocuzione=True), riga(7, menzione="implicit", interlocuzione=True),
              riga(8, interlocuzione=True)]
    inter.update(per_coppia(interloc(6, esito="positivo"), interloc(7, esito="negativo"), interloc(8)))
    return righe, inter


def test_gli_esiti_senza_risposta_non_entrano_nelle_quote_della_dashboard():
    i = ra.social(*_caso_con_esiti_senza_risposta())["interlocutions"]
    assert i["total"] == 8
    # identico al caso senza le tre nuove: 2 positivi su 4 con risposta, (120 + 480) / 2
    assert (i["answered"], i["resolved"], i["resolved_pct"]) == (4, 2, 50.0)
    assert i["avg_resolution_minutes"] == 300.0
    assert i["outcomes"] == {"positivo": 2, "negativo": 1, "in_privato": 1, "non_determinato": 0}


def test_gli_esiti_su_tutte_le_interlocuzioni_si_contano_a_parte():
    i = ra.social(*_caso_con_esiti_senza_risposta())["interlocutions"]
    # su tutte: positivi 2 + 1 = 3, negativi 1 + 1 = 2; 3 su 8 = 37,5%
    assert i["outcomes_all"] == {"positivo": 3, "negativo": 2, "in_privato": 1, "non_determinato": 0}
    assert (i["resolved_all"], i["resolved_all_pct"]) == (3, 37.5)


def test_tabella_degli_enti_quota_di_esito_positivo_solo_sulle_interlocuzioni_con_risposta():
    riga_xyz = next(e for e in ra.entities_table(*_caso_con_esiti_senza_risposta(), {}) if e["entity"] == "xyz")
    assert (riga_xyz["resolved_pct"], riga_xyz["avg_resolution_minutes"]) == (50.0, 300.0)
