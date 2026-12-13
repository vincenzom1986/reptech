import json
from datetime import datetime, timezone

import pytest

from app.models import EntityStats
from app.reptech.annual import median, octiles, per100k, spearman
from app.reptech.classifier import FakeReptechClassifier, run_classification
from app.reptech.core.dictionaries import DictionaryError, entities_from_data
from app.reptech.enrich import run_entities
from tests.reptech_helpers import TEMATICO, add, make_project, upload

U = timezone.utc
ENTI = {"anno_riferimento": 2025, "entities": [
    {"id": "xyz", "denominazione": "Banca XYZ", "account": {"x": ["bancaxyz"]}, "classificazione": "banca",
     "statistiche": {"2024": {"reclami": 50, "esposti": 5, "ricorsi_abf": 2, "rapporti": 500_000},
                     "2025": {"reclami": 100, "esposti": 10, "ricorsi_abf": 4, "rapporti": 1_000_000,
                              "finanziamenti": 2e9, "raccolta": 3e9}}},
    {"id": "abc", "denominazione": "Banca ABC", "account": {"x": ["banca_abc"]}, "classificazione": "banca",
     "statistiche": {"reclami": 30, "esposti": 1, "ricorsi_abf": 1, "rapporti": 200_000}},
    {"id": "pay", "denominazione": "PayFast", "keyword": ["payfast"], "classificazione": "istituto di pagamento"},
]}


def test_pure_helpers():
    assert per100k(50, 1_000_000) == 5.0 and per100k(5, None) is None and per100k(None, 10) is None
    assert median([3, 1, 2]) == 2 and median([1, 2, 3, 4]) == 2.5 and median([None]) is None
    t = octiles({f"e{i}": float(i) for i in range(16)})
    assert (t["e0"], t["e1"], t["e2"], t["e15"]) == (1, 1, 2, 8)
    # rango centrato (I21): ⌈8·(rango − ½)/n⌉; pari merito al rango medio
    assert octiles({"a": 1.0, "b": 1.0}) == {"a": 4, "b": 4}                    # rango medio 1,5 → 4
    assert octiles({"a": 0.0, "b": 0.0, "c": 5.0, "d": 9.0}) == {"a": 2, "b": 2, "c": 5, "d": 7}
    assert spearman([1, 2, 3, 4], [10, 20, 30, 40]) == 1.0
    assert spearman([1, 2, 3, 4], [4, 3, 2, 1]) == -1.0
    assert spearman([1, 2], [1, 2]) is None and spearman([1, 1, 1], [1, 2, 3]) is None


def test_dictionary_stats_by_year():
    ents = {e.id: e for e in entities_from_data(ENTI)}
    assert sorted(ents["xyz"].stats_by_year) == [2024, 2025] and ents["xyz"].stats == {}
    assert ents["xyz"].stats_by_year[2024]["reclami"] == 50
    assert ents["abc"].stats["reclami"] == 30 and ents["abc"].stats_by_year == {}
    bad = {"entities": [{"id": "a", "denominazione": "A", "keyword": ["a"], "statistiche": {"2024": {"reclami": -1}}}]}
    with pytest.raises(DictionaryError):
        entities_from_data(bad)


@pytest.fixture
def pid(db, db_org_id):
    pid, ds = make_project(db, db_org_id)
    upload(db, pid, ENTI)
    upload(db, pid, TEMATICO, kind="tematico")
    A = lambda text, author, at: add(db, pid, ds, text, author=author, at=at)
    for i in range(4):
        A("@bancaxyz KO conto bloccato", f"u{i}", datetime(2025, 3, 1 + i, tzinfo=U))
    A("@bancaxyz tutto ok", "u9", datetime(2025, 4, 1, tzinfo=U))
    A("@banca_abc KO app", "v1", datetime(2025, 5, 1, tzinfo=U))
    A("@bancaxyz KO", "w1", datetime(2024, 5, 1, tzinfo=U))
    A("PayFast KO", "z1", datetime(2025, 6, 1, tzinfo=U))
    run_entities(db, pid)
    run_classification(db, pid, FakeReptechClassifier(
        lambda it: ("negativo", (), True) if "KO" in it.text_masked else ("positivo", (), False)))
    return pid


def test_stats_stored_per_year(db, pid):
    rows = {(s.entity_key, s.year): s for s in db.query(EntityStats)}
    assert set(rows) == {("xyz", 2024), ("xyz", 2025), ("abc", 2025)}
    assert rows[("xyz", 2024)].reclami == 50 and rows[("abc", 2025)].rapporti == 200_000


def test_annual_endpoint(client, db, pid):
    d = client.get(f"/projects/{pid}/reptech/annual").json()
    assert d["year"] == 2025 and d["years"] == [2023, 2024, 2025] and d["available_years"] == [2024, 2025]
    y = d["by_year"]["2025"]
    e = {x["entity"]: x for x in y["entities"]}
    assert (e["xyz"]["posts"], e["xyz"]["interlocutions"], e["xyz"]["interlocutions_100k"]) == (5, 4, 0.4)
    assert (e["xyz"]["reclami_100k"], e["abc"]["interlocutions_100k"], e["abc"]["reclami_100k"]) == (10.0, 0.5, 15.0)
    assert e["pay"]["has_stats"] is False and e["pay"]["interlocutions_100k"] is None and e["pay"]["octile"] is None
    assert (e["xyz"]["octile"], e["abc"]["octile"]) == (2, 6)                       # n=2 → 2, 6 (I21)
    assert y["medians"]["reclami"] == {"raw": 65.0, "per_100k": 12.5}
    assert y["medians"]["interlocutions"]["raw"] == 1.0                                 # 4, 1, 1 (anche PayFast)
    assert y["correlations"]["reclami"] == {"spearman": None, "n": 2}                  # troppo pochi enti
    y24 = d["by_year"]["2024"]
    assert {x["entity"]: x["interlocutions_100k"] for x in y24["entities"]}["xyz"] == 0.2
    assert d["by_year"]["2023"]["totals"] == {"posts": 0, "interlocutions": 0, "entities_with_stats": 0}
    one = client.get(f"/projects/{pid}/reptech/annual", params={"year": 2025, "entities": "abc"}).json()
    assert [x["entity"] for x in one["by_year"]["2025"]["entities"]] == ["abc"]
    assert client.get(f"/projects/{pid}/reptech/annual", params={"topics": "truffe"}).status_code == 422
    assert client.get(f"/projects/{pid}/reptech/annual", params={"period": "2025"}).status_code == 422


def test_annual_cache_follows_new_stats(client, db, pid):
    before = client.get(f"/projects/{pid}/reptech/annual", params={"year": 2025}).json()
    assert {x["entity"]: x["reclami"] for x in before["by_year"]["2025"]["entities"]}["abc"] == 30
    new = json.loads(json.dumps(ENTI))
    new["entities"][1]["statistiche"]["reclami"] = 60
    upload(db, pid, new, when=datetime(2026, 2, 5, tzinfo=U))
    after = client.get(f"/projects/{pid}/reptech/annual", params={"year": 2025}).json()
    assert {x["entity"]: x["reclami"] for x in after["by_year"]["2025"]["entities"]}["abc"] == 60


def test_annual_empty_project(client, db, db_org_id):
    pid, _ = make_project(db, db_org_id)
    assert client.get(f"/projects/{pid}/reptech/annual").json() == {"year": None, "years": [], "available_years": [], "by_year": {}}


def test_no_octiles_without_social_data():
    from app.reptech.annual import year_block
    stats = {k: {"reclami": 10, "rapporti": 100_000} for k in ("a", "b", "c")}
    block = year_block([], stats, {}, ["a", "b", "c"])
    assert [e["interlocutions_100k"] for e in block["entities"]] == [0.0, 0.0, 0.0]
    assert {e["octile"] for e in block["entities"]} == {None}                   # non "tutti ottile 8"
