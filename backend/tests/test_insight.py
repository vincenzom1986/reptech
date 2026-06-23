from app.ai.insight import FakeInsightGenerator, LiteLLMInsightGenerator


def test_fake_coerces_to_schema():
    out = FakeInsightGenerator({"summary": "ok", "themes": [{"title": "T", "detail": "d", "evidence": "e"}]}).generate({})
    assert out["summary"] == "ok"
    assert out["themes"][0]["title"] == "T"
    assert out["anomalies"] == [] and out["recommendations"] == [] and out["caveats"] == []


def test_litellm_parses_json_in_markdown():
    raw = 'Ecco:\n```json\n{"summary":"s","caveats":["c1"],"recommendations":[{"title":"R","detail":"d"}]}\n```'
    out = LiteLLMInsightGenerator(complete_fn=lambda *a, **k: raw).generate({})
    assert out["summary"] == "s"
    assert out["caveats"] == ["c1"]
    assert out["recommendations"][0]["title"] == "R"


def test_litellm_bad_output_is_empty_schema():
    out = LiteLLMInsightGenerator(complete_fn=lambda *a, **k: "non json").generate({})
    assert out == {"summary": "", "themes": [], "anomalies": [], "recommendations": [], "caveats": []}
