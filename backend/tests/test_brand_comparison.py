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


def test_brand_comparison_drivers_exclude_brand_name():
    rows = [
        {"text": "Eni caro bollette aumenti", "sentiment": -1.0, "reach": 100},
        {"text": "Eni multa scandalo", "sentiment": -0.9, "reach": 50},
        {"text": "Eni ottimo dividendo crescita", "sentiment": 0.9, "reach": 10},
    ]
    eni = brand_comparison(rows, ["Eni"])[0]
    assert "eni" not in eni["drivers"]["negative"] and "eni" not in eni["drivers"]["positive"]  # nome brand escluso
    assert eni["drivers"]["negative"] and eni["drivers"]["positive"]  # almeno un termine per polarità
    assert eni["examples"]["negative"].startswith("Eni caro bollette")  # post più negativo (sent -1.0)
    assert eni["examples"]["positive"].startswith("Eni ottimo dividendo")


def test_brand_comparison_no_polarity_empty_drivers():
    eni = brand_comparison([{"text": "Eni neutro", "sentiment": 0.0, "reach": 0}], ["Eni"])[0]
    assert eni["drivers"] == {"negative": [], "positive": []}
    assert eni["examples"] == {"negative": None, "positive": None}
