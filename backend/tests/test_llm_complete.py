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


def test_complete_injects_resolved_api_key(monkeypatch, db_engine, db_org_id):
    from sqlalchemy.orm import sessionmaker
    captured: dict = {}
    monkeypatch.setitem(sys.modules, "litellm", _fake_litellm(captured))
    monkeypatch.setattr("app.security.keys.resolve_api_key",
                        lambda provider, db, org_id: "sk-test")
    from app.ingest.ai.llm import complete
    db = sessionmaker(bind=db_engine)()

    out = complete([{"role": "user", "content": "hi"}], model="openai/gpt-4o",
                   db=db, org_id=db_org_id)
    db.close()
    assert out == "ok"
    assert captured["model"] == "openai/gpt-4o"
    assert captured["api_key"] == "sk-test"


def test_complete_omits_api_key_when_unresolved(monkeypatch, db_engine, db_org_id):
    from sqlalchemy.orm import sessionmaker
    captured: dict = {}
    monkeypatch.setitem(sys.modules, "litellm", _fake_litellm(captured))
    monkeypatch.setattr("app.security.keys.resolve_api_key",
                        lambda provider, db, org_id: None)
    from app.ingest.ai.llm import complete
    db = sessionmaker(bind=db_engine)()

    complete([{"role": "user", "content": "hi"}], model="openai/gpt-4o",
             db=db, org_id=db_org_id)
    db.close()
    assert "api_key" not in captured  # litellm userà la sua risoluzione da env


def test_complete_reasoning_effort_replaces_temperature(monkeypatch):
    """Modelli a ragionamento (GPT-6 Sol): si invia reasoning_effort e NON la temperatura,
    che questi modelli rifiutano (ogni rifiuto conterebbe come errore e spegnerebbe l'LLM)."""
    captured: dict = {}
    monkeypatch.setitem(sys.modules, "litellm", _fake_litellm(captured))
    from app.ingest.ai.llm import complete
    complete([{"role": "user", "content": "hi"}], model="azure/sol", api_key="k",
             temperature=0.0, reasoning_effort="none")
    assert captured["reasoning_effort"] == "none" and "temperature" not in captured
    assert captured["allowed_openai_params"] == ["reasoning_effort"]

    captured.clear()
    complete([{"role": "user", "content": "hi"}], model="azure/gpt41", api_key="k", temperature=0.0)
    assert captured["temperature"] == 0.0 and "reasoning_effort" not in captured
