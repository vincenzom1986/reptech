"""Vista annuale: mediane tra enti di reclami, esposti, ricorsi ABF, interlocuzioni, finanziamenti e
raccolta, in valore assoluto e ogni 100.000 rapporti.

Le mediane assolute dei dati della Banca escludono gli enti senza dati della Banca; la mediana assoluta
delle interlocuzioni comprende anche loro (nota N5: comportamento voluto, le interlocuzioni ci sono
per tutti gli enti). Le mediane /100k escludono gli enti senza rapporti. Valori attesi calcolati a mano."""
import pytest

from app.reptech.annual import median, year_block
from tests.conformita.scenari import riga

pytestmark = pytest.mark.requisito("RF-WEB-DASH-VIS-OBB-002")


def _interlocuzioni(conteggi: dict[str, int]):
    righe, n = [], 0
    for ente, k in conteggi.items():
        for _ in range(k):
            n += 1
            righe.append(riga(n, ente=ente, interlocuzione=True))
    return righe


def _dispari():
    """Tre enti con dati della Banca (a, b, c) e uno senza (d)."""
    stats = {"a": {"rapporti": 100_000, "reclami": 10, "esposti": 2, "ricorsi_abf": 1,
                   "finanziamenti": 1e9, "raccolta": 2e9},
             "b": {"rapporti": 200_000, "reclami": 40, "esposti": 4, "ricorsi_abf": 3,
                   "finanziamenti": 3e9, "raccolta": 1e9},
             "c": {"rapporti": 300_000, "reclami": 90, "esposti": 9, "ricorsi_abf": 0,
                   "finanziamenti": 2e9, "raccolta": 6e9}}
    righe = _interlocuzioni({"a": 2, "b": 1, "c": 6, "d": 9})
    return year_block(righe, stats, {}, ["a", "b", "c", "d"])["medians"]


def test_mediane_assolute_dei_dati_della_banca_numero_dispari_di_enti():
    """Su a, b, c (d senza dati escluso): reclami 40, esposti 4, ricorsi 1, finanziamenti 2 mld, raccolta 2 mld."""
    m = _dispari()
    assert [m[f]["raw"] for f in ("reclami", "esposti", "ricorsi_abf", "finanziamenti", "raccolta")] == \
        [40.0, 4.0, 1.0, 2e9, 2e9]


def test_mediana_assoluta_delle_interlocuzioni_comprende_gli_enti_senza_dati():
    """Interlocuzioni 2, 1, 6 e 9 (anche d, nota N5): mediana di quattro valori (2 + 6) / 2 = 4, non 2."""
    assert _dispari()["interlocutions"]["raw"] == 4.0


def test_mediane_ogni_100mila_rapporti():
    """Valori /100k: reclami 10, 20, 30 → 20; esposti 2, 2, 3 → 2; ricorsi 1, 1,5, 0 → 1;
    interlocuzioni 2, 0,5, 2 → 2 (d senza rapporti escluso); finanziamenti 1 mld, 1,5 mld, 0,67 mld → 1 mld;
    raccolta 2 mld, 0,5 mld, 2 mld → 2 mld."""
    m = _dispari()
    assert [m[f]["per_100k"] for f in ("reclami", "esposti", "ricorsi_abf", "interlocutions",
                                       "finanziamenti", "raccolta")] == [20.0, 2.0, 1.0, 2.0, 1e9, 2e9]


def test_mediane_numero_pari_di_enti():
    """Quattro enti: reclami 10, 40, 90, 20 → (20 + 40) / 2 = 30; /100k 10, 20, 30, 5 → (10 + 20) / 2 = 15."""
    stats = {"a": {"rapporti": 100_000, "reclami": 10}, "b": {"rapporti": 200_000, "reclami": 40},
             "c": {"rapporti": 300_000, "reclami": 90}, "d": {"rapporti": 400_000, "reclami": 20}}
    m = year_block([], stats, {}, ["a", "b", "c", "d"])["medians"]
    assert m["reclami"] == {"raw": 30.0, "per_100k": 15.0}


def test_mediana_arrotondata_a_due_decimali_e_vuota_senza_valori():
    """Mediana di 1,005 e 2,0 = 1,5025 → 1,5; senza valori nessuna mediana."""
    assert median([1.005, 2.0]) == 1.5
    assert median([None, None]) is None and median([]) is None
