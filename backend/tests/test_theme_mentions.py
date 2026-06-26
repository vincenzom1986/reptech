from app.metrics.themes import mentions_for_theme

THEME = {"id": "energia", "name": "Energia", "description": "", "keywords": ["eni", "gas"]}


def _rows(*texts):
    return [{"id": i, "text": t} for i, t in enumerate(texts)]


def test_mentions_for_theme_word_boundary():
    rows = _rows("che eni oggi", "ENI spa quota", "prezzo del gas", "venice beach", "elegant", "altro")
    got = mentions_for_theme(rows, THEME)
    texts = [r["text"] for r in got]
    assert texts == ["che eni oggi", "ENI spa quota", "prezzo del gas"]  # 'venice'/'elegant' esclusi (no confine), 'altro' niente


def test_mentions_for_theme_no_keywords_is_empty():
    assert mentions_for_theme(_rows("eni"), {"id": "x", "name": "X", "keywords": []}) == []


def test_mentions_for_theme_handles_none_text():
    rows = [{"id": 1, "text": None}, {"id": 2, "text": "eni"}]
    assert [r["id"] for r in mentions_for_theme(rows, THEME)] == [2]
