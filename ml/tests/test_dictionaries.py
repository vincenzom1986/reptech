import json
from pathlib import Path

import pytest

from reptech_ml.dictionaries import (
    DictionaryError,
    load_entities,
    load_topics,
    topics_to_taxonomy,
)

DATA = Path(__file__).resolve().parents[1] / "data"


def _write(tmp_path, obj, name="d.json"):
    p = tmp_path / name
    p.write_text(json.dumps(obj, ensure_ascii=False), encoding="utf-8")
    return p


# --- Dizionario Tematico -------------------------------------------------------------------

def test_proxy_topics_load_and_are_well_formed():
    topics = load_topics(DATA / "dizionario_tematico_proxy.json")
    assert len(topics) == 18
    assert len({t.id for t in topics}) == 18
    for t in topics:
        assert 10 <= len(t.keywords) <= 25, t.id
        assert len(t.examples) >= 2, t.id
        assert t.description


def test_topics_accept_italian_keys_and_bare_list(tmp_path):
    p = _write(tmp_path, [{"id": "t1", "nome": "Truffe", "descrizione": "x",
                           "parole_chiave": ["truffa", " Phishing "], "esclusioni": ["nessuna truffa"],
                           "esempi": ["mi hanno truffato"], "priorita": 2}])
    (t,) = load_topics(p)
    assert (t.id, t.name, t.priority) == ("t1", "Truffe", 2)
    assert t.keywords == ("truffa", "phishing")          # strip + lower
    assert t.exclude == ("nessuna truffa",)


def test_topics_reject_duplicate_ids(tmp_path):
    p = _write(tmp_path, {"topics": [{"id": "a", "name": "A", "keywords": ["x"]},
                                     {"id": "a", "name": "B", "keywords": ["y"]}]})
    with pytest.raises(DictionaryError, match="duplicat"):
        load_topics(p)


def test_topics_reject_empty_keywords(tmp_path):
    p = _write(tmp_path, {"topics": [{"id": "a", "name": "A", "keywords": ["", "  "]}]})
    with pytest.raises(DictionaryError, match="keyword"):
        load_topics(p)


def test_taxonomy_is_compatible_with_backend_assign_themes():
    from app.metrics.themes import assign_themes

    taxonomy = topics_to_taxonomy(load_topics(DATA / "dizionario_tematico_proxy.json"))
    rows = [{"text": "Ho subito una truffa con la carta, sms falso"},
            {"text": "Bel tempo oggi"}]
    by_theme, classified = assign_themes(rows, taxonomy)
    assert classified == 1
    assert rows[0] in by_theme["truffe_phishing"]


# --- Dizionario Enti -----------------------------------------------------------------------

def test_proxy_entities_template_loads_with_all_capitolato_fields():
    ents = load_entities(DATA / "dizionario_enti_proxy.json")
    assert ents
    e = ents[0]
    # campi a–l di RF-DIZ-OBB-001
    assert e.name and hasattr(e, "vat") and hasattr(e, "abi") and hasattr(e, "category")
    assert set(e.stats) == {"reclami", "esposti", "ricorsi_abf", "rapporti",
                            "finanziamenti", "raccolta"}


def test_entities_normalise_handles_and_keywords(tmp_path):
    p = _write(tmp_path, {"entities": [{
        "id": "xyz", "denominazione": "Banca XYZ S.p.A.", "partita_iva": None, "codice_abi": "01234",
        "account": {"X": ["@BancaXYZ"], "facebook": ["bancaxyz.official"]},
        "keyword": ["Banca XYZ", "XYZ Bank"],
        "classificazione": "banca", "statistiche": {"reclami": 120, "rapporti": 1_000_000}}]})
    (e,) = load_entities(p)
    assert e.accounts == {"x": ("bancaxyz",), "facebook": ("bancaxyz.official",)}
    assert e.keywords == ("banca xyz", "xyz bank")
    assert e.stats["reclami"] == 120 and e.stats["esposti"] is None


def test_entities_need_keyword_or_account(tmp_path):
    p = _write(tmp_path, {"entities": [{"id": "a", "denominazione": "A"}]})
    with pytest.raises(DictionaryError):
        load_entities(p)


def test_entities_reject_non_numeric_stats(tmp_path):
    p = _write(tmp_path, {"entities": [{"id": "a", "denominazione": "A", "keyword": ["a"],
                                        "statistiche": {"reclami": "tanti"}}]})
    with pytest.raises(DictionaryError, match="reclami"):
        load_entities(p)
