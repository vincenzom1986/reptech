from app.metrics.brands import brand_comparison


def test_brand_comparison_volume_sov_sentiment():
    rows = [
        {"text": "Eni sale", "sentiment": 1.0},
        {"text": "Eni crolla", "sentiment": -1.0},
        {"text": "Eni e Enel insieme", "sentiment": 0.0},  # conta per entrambi
        {"text": "Enel stabile", "sentiment": 0.0},
        {"text": "altro post", "sentiment": 1.0},          # nessun brand
    ]
    out = brand_comparison(rows, ["Eni", "Enel"])
    assert [o["brand"] for o in out] == ["Eni", "Enel"]    # Eni 3 > Enel 2
    eni, enel = out[0], out[1]
    assert eni["volume"] == 3 and enel["volume"] == 2
    assert eni["share_of_voice"] == 60.0 and enel["share_of_voice"] == 40.0  # 3/5, 2/5
    assert round(eni["share_of_voice"] + enel["share_of_voice"], 1) == 100.0
    assert eni["sentiment"] == {"positive": 1, "neutral": 1, "negative": 1, "unknown": 0}


def test_brand_comparison_zero_match_brand_shown():
    out = brand_comparison([{"text": "Eni", "sentiment": 0.0}], ["Eni", "Tesla"])
    tesla = next(o for o in out if o["brand"] == "Tesla")
    assert tesla["volume"] == 0 and tesla["share_of_voice"] == 0.0


def test_brand_comparison_empty_brands():
    assert brand_comparison([{"text": "x", "sentiment": 0.0}], []) == []


def test_brand_comparison_word_boundary_no_substring():
    # 'Eni' NON deve matchare 'Enimont'/'Enel'; solo il token esatto
    out = brand_comparison([{"text": "Enimont news", "sentiment": 0.0}], ["Eni", "Enel"])
    assert all(o["volume"] == 0 for o in out)
