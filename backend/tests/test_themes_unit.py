from app.ai.themes import FakeThemeGenerator, _coerce_taxonomy, sample_for_taxonomy


def test_coerce_taxonomy_drops_invalid_and_autoslugs():
    out = _coerce_taxonomy({"themes": [
        {"id": "consegne", "name": "Consegne", "description": "d", "keywords": ["consegna", "ritardo"]},
        {"name": "NoKw", "keywords": []},      # scartato: niente keyword
        "garbage",                              # scartato: non dict
        {"name": "Auto Id", "keywords": ["x"]},  # tenuto: id auto-slug
    ]})
    assert [t["id"] for t in out] == ["consegne", "auto-id"]
    assert out[0]["keywords"] == ["consegna", "ritardo"]


def test_coerce_taxonomy_accepts_bare_list():
    out = _coerce_taxonomy([{"name": "A", "keywords": ["k"]}])
    assert out[0]["id"] == "a"


def test_fake_theme_generator_returns_coerced():
    g = FakeThemeGenerator([{"name": "X", "keywords": ["k"]}])
    out = g.generate([{"text": "hello"}], model="anything")
    assert out[0]["name"] == "X" and out[0]["id"] == "x"


def test_sample_for_taxonomy_caps_and_has_text():
    rows = [{"id": i, "text": f"t{i}", "sentiment": 1.0 if i % 2 else -1.0, "reach": i} for i in range(50)]
    out = sample_for_taxonomy(rows, cap=10)
    assert len(out) == 10
    assert all(isinstance(s["text"], str) and s["text"] for s in out)


def test_sample_for_taxonomy_skips_textless_and_truncates():
    rows = [{"id": 1, "text": None, "reach": 99}, {"id": 2, "text": "x" * 400, "reach": 1}]
    out = sample_for_taxonomy(rows, cap=10)
    assert len(out) == 1 and len(out[0]["text"]) == 280
