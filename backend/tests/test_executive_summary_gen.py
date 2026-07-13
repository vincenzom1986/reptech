from app.ai.executive_summary import (
    LiteLLMExecutiveSummaryGenerator, FakeExecutiveSummaryGenerator, _parse, _coerce,
)


def test_coerce_valid():
    out = _coerce({"headline": "  Titolo ", "bullets": ["a", "", "  b ", 3]})
    assert out == {"headline": "Titolo", "bullets": ["a", "b", "3"]}


def test_coerce_garbage():
    assert _coerce(None) == {"headline": "", "bullets": []}
    assert _coerce({"headline": 5, "bullets": "nope"}) == {"headline": "5", "bullets": []}


def test_parse_json_block_in_prose():
    raw = 'Ecco il riepilogo:\n{"headline": "H", "bullets": ["x", "y"]}\nfine.'
    assert _parse(raw) == {"headline": "H", "bullets": ["x", "y"]}


def test_parse_broken_json():
    assert _parse("non è json") == {"headline": "", "bullets": []}


def test_litellm_generator_uses_complete_fn():
    calls = {}
    def fake_complete(messages, *, model=None, db=None, org_id=None):
        calls["messages"] = messages
        calls["model"] = model
        return '{"headline": "H", "bullets": ["b1", "b2"]}'
    gen = LiteLLMExecutiveSummaryGenerator(complete_fn=fake_complete)
    out = gen.generate({"totals": {"mentions": 10}}, model="openai/gpt-4o", db=None, org_id=None)
    assert out == {"headline": "H", "bullets": ["b1", "b2"]}
    assert calls["model"] == "openai/gpt-4o"
    # prompt IT + anti-invenzione presenti nel system message
    assert "ESCLUSIVAMENTE" in calls["messages"][0]["content"]


def test_fake_generator_coerces():
    gen = FakeExecutiveSummaryGenerator({"headline": "F", "bullets": ["z", ""]})
    assert gen.generate({}, model=None) == {"headline": "F", "bullets": ["z"]}
