"""Vista annuale: reclami, esposti, ricorsi ABF e interlocuzioni ogni 100.000 rapporti, a 2 decimali;
senza rapporti (0 o assenti) nessun valore. Valori attesi calcolati a mano."""
import pytest

from app.reptech.annual import per100k, year_block
from tests.conformita.scenari import riga

pytestmark = pytest.mark.requisito("RF-WEB-DASH-VIS-OBB-003")


def test_valore_ogni_100mila_rapporti_a_due_decimali():
    """7 reclami su 300.000 rapporti → 2,33; 1 su 600.000 → 0,17; 0 su 300.000 → 0."""
    assert per100k(7, 300_000) == 2.33
    assert per100k(1, 600_000) == 0.17
    assert per100k(0, 300_000) == 0.0


def test_senza_rapporti_nessun_valore():
    """Rapporti 0 o assenti, oppure valore assente → nessun valore."""
    assert per100k(7, 0) is None and per100k(7, None) is None and per100k(None, 300_000) is None


def test_nella_vista_annuale_per_ogni_ente():
    """Ente con 300.000 rapporti, 7 reclami, 2 esposti, 1 ricorso, 5 interlocuzioni → 2,33, 0,67, 0,33, 1,67."""
    righe = [riga(n, ente="a", interlocuzione=True) for n in range(1, 6)]
    stats = {"a": {"rapporti": 300_000, "reclami": 7, "esposti": 2, "ricorsi_abf": 1}}
    e = year_block(righe, stats, {}, ["a"])["entities"][0]
    assert (e["reclami_100k"], e["esposti_100k"], e["ricorsi_abf_100k"], e["interlocutions_100k"]) == \
        (2.33, 0.67, 0.33, 1.67)


def test_nella_vista_annuale_ente_con_rapporti_zero_o_assenti():
    """Ente con rapporti 0 e ente con dati della Banca ma senza rapporti: nessun valore /100k."""
    righe = [riga(1, ente="z", interlocuzione=True), riga(2, ente="n", interlocuzione=True)]
    stats = {"z": {"rapporti": 0, "reclami": 7}, "n": {"reclami": 7}}
    for e in year_block(righe, stats, {}, ["n", "z"])["entities"]:
        assert e["has_stats"] is True and e["reclami"] == 7 and e["interlocutions"] == 1
        assert (e["reclami_100k"], e["esposti_100k"], e["ricorsi_abf_100k"], e["interlocutions_100k"]) == \
            (None, None, None, None)
