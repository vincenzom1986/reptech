from app.metrics.sql_summary import _top_theme

TAX = [{"id": "calcio", "name": "Calcio", "keywords": ["gol", "partita"]},
       {"id": "prezzi", "name": "Prezzi", "keywords": ["prezzo", "caro"]}]


def _rows(*texts):
    return [{"text": t, "sentiment": 0.0, "published_at": "2026-05-01T00:00:00+00:00"} for t in texts]


def test_top_theme_from_taxonomy():
    rows = _rows("che gol pazzesco", "altra partita", "prezzo alto")
    name_by_id = {t["id"]: t["name"] for t in TAX}
    # 2 righe → Calcio, 1 → Prezzi ⇒ tema dominante "Calcio"
    assert _top_theme(rows, TAX, name_by_id) == "Calcio"


def test_top_theme_fallback_keyword_without_taxonomy():
    rows = _rows("sciopero sciopero oggi", "sciopero nazionale")
    assert _top_theme(rows, None, {}) == "sciopero"


def test_top_theme_taxonomy_no_match_falls_back_to_keyword():
    rows = _rows("nessuna keyword qui ombrello", "ombrello ombrello")
    name_by_id = {t["id"]: t["name"] for t in TAX}
    # nessun match tassonomia ⇒ fallback alla parola più frequente
    assert _top_theme(rows, TAX, name_by_id) == "ombrello"


def test_top_theme_empty_rows_is_none():
    assert _top_theme([], TAX, {"calcio": "Calcio"}) is None
