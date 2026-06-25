import sys
import types


def _fake_litellm(captured):
    mod = types.ModuleType("litellm")

    def completion(**kwargs):
        captured.update(kwargs)
        return types.SimpleNamespace(
            choices=[types.SimpleNamespace(message=types.SimpleNamespace(content="ok"))]
        )

    mod.completion = completion
    return mod


def test_complete_injects_resolved_api_key(monkeypatch):
    captured: dict = {}
    monkeypatch.setitem(sys.modules, "litellm", _fake_litellm(captured))
    monkeypatch.setattr("app.security.keys.resolve_api_key", lambda provider, db=None: "sk-test")
    from app.ingest.ai.llm import complete

    out = complete([{"role": "user", "content": "hi"}], model="openai/gpt-4o")
    assert out == "ok"
    assert captured["model"] == "openai/gpt-4o"
    assert captured["api_key"] == "sk-test"


def test_complete_omits_api_key_when_unresolved(monkeypatch):
    captured: dict = {}
    monkeypatch.setitem(sys.modules, "litellm", _fake_litellm(captured))
    monkeypatch.setattr("app.security.keys.resolve_api_key", lambda provider, db=None: None)
    from app.ingest.ai.llm import complete

    complete([{"role": "user", "content": "hi"}], model="openai/gpt-4o")
    assert "api_key" not in captured  # litellm userà la sua risoluzione da env
