from app.ai.peak_summary import (
    FakePeakSummaryGenerator, LiteLLMPeakSummaryGenerator, _build_messages,
)


def test_fake_is_deterministic_and_reflects_input():
    g = FakePeakSummaryGenerator()
    out = g.generate(theme="Colazione", mentions=[{"text": "a"}, {"text": "b"}])
    assert "Colazione" in out and "2" in out


def test_build_messages_dedups_and_caps_and_truncates():
    mentions = [{"text": "Stesso testo identico"}] * 5 + [{"text": "x" * 1000}]
    msgs = _build_messages("Tema", mentions)
    assert msgs[0]["role"] == "system" and msgs[1]["role"] == "user"
    user = msgs[1]["content"]
    # dedup: il testo ripetuto compare una volta sola
    assert user.count("Stesso testo identico") == 1
    # troncamento: nessuna riga oltre ~400 char di testo
    assert ("x" * 1000) not in user and ("x" * 400) in user
    assert "Tema" in user


def test_litellm_generator_calls_complete(monkeypatch):
    captured = {}
    def fake_complete(messages, *, model=None, db=None, org_id=None, **kw):
        captured["messages"] = messages
        captured["model"] = model
        return "  Si parla di colazione.  "
    monkeypatch.setattr("app.ai.peak_summary.complete", fake_complete)
    g = LiteLLMPeakSummaryGenerator()
    out = g.generate(theme="Colazione", mentions=[{"text": "buona colazione"}], model="x/y")
    assert out == "Si parla di colazione."  # strip applicato
    assert captured["model"] == "x/y"
    assert captured["messages"][0]["role"] == "system"


def test_empty_mentions_still_builds_valid_messages():
    msgs = _build_messages(None, [])
    assert len(msgs) == 2 and msgs[1]["role"] == "user"
