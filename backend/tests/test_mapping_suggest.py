import json

from app.ingest.ai.mapping_suggest import FakeMappingSuggester, LiteLLMMappingSuggester


def test_fake_suggester_returns_only_unresolved():
    s = FakeMappingSuggester({"Msg": "text", "Who": "author_handle"})
    out = s.suggest(["Msg", "Who", "X"], [], ["Msg", "X"])
    assert out == {"Msg": "text", "X": None}


def test_litellm_suggester_parses_and_validates_json():
    def fake_complete(messages, **kwargs):
        return 'Here:\n```json\n{"Msg": "text", "Bogus": "not_a_field"}\n```'

    s = LiteLLMMappingSuggester(complete_fn=fake_complete)
    out = s.suggest(["Msg", "Bogus"], [{"Msg": "hi"}], ["Msg", "Bogus"])
    assert out["Msg"] == "text"
    assert out["Bogus"] is None  # invalid target rejected


def test_litellm_suggester_handles_bad_output():
    s = LiteLLMMappingSuggester(complete_fn=lambda *a, **k: "not json at all")
    out = s.suggest(["A"], [], ["A"])
    assert out == {"A": None}
