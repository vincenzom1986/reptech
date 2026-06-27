from app.ai.ask import FakeAskGenerator, _coerce_filter, build_qa_context
from app.metrics.indices import DEFAULT_INDEX_CONFIG


def test_coerce_filter_defensive():
    assert _coerce_filter({"from": "2026-02-01", "to": None, "channel": "X"}) == {"from": "2026-02-01", "to": None, "channel": "X", "brands": []}
    assert _coerce_filter("garbage") == {"from": None, "to": None, "channel": None, "brands": []}
    assert _coerce_filter({"from": ""}) == {"from": None, "to": None, "channel": None, "brands": []}


def test_fake_ask_generator_records_calls():
    g = FakeAskGenerator(filter={"channel": "X"}, answer="ok")
    assert g.extract_filter("q", ["X"], None, None)["channel"] == "X"
    assert g.answer("q", {}) == "ok"
    assert g.calls == ["extract", "answer"]


def test_build_qa_context_has_core_facts():
    rows = [{"text": "a", "sentiment": 1.0, "reach": 10, "channel": "x", "likes": 2,
             "post_type": "post", "published_at": "2026-05-01T00:00:00+00:00"}]
    ctx = build_qa_context(rows, DEFAULT_INDEX_CONFIG)
    assert ctx["totals"]["mentions"] == 1
    assert ctx["totals"]["interactions"] == 2
    assert "sentiment_breakdown" in ctx
    assert "conversation_types" in ctx
    assert "visibility_index" in ctx and "reputational_index" in ctx
    assert "themes" not in ctx  # nessuna tassonomia fornita


def test_build_qa_context_includes_themes_when_taxonomy_given():
    rows = [{"text": "consegna lenta", "sentiment": 0.0, "post_type": "reply",
             "published_at": "2026-05-01T00:00:00+00:00"}]
    tax = [{"id": "consegne", "name": "Consegne", "description": "", "keywords": ["consegna"]}]
    ctx = build_qa_context(rows, DEFAULT_INDEX_CONFIG, tax)
    assert "themes" in ctx
    assert ctx["themes"][0]["id"] == "consegne"


def test_build_qa_context_caps_top_authors_and_posts():
    rows = [{"author_handle": f"@u{i}", "text": f"t{i}", "reach": i, "sentiment": 0.0,
             "published_at": "2026-05-01T00:00:00+00:00"} for i in range(20)]
    ctx = build_qa_context(rows, DEFAULT_INDEX_CONFIG)
    assert len(ctx["top_authors"]) <= 10
    assert len(ctx["top_posts"]) <= 5


def test_coerce_filter_keeps_brands():
    from app.ai.ask import _coerce_filter
    out = _coerce_filter({"from": None, "to": None, "channel": None, "brands": ["Eni", " ", "Enel", 5]})
    assert out["brands"] == ["Eni", "Enel"]   # vuoti/non-stringa scartati, trim
    assert _coerce_filter({})["brands"] == []  # default
