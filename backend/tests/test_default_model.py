import pytest
from sqlalchemy.orm import sessionmaker

from app.ai.models import resolve_default_model, NoProviderConfiguredError
from app.config import settings
from app.models import ProviderKey

_ENV_KEYS = ["ANTHROPIC_API_KEY", "OPENAI_API_KEY", "OPENROUTER_API_KEY", "GEMINI_API_KEY"]


def _base(monkeypatch):
    # ambiente ermetico: nessuna env key + default globale noto (anthropic)
    for k in _ENV_KEYS:
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setattr(settings, "llm_model", "anthropic/claude-sonnet-4-6")


def _add_key(session, org_id, provider):
    # configured_providers fa solo un existence-check → nessuna cifratura reale serve
    session.add(ProviderKey(org_id=org_id, provider=provider, encrypted_key="x"))
    session.commit()


def test_keeps_global_default_when_its_provider_configured(db_engine, db_org_id, ai_on, monkeypatch):
    _base(monkeypatch)
    S = sessionmaker(bind=db_engine)
    with S() as s:
        _add_key(s, db_org_id, "anthropic")
        assert resolve_default_model(s, db_org_id) == "anthropic/claude-sonnet-4-6"


def test_picks_openrouter_default_when_only_openrouter(db_engine, db_org_id, ai_on, monkeypatch):
    _base(monkeypatch)
    S = sessionmaker(bind=db_engine)
    with S() as s:
        _add_key(s, db_org_id, "openrouter")
        assert resolve_default_model(s, db_org_id) == "openrouter/deepseek/deepseek-chat"


def test_picks_by_priority_when_multiple(db_engine, db_org_id, ai_on, monkeypatch):
    _base(monkeypatch)
    S = sessionmaker(bind=db_engine)
    with S() as s:
        _add_key(s, db_org_id, "openrouter")
        _add_key(s, db_org_id, "openai")
        # priorità [anthropic, openai, gemini, openrouter] → openai vince su openrouter
        assert resolve_default_model(s, db_org_id) == "openai/gpt-4o-mini"


def test_raises_when_no_provider(db_engine, db_org_id, ai_on, monkeypatch):
    _base(monkeypatch)
    S = sessionmaker(bind=db_engine)
    with S() as s:
        with pytest.raises(NoProviderConfiguredError):
            resolve_default_model(s, db_org_id)


from types import SimpleNamespace
from datetime import datetime, timezone

from app.ingest.ai.llm import complete
from app.models import Project, Mention


def _fake_completion(captured):
    def _c(**kwargs):
        captured.update(kwargs)
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content="ok"))])
    return _c


def test_complete_uses_org_default_when_model_none(db_engine, db_org_id, ai_on, org_key, monkeypatch):
    _base(monkeypatch)
    org_key("openrouter")   # unico provider dell'org (chiave salvata dall'org)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "env-ignored")  # l'env del server non conta
    captured = {}
    monkeypatch.setattr("litellm.completion", _fake_completion(captured))
    S = sessionmaker(bind=db_engine)
    with S() as s:
        out = complete([{"role": "user", "content": "hi"}], model=None, db=s, org_id=db_org_id)
    assert out == "ok"
    assert captured["model"] == "openrouter/deepseek/deepseek-chat"


def test_complete_falls_back_to_settings_offline(monkeypatch):
    # senza org solo il percorso offline esplicito (pacchetto ml/) usa settings.llm_model
    _base(monkeypatch)
    captured = {}
    monkeypatch.setattr("litellm.completion", _fake_completion(captured))
    out = complete([{"role": "user", "content": "hi"}], model=None, offline=True)   # niente db/org
    assert out == "ok"
    assert captured["model"] == "anthropic/claude-sonnet-4-6"


def _seed_week(db_engine, org_id):
    S = sessionmaker(bind=db_engine)
    with S() as s:
        p = Project(name="P409", org_id=org_id); s.add(p); s.flush()
        for i in range(3):
            s.add(Mention(project_id=p.id, text=f"colazione {i}", channel="twitter",
                          published_at=datetime(2026, 1, 7, 12, i, tzinfo=timezone.utc)))
        s.commit()
        return p.id


def test_peak_summary_no_provider_returns_409(client, db_engine, db_org_id, monkeypatch):
    # peak-summary usa il generatore REALE (il fixture client non lo sovrascrive);
    # senza chiavi resolve_default_model solleva PRIMA di litellm → nessuna rete.
    _base(monkeypatch)
    pid = _seed_week(db_engine, db_org_id)
    r = client.get(f"/projects/{pid}/analytics/peak-summary", params={"week_start": "2026-01-05"})
    assert r.status_code == 409
    assert "Nessuna chiave LLM" in r.json()["detail"]
    assert r.json()["code"] == "no_provider"


def test_ai_models_default_reflects_org_provider(client, org_key, monkeypatch):
    _base(monkeypatch)
    org_key("openrouter")
    body = client.get("/ai/models").json()
    assert body["default"] == "openrouter/deepseek/deepseek-chat"
