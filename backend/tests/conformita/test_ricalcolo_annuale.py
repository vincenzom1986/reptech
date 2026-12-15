"""Secondo calcolo della vista annuale (`ricalcolo.vista_annuale`) confrontato con il motore
(`annual.annual`) e con l'API (GET /projects/{pid}/reptech/annual?year=…).

Due insiemi di dati: il piccolo progetto con cambio di perimetro del Dizionario Enti
(`scenari.progetto_cambio_perimetro`, lo stesso delle prove di RF-WEB-DASH-VIS-OBB-004) e i dati
dimostrativi (`demo_seed`), per ogni anno disponibile. Si confrontano per ogni anno ed ente post,
interlocuzioni, dati della Banca, valori ogni 100.000 rapporti, ottile e `has_stats`; mediane,
correlazioni, totali e perimetro. In caso di differenza la prova riporta anno, ente, indicatore e i
due valori."""
import pytest

from app.reptech import analytics as ra
from app.reptech.annual import annual
from tests.conformita import ricalcolo
from tests.conformita.scenari import progetto_cambio_perimetro

pytestmark = [pytest.mark.requisito(f"RF-WEB-DASH-VIS-OBB-{n:03d}") for n in range(1, 5)]


def _messaggio(differenze):
    return "\n".join(f"anno {a} ente {e} {k}: motore={m} ricalcolo={r}" for a, e, k, m, r in differenze[:40])


def _confronta(db, client, pid, anno):
    atteso = ricalcolo.vista_annuale(db, pid, anno)
    differenze = ricalcolo.confronta_annuale(annual(db, pid, ra.ReptechFilters(), anno), atteso)
    api = client.get(f"/projects/{pid}/reptech/annual", params={"year": anno} if anno else {})
    assert api.status_code == 200, api.text
    differenze += [("API " + str(a), e, k, m, r) for a, e, k, m, r in ricalcolo.confronta_annuale(api.json(), atteso)]
    return atteso, differenze


# --- il ricalcolo stesso, sugli esempi della decisione I21 ---------------------------------------

@pytest.mark.parametrize("valori, attesi", [
    ([0], [4]), ([0, 1], [2, 6]), (list(range(6)), [1, 2, 4, 5, 6, 8]), (list(range(8)), list(range(1, 9))),
    (list(range(9)), [1, 2, 3, 4, 4, 5, 6, 7, 8]), (list(range(16)), [1, 1, 2, 2, 3, 3, 4, 4, 5, 5, 6, 6, 7, 7, 8, 8]),
    ([3.5] * 5, [4] * 5), ([0, 0, 5, 9], [2, 2, 5, 7]),
])
def test_ottili_del_ricalcolo_sugli_esempi_della_decisione(valori, attesi):
    o = ricalcolo.ottili({f"e{i}": float(v) for i, v in enumerate(valori)})
    assert [o[f"e{i}"] for i in range(len(valori))] == attesi


def test_spearman_del_ricalcolo():
    """Ordine uguale → 1; inverso → −1; meno di 3 coppie o varianza nulla → nessun valore."""
    assert ricalcolo.spearman([1, 2, 3], [10, 20, 30]) == 1.0
    assert ricalcolo.spearman([1, 2, 3], [3, 2, 1]) == -1.0
    assert ricalcolo.spearman([1, 2], [1, 2]) is None
    assert ricalcolo.spearman([1, 1, 1], [1, 2, 3]) is None


# --- piccolo progetto con cambio di perimetro ----------------------------------------------------

@pytest.fixture
def progetto(db, db_org_id):
    return progetto_cambio_perimetro(db, db_org_id)


def test_ricalcolo_sul_piccolo_progetto_valori_a_mano(db, progetto):
    """Il ricalcolo da solo ritrova i valori scritti a mano nelle prove di VIS-OBB-004."""
    v = ricalcolo.vista_annuale(db, progetto, 2026)
    o = {a: {k: r["octile"] for k, r in b["entities"].items()} for a, b in v["by_year"].items()}
    assert o == {"2024": {"xyz": 2, "abc": 4, "old": 7}, "2025": {"xyz": 7, "abc": 2, "old": 4},
                 "2026": {"new": 2, "xyz": 6, "abc": 6}}
    assert v["by_year"]["2025"]["totals"] == {"posts": 7, "interlocutions": 6, "entities_with_stats": 3}
    assert v["by_year"]["2026"]["perimeter"] == {"effective_from": "2026-01-01", "entities": 3,
                                                 "not_in_perimeter": ["old"]}
    assert v["by_year"]["2024"]["entities"]["abc"]["name"] == "Banca ABC Nuova"


@pytest.mark.parametrize("anno", [2024, 2025, 2026, None])
def test_piccolo_progetto_motore_e_api_coincidono_con_il_ricalcolo(db, client, progetto, anno):
    """Anno scelto 2024 (con 2022 e 2023 prima della prima versione), 2025, 2026 e predefinito."""
    _, differenze = _confronta(db, client, progetto, anno)
    assert not differenze, _messaggio(differenze)


# --- dati dimostrativi ---------------------------------------------------------------------------

def test_dati_dimostrativi_motore_e_api_coincidono_con_il_ricalcolo(demo, db, client):
    anni = ricalcolo.anni_disponibili(db, demo)
    assert anni
    differenze, enti, con_banca, con_ottile = [], set(), 0, 0
    for anno in anni + [None]:
        atteso, d = _confronta(db, client, demo, anno)
        differenze += d
        for b in atteso["by_year"].values():
            enti |= set(b["entities"])
            con_banca += sum(r["has_stats"] for r in b["entities"].values())
            con_ottile += sum(r["octile"] is not None for r in b["entities"].values())
    assert not differenze, _messaggio(differenze)
    # il confronto non è a vuoto: enti, dati della Banca e ottili ci sono
    assert enti and con_banca and con_ottile
