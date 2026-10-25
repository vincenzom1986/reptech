from app.ai.brand_suggest import clean_suggestions, parse_suggestions
from app.metrics.brand_store import match_counts


def test_parse_ok():
    out = parse_suggestions('testo [{"name":"Eni","keywords":["eni"]}] fine')
    assert out == [{"name": "Eni", "keywords": ["eni"]}]


def test_parse_no_json():
    assert parse_suggestions("niente json") == []


def test_parse_truncated():
    assert parse_suggestions('[{"name":') == []


def test_clean_rules():
    raw = [
        {"name": "", "keywords": ["abc"]},
        {"name": "x" * 41, "keywords": ["abc"]},
        {"name": "Eni", "keywords": ["en", "eni", "ENI spa"]},
        {"name": "ENI", "keywords": ["eni"]},          # doppione
        {"name": "Enel", "keywords": ["enel"]},        # gia' tracciato
        {"name": "Poste", "keywords": ["po"]},         # nessuna keyword valida
        {"name": "Tim", "keywords": ["a1b", "b2c", "c3d", "d4e", "e5f", "f6g", "g7h"]},
    ]
    out = clean_suggestions(raw, ["enel"])
    assert [b["name"] for b in out] == ["Eni", "Tim"]
    assert out[0]["keywords"] == ["eni", "ENI spa"]
    assert len(out[1]["keywords"]) == 5


def test_clean_limit():
    raw = [{"name": f"Marca{i}", "keywords": ["abc"]} for i in range(15)]
    assert len(clean_suggestions(raw, [], limit=10)) == 10


def test_match_counts():
    brands = [{"name": "Eni", "keywords": ["eni"]}, {"name": "Enel", "keywords": ["enel"]}]
    assert match_counts(["Eni e Enel", "solo Eni", "altro"], brands) == {"Eni": 2, "Enel": 1}
    assert match_counts([], brands) == {"Eni": 0, "Enel": 0}


def test_clean_drops_long_keywords():
    out = clean_suggestions([{"name": "Eni", "keywords": ["k" * 41, "eni"]}], [])
    assert out[0]["keywords"] == ["eni"]
