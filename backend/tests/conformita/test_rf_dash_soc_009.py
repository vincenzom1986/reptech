"""Quota di esplicite con risposta e quota di esiti positivi sulle interlocuzioni con risposta."""
import pytest

from app.reptech import analytics as ra
from tests.conformita.scenari import interloc, riga

pytestmark = pytest.mark.requisito("RF-WEB-DASH-SOC-OBB-009")


def _caso():
    righe = [riga(n, interlocuzione=True) for n in (1, 2, 3, 4)] + \
            [riga(5, menzione="implicit", interlocuzione=True)]
    inter = {1: interloc(1, risposta=11, minuti=60.0, esito="positivo", minuti_risoluzione=120.0),
             2: interloc(2, risposta=12, minuti=180.0, esito="negativo"),
             3: interloc(3, risposta=13, minuti=30.0, esito="in_privato", privato=True),
             4: interloc(4),
             5: interloc(5, risposta=15, minuti=600.0, esito="positivo", minuti_risoluzione=480.0)}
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
