from app.ai.themes import sample_for_taxonomy


def test_near_dedup_collapses_repeats():
    rows = [{"text": "Acquista ora con il 20% di sconto!!!", "reach": 5, "sentiment": 1.0}] * 50
    rows += [{"text": "che buona questa colazione", "reach": 5, "sentiment": 1.0}]
    out = sample_for_taxonomy(rows, cap=400)
    texts = [o["text"] for o in out]
    assert sum("sconto" in t.lower() for t in texts) == 1   # 50 copie → 1 rappresentante
    assert any("colazione" in t.lower() for t in texts)
