"""Vista annuale: posizionamento degli enti in ottili sulle interlocuzioni ogni 100.000 rapporti,
anno scelto a confronto con i due precedenti.

Ottile a rango centrato (decisione I21): ottile = max(1, ⌈8·(rango − ½)/n⌉), rango 1 = valore più
basso, pari merito al rango medio. Solo gli enti con interlocuzioni /100k (cioè con i rapporti della
Banca) hanno un ottile; un anno senza interlocuzioni non ha ottili.

Perimetro per anno (decisione I22): per l'anno `y` gli enti sono quelli della versione del Dizionario
Enti in vigore al 31/12 di `y` (se nessuna è in vigore, la più vecchia). Post, interlocuzioni, totali e
ottili dell'anno solo su quegli enti; nome e categoria mostrati dall'ultima versione, se l'ente non
c'è più da quella dell'anno. Valori attesi calcolati a mano."""
from datetime import datetime, timezone

import pytest

from app.reptech import analytics as ra
from app.reptech.annual import annual, octiles, year_block
from tests.conformita.scenari import riga

pytestmark = pytest.mark.requisito("RF-WEB-DASH-VIS-OBB-004")
U = timezone.utc


def _valori(*xs):
    return {f"e{i}": float(x) for i, x in enumerate(xs)}


def _ottili(*xs):
    t = octiles(_valori(*xs))
    return [t[f"e{i}"] for i in range(len(xs))]


# --- ottili puri (I21) ---------------------------------------------------------------------------

@pytest.mark.parametrize("n, attesi", [
    (1, [4]),
    (2, [2, 6]),
    (6, [1, 2, 4, 5, 6, 8]),                 # 8·1,5/6 = 2 e 8·4,5/6 = 6: confini esatti
    (8, [1, 2, 3, 4, 5, 6, 7, 8]),
    (9, [1, 2, 3, 4, 4, 5, 6, 7, 8]),
    (16, [1, 1, 2, 2, 3, 3, 4, 4, 5, 5, 6, 6, 7, 7, 8, 8]),
])
def test_ottili_valori_distinti(n, attesi):
    """n valori distinti crescenti: ottile a rango centrato, simmetrico rispetto agli estremi."""
    assert _ottili(*range(n)) == attesi


@pytest.mark.parametrize("n", [1, 2, 3, 5, 8, 9, 17])
def test_ottili_tutti_pari_merito(n):
    """Tutti pari merito, qualunque n: rango medio (n+1)/2 → ottile 4."""
    assert _ottili(*[3.5] * n) == [4] * n


def test_ottili_pari_merito_parziali():
    """0, 0, 5, 9: ranghi 1,5 1,5 3 4 su n=4 → 2, 2, 5, 7."""
    assert _ottili(0, 0, 5, 9) == [2, 2, 5, 7]


def test_ottili_ordine_di_ingresso_indifferente():
    """Stessi valori in ordine diverso: stesso ottile per ogni ente."""
    a = octiles({"a": 0.3, "b": 9.0, "c": 1.2, "d": 4.4, "e": 0.0, "f": 7.1})
    b = octiles({"f": 7.1, "e": 0.0, "d": 4.4, "c": 1.2, "b": 9.0, "a": 0.3})
    assert a == b == {"e": 1, "a": 2, "c": 4, "d": 5, "f": 6, "b": 8}


# --- ottili su year_block ------------------------------------------------------------------------

def _righe(conteggi: dict[str, int], interlocuzione=True):
    righe, n = [], 0
    for ente, k in conteggi.items():
        for _ in range(k):
            n += 1
            righe.append(riga(n, ente=ente, interlocuzione=interlocuzione))
    return righe


def test_nove_enti_e_uno_senza_dati_della_banca():
    """9 enti con 100.000 rapporti e 1…9 interlocuzioni (/100k = 1…9) → 1, 2, 3, 4, 4, 5, 6, 7, 8;
    l'ente j, senza dati della Banca, non ha interlocuzioni /100k né ottile e non entra nel calcolo."""
    chiavi = [f"e{i}" for i in range(1, 10)]
    stats = {k: {"rapporti": 100_000} for k in chiavi}
    blocco = year_block(_righe({**{k: i for i, k in enumerate(chiavi, 1)}, "j": 20}), stats, {}, chiavi + ["j"])
    e = {x["entity"]: x for x in blocco["entities"]}
    assert [e[k]["octile"] for k in chiavi] == [1, 2, 3, 4, 4, 5, 6, 7, 8]
    assert (e["j"]["interlocutions_100k"], e["j"]["octile"]) == (None, None)


def test_anno_senza_interlocuzioni_nessun_ottile():
    """Post senza interlocuzioni: interlocuzioni /100k tutte 0, nessun ottile (non «tutti 4»)."""
    stats = {k: {"rapporti": 100_000} for k in ("a", "b", "c")}
    blocco = year_block(_righe({"a": 2, "b": 1}, interlocuzione=False), stats, {}, ["a", "b", "c"])
    assert [x["octile"] for x in blocco["entities"]] == [None, None, None]


# --- su database: perimetro per anno (I22) e confronto fra tre anni -------------------------------

def _ente(k, nome, handle, categoria, statistiche):
    return {"id": k, "denominazione": nome, "account": {"x": [handle]}, "classificazione": categoria,
            "statistiche": statistiche}


R = {"rapporti": 100_000}
V1 = {"entities": [                                     # in vigore dal 2024-01-01
    _ente("xyz", "Banca XYZ", "bancaxyz", "banca", {"2024": R, "2025": R}),
    _ente("abc", "Banca ABC", "banca_abc", "banca", {"2024": R, "2025": R}),
    _ente("old", "Vecchia SpA", "bancaold", "ip", {"2024": R, "2025": R}),
]}
V2 = {"entities": [                                     # in vigore dal 2026-01-01
    _ente("xyz", "Banca XYZ", "bancaxyz", "banca", {"2026": R}),
    _ente("abc", "Banca ABC Nuova", "banca_abc", "banca", {"2026": R}),
    _ente("new", "Nuova SpA", "bancanew", "ip", {"2026": R}),
]}


@pytest.fixture
def progetto(db, db_org_id):
    """Interlocuzioni («KO»), 100.000 rapporti per ogni ente e anno:
    2024: xyz 1, abc 2, old 3; 2025: xyz 3, abc 1, old 2 (+ un post «ok» di old) e un post attribuito a
    new (fuori dal perimetro del 2025); 2026: xyz 2, abc 2, new 1."""
    from app.models import Mention, MentionEnrichment
    from app.reptech.classifier import FakeReptechClassifier, run_classification
    from app.reptech.enrich import run_entities
    from tests.reptech_helpers import TEMATICO, add, make_project, upload

    pid, ds = make_project(db, db_org_id)
    v1 = upload(db, pid, V1, when=datetime(2023, 12, 5, tzinfo=U))
    v2 = upload(db, pid, V2, when=datetime(2025, 12, 5, tzinfo=U))
    assert (str(v1.effective_from), str(v2.effective_from)) == ("2024-01-01", "2026-01-01")
    upload(db, pid, TEMATICO, kind="tematico")
    n = 0

    def ko(handle, anno, k, testo="KO conto bloccato"):
        nonlocal n
        for _ in range(k):
            n += 1
            add(db, pid, ds, f"@{handle} {testo}", author=f"u{n}", at=datetime(anno, 3, 1 + n % 25, tzinfo=U))

    ko("bancaxyz", 2024, 1), ko("banca_abc", 2024, 2), ko("bancaold", 2024, 3)
    ko("bancaxyz", 2025, 3), ko("banca_abc", 2025, 1), ko("bancaold", 2025, 2)
    ko("bancaold", 2025, 1, testo="tutto ok")
    fuori = add(db, pid, ds, "@bancanew KO", author="z1", at=datetime(2025, 6, 1, tzinfo=U))
    ko("bancaxyz", 2026, 2), ko("banca_abc", 2026, 2), ko("bancanew", 2026, 1)
    run_entities(db, pid)
    # contenuto del 2025 attribuito a new (es. elaborato con un'altra versione del dizionario)
    db.query(MentionEnrichment).filter(MentionEnrichment.mention_id == fuori).update({"target_entity": "new"})
    db.commit()
    run_classification(db, pid, FakeReptechClassifier(
        lambda it: ("negativo", (), True) if "KO" in it.text_masked else ("positivo", (), False)))
    assert db.query(Mention).filter(Mention.project_id == pid).count() == 19
    return pid


def _anni(db, pid, anno=2026, f=None):
    d = annual(db, pid, f or ra.ReptechFilters(), anno)
    return d, {y: {e["entity"]: e for e in d["by_year"][y]["entities"]} for y in d["by_year"]}


def test_anno_scelto_e_due_precedenti_ognuno_con_i_propri_ottili(db, progetto):
    """2024: 1, 2, 3 interlocuzioni /100k → 2, 4, 7; 2025: xyz 3, abc 1, old 2 → 7, 2, 4;
    2026: new 1, xyz e abc 2 (pari merito, rango 2,5) → 2, 6, 6."""
    d, e = _anni(db, progetto)
    assert d["years"] == [2024, 2025, 2026]
    assert {k: v["octile"] for k, v in e["2024"].items()} == {"xyz": 2, "abc": 4, "old": 7}
    assert {k: v["octile"] for k, v in e["2025"].items()} == {"xyz": 7, "abc": 2, "old": 4}
    assert {k: v["octile"] for k, v in e["2026"].items()} == {"new": 2, "xyz": 6, "abc": 6}


def test_perimetro_per_anno(db, progetto):
    """2024 e 2025 con xyz, abc, old (v1; new non nel perimetro); 2026 con xyz, abc, new (v2; old no)."""
    d, _ = _anni(db, progetto)
    p = {y: d["by_year"][y]["perimeter"] for y in ("2024", "2025", "2026")}
    assert p["2024"] == {"effective_from": "2024-01-01", "entities": 3, "not_in_perimeter": ["new"]}
    assert p["2025"] == {"effective_from": "2024-01-01", "entities": 3, "not_in_perimeter": ["new"]}
    assert p["2026"] == {"effective_from": "2026-01-01", "entities": 3, "not_in_perimeter": ["old"]}


def test_post_degli_enti_fuori_perimetro(db, progetto):
    """I post di old del 2025 contano nei totali del 2025 (3 post, 2 interlocuzioni); il post del 2025
    attribuito a new non compare né tra gli enti né nei totali del 2025."""
    d, e = _anni(db, progetto)
    assert (e["2025"]["old"]["posts"], e["2025"]["old"]["interlocutions"]) == (3, 2)
    assert "new" not in e["2025"] and "new" not in e["2024"]
    assert d["by_year"]["2025"]["totals"] == {"posts": 7, "interlocutions": 6, "entities_with_stats": 3}
    assert d["by_year"]["2026"]["totals"] == {"posts": 5, "interlocutions": 5, "entities_with_stats": 3}


def test_nome_e_categoria_mostrati(db, progetto):
    """Nome dall'ultima versione (abc «Banca ABC Nuova» anche nel 2024); old, assente dall'ultima
    versione, con nome e categoria della versione dell'anno."""
    _, e = _anni(db, progetto)
    assert e["2024"]["abc"]["name"] == e["2026"]["abc"]["name"] == "Banca ABC Nuova"
    assert (e["2025"]["old"]["name"], e["2025"]["old"]["category"]) == ("Vecchia SpA", "ip")


def test_filtro_per_categoria_e_per_ente(db, progetto):
    """Categoria «ip»: old nel 2024–2025, new nel 2026. Ente «old»: presente nel 2024–2025, nessun ente
    nel 2026 (old n.p.)."""
    _, e = _anni(db, progetto, f=ra.ReptechFilters(categories=("ip",)))
    assert {y: sorted(v) for y, v in e.items()} == {"2024": ["old"], "2025": ["old"], "2026": ["new"]}
    d, e = _anni(db, progetto, f=ra.ReptechFilters(entities=("old",)))
    assert {y: sorted(v) for y, v in e.items()} == {"2024": ["old"], "2025": ["old"], "2026": []}
    assert d["by_year"]["2026"]["perimeter"]["not_in_perimeter"] == ["old"]
    assert d["by_year"]["2026"]["totals"]["posts"] == 0


def test_anno_prima_della_prima_versione(db, progetto):
    """2023 (scelto il 2025): nessuna versione in vigore al 31/12/2023 → la più vecchia (v1)."""
    d, e = _anni(db, progetto, anno=2025)
    assert d["by_year"]["2023"]["perimeter"] == {"effective_from": "2024-01-01", "entities": 3,
                                                  "not_in_perimeter": []}
    assert sorted(e["2023"]) == ["abc", "old", "xyz"]
